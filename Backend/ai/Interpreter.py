# -*- coding: utf-8 -*-
"""The command reader: Jarvis' Quick model (0.5B, on this PC) turns what you said into actions - in about a second, even on an old i3.

Speech recognition often mishears ("open crow", "set valium to 40"), so running its text straight as a command fails. Here the small model reads
the request first, fixes the slips and answers with JSON in a fixed shape:

    {"kind": "command", "calls": [{"tool": "open", "args": {"target": "chrome"}}, {"tool": "system", "args": {"action": "volume_set", "value": "40"}}]}
    {"kind": "chat",    "calls": []}            conversation / questions  -> the conversation model answers
    {"kind": "search",  "calls": [web_search]}  needs current facts       -> search, then answer from the results
    {"kind": "complex", "calls": []}            long writing, planning     -> the full agent (cloud, or the bigger local model)

Why it is fast and reliable:
* the shape is enforced by llama.cpp as a grammar (response_format json_schema): the model cannot ramble, invent a tool or break the JSON;
* the instructions are always the same text, so the engine keeps them processed in its cache - only the new words are read each time
  (prime() pre-reads them as soon as the model is loaded, e.g. when the wake word is heard);
* tools are listed as one-liners, not full JSON schemas.
"""
import json
import re
import threading
from dataclasses import dataclass, field

from Backend.ai import Tools
from Backend.core.Config import log

KINDS = ("command", "chat", "search", "complex")
WRITING_TOOLS = {"save_document"}                   # need real writing: the agent does them, not the Quick model


@dataclass
class Intent:
    kind: str
    calls: list = field(default_factory=list)       # [(tool, args)]
    raw: str = ""

    @property
    def is_command(self) -> bool:
        return self.kind == "command" and bool(self.calls)


def _one_liners() -> str:
    lines = []
    for s in Tools.SCHEMAS:
        f = s["function"]
        props = f["parameters"].get("properties", {})
        req = set(f["parameters"].get("required", []))
        args = ", ".join(k if k in req else k + "?" for k in props)
        desc = re.split(r"(?<=[.;])\s", f["description"], maxsplit=1)[0]
        lines.append(f"- {f['name']}({args}): {desc[:170]}")
    return "\n".join(lines)


EXAMPLES = [
    ("open crome and set valium to 40", {"kind": "command", "calls": [{"tool": "open", "args": {"target": "chrome"}},
                                                                       {"tool": "system", "args": {"action": "volume_set", "value": "40"}}]}),
    ("remind me to call mom at 5 pm", {"kind": "command", "calls": [{"tool": "reminder", "args": {"action": "add", "text": "call mom", "when": "5 pm"}}]}),
    ("what are my reminders for tomorrow", {"kind": "command", "calls": [{"tool": "reminder", "args": {"action": "list", "day": "tomorrow"}}]}),
    ("play shape of you on spotify", {"kind": "command", "calls": [{"tool": "play", "args": {"query": "shape of you", "where": "spotify"}}]}),
    ("put edge and vs code side by side", {"kind": "command", "calls": [{"tool": "window", "args": {"action": "side_by_side", "app": "edge", "app2": "vs code"}}]}),
    ("which song is this", {"kind": "command", "calls": [{"tool": "media", "args": {"action": "now_playing"}}]}),
    ("set a timer for ten minutes", {"kind": "command", "calls": [{"tool": "timer", "args": {"action": "start", "duration": "10 minutes"}}]}),
    ("how's the weather", {"kind": "command", "calls": [{"tool": "weather", "args": {}}]}),
    ("turn off wifi", {"kind": "command", "calls": [{"tool": "radio", "args": {"action": "off", "radio": "wifi"}}]}),
    ("switch on blue tooth and the hotspot", {"kind": "command", "calls": [{"tool": "radio", "args": {"action": "on", "radio": "bluetooth"}},
                                                                            {"tool": "radio", "args": {"action": "on", "radio": "hotspot"}}]}),
    ("add buy milk to my tasks", {"kind": "command", "calls": [{"tool": "task", "args": {"action": "add", "title": "buy milk"}}]}),
    ("how are you doing today", {"kind": "chat", "calls": []}),
    ("why is the sky blue", {"kind": "chat", "calls": []}),
    ("who won the match yesterday", {"kind": "search", "calls": [{"tool": "web_search", "args": {"query": "match result yesterday"}}]}),
    ("write me a cover letter for a designer job and save it", {"kind": "complex", "calls": []}),
]


def system_prompt() -> str:
    ex = "\n".join(f"user: {u}\nanswer: {json.dumps(a, separators=(',', ':'))}" for u, a in EXAMPLES)
    return (
        "You read requests for Jarvis, a voice assistant on a Windows PC, and answer ONLY with JSON.\n"
        "The text usually comes from speech recognition and may contain misheard words - fix them silently "
        "(crome/crow -> chrome, valium -> volume, note pad -> notepad, you tube -> youtube). Never invent details the user did not say.\n\n"
        "kind:\n"
        "command = do something on the PC or with the user's own data (apps, windows, volume, music, reminders, tasks, notes, timers, weather, "
        "system info, Jarvis settings). Put every action in calls, in the order asked.\n"
        "chat = talking, questions, knowledge, advice, jokes, maths explained. calls is empty.\n"
        "search = needs current facts from the internet (news, scores, prices, who is the current ...). One web_search call.\n"
        "complex = long writing (essay, email, code), planning several steps, or you are unsure. calls is empty.\n\n"
        "Tools (name(arguments, ? = optional): what it does):\n" + _one_liners() + "\n\n"
        "Arguments are short plain values copied from the request (times like '5 pm' or 'tomorrow 9am' as said).\n\n"
        "Examples:\n" + ex
    )


def schema() -> dict:
    names = [s["function"]["name"] for s in Tools.SCHEMAS]
    return {
        "type": "object",
        "properties": {
            "kind": {"type": "string", "enum": list(KINDS)},
            "calls": {"type": "array", "maxItems": 4, "items": {
                "type": "object",
                "properties": {"tool": {"type": "string", "enum": names},
                               "args": {"type": "object", "additionalProperties": {"type": ["string", "number", "boolean"]}}},
                "required": ["tool", "args"]}},
        },
        "required": ["kind", "calls"],
    }


_cache = {}


def _prompt():
    if "p" not in _cache:
        _cache["p"], _cache["s"] = system_prompt(), schema()
    return _cache["p"], _cache["s"]


def _builtin_ok() -> bool:
    try:
        from Backend.ai import LocalLLM
        return LocalLLM.engine.configured() and LocalLLM.selected("fast") is not None
    except Exception:
        return False


def _ollama():
    """Ollama, when Jarvis' own engine can't run (Windows blocked it, or it isn't installed) and Ollama is there with a model."""
    from Backend.ai import LLM
    from Backend.core import Config
    p = LLM.PROVIDERS["ollama"]
    if not Config.flag("UseOllama", True):
        return None
    if not p.running():
        try:
            from Backend.ai import LocalLLM
            if LocalLLM.engine.blocked():                     # Jarvis' engine is blocked: bring up the signed one if it is installed
                p.start()
        except Exception:
            pass
    return p if p.running() and p.small_model() else None


def available() -> bool:
    return _builtin_ok() or _ollama() is not None


def _context(recent) -> str:
    """The last exchange or two, so 'move it to the left' or 'reschedule that' can be understood."""
    lines = []
    for m in (recent or [])[-4:]:
        c = re.sub(r"\s+", " ", str(m.get("content", "")))[:160]
        if c and m.get("role") in ("user", "assistant"):
            lines.append(f"{'user' if m['role'] == 'user' else 'jarvis'}: {c}")
    return ("Earlier:\n" + "\n".join(lines) + "\n\n") if lines else ""


def _clean_args(tool: str, args) -> dict:
    spec = next((s["function"]["parameters"] for s in Tools.SCHEMAS if s["function"]["name"] == tool), None)
    if spec is None or not isinstance(args, dict):
        return {}
    props = spec.get("properties", {})
    out = {}
    for k, v in args.items():
        if k not in props or v in (None, "", []):
            continue
        t = props[k].get("type")
        if t == "integer":
            try:
                v = int(float(v))
            except (TypeError, ValueError):
                continue
        elif t == "boolean":
            v = v if isinstance(v, bool) else str(v).lower() in ("true", "yes", "1", "on")
        else:
            v = str(v).strip()
        out[k] = v
    return out


def parse(raw: str) -> Intent:
    """JSON text -> Intent (tolerant: also used when the engine could not enforce the shape)."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    if not m:
        raise ValueError("no JSON in the answer")
    j = json.loads(m.group(0))
    kind = str(j.get("kind", "")).lower()
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    calls = []
    for c in j.get("calls") or []:
        if not isinstance(c, dict) or c.get("tool") not in Tools.HANDLERS:
            continue
        calls.append((c["tool"], _clean_args(c["tool"], c.get("args") or {})))
    if kind == "command" and not calls:
        kind = "chat"
    if kind == "search" and not any(t == "web_search" for t, _ in calls):
        kind = "chat" if not calls else "command"
    if any(t in WRITING_TOOLS for t, _ in calls):
        kind = "complex"
    return Intent(kind, calls, raw)


def missing_required(tool: str, args: dict) -> list:
    spec = next((s["function"]["parameters"] for s in Tools.SCHEMAS if s["function"]["name"] == tool), {})
    return [r for r in spec.get("required", []) if not args.get(r)]


def read(text: str, recent=None, timeout: float = 25) -> Intent:
    """Ask the Quick model what `text` means. Raises LocalLLM.LocalError (engine / model trouble) or ValueError (unreadable answer)."""
    from Backend.ai import LocalLLM
    prompt, sch = _prompt()
    msgs = [{"role": "system", "content": prompt}, {"role": "user", "content": _context(recent) + "user: " + text.strip() + "\nanswer:"}]
    if not _builtin_ok():
        p = _ollama()
        if p is None:
            raise ValueError("no local model to read commands")
        intent = parse(p.chat_json(msgs, sch, timeout))
        log.info("interpreter (ollama): %r -> %s %s", text[:80], intent.kind, intent.calls)
        return intent
    try:
        _, j = LocalLLM.engine.complete("interpret", msgs, temperature=0.0, max_tokens=200, timeout=timeout, schema=sch)
    except LocalLLM.LocalError as e:
        if e.kind != "model":                    # an engine too old for json_schema answers 400: ask again without it, parse leniently
            raise
        _, j = LocalLLM.engine.complete("interpret", msgs, temperature=0.0, max_tokens=200, timeout=timeout)
    raw = (((j.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
    intent = parse(raw)
    log.info("interpreter: %r -> %s %s", text[:80], intent.kind, [(t, a) for t, a in intent.calls])
    return intent


_primed = set()


_priming = threading.Lock()


def prime(wait: bool = False) -> None:
    """Load the Quick model and let it read the (long, unchanging) instructions now - e.g. when the wake word is heard - so the request itself
    only has to read its own words. Once per loaded engine (it forgets when it is unloaded after idle minutes)."""
    from Backend.ai import LocalLLM
    if not _builtin_ok():
        return

    def go():
        if not _priming.acquire(blocking=False):
            return
        try:
            m = LocalLLM.choose("interpret")
            if m is None:
                return
            s = LocalLLM.engine.ensure(m)
            key = (m.id, s.pid())
            if key in _primed:
                return
            prompt, sch = _prompt()
            LocalLLM.engine.complete("interpret", [{"role": "system", "content": prompt}, {"role": "user", "content": "user: hello\nanswer:"}],
                                     temperature=0.0, max_tokens=12, timeout=120, schema=sch)
            _primed.add(key)
        except Exception as e:
            log.info("priming the command reader failed: %s", e)
        finally:
            _priming.release()
    if wait:
        go()
    else:
        threading.Thread(target=go, daemon=True, name="interpreter-prime").start()
