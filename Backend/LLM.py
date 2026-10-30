# -*- coding: utf-8 -*-
"""AI gateway: Groq, Cohere, Ollama (local) and OpenAI-compatible, with role-based routing, model discovery,
per-provider error counters, cooldowns (circuit breaker) and clear, provider-specific error messages.

    chat(messages, role="chat"|"decision"|"content"|"realtime")  -> text
    last()                                                         -> metadata about the last call in this thread
"""
import json
import re
import threading
import time
import uuid
from dataclasses import dataclass, field

import requests

from Backend import Config, Health
from Backend.Config import log

_tls = threading.local()
listeners = []          # callbacks(event: dict)  e.g. {"type":"fallback","from":"groq","to":"cohere","why":"..."}
ZW = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff\u00a0"), None)


def clean_secret(s) -> str:
    return re.sub(r"\s+", "", str(s or "").translate(ZW)).strip("'\"")


def _emit(ev):
    for cb in list(listeners):
        try:
            cb(ev)
        except Exception:
            pass


class LLMError(Exception):
    def __init__(self, user_message, kind="error", provider="", status=0):
        super().__init__(user_message)
        self.user_message, self.kind, self.provider, self.status = user_message, kind, provider, status


NAMES = {"groq": "Groq", "cohere": "Cohere", "ollama": "Ollama (local)", "openai": "OpenAI", "builtin": "Built-in AI (local)"}
_NON_CHAT = re.compile(r"whisper|tts|guard|embed|playai|orpheus|safeguard|compound|rerank|moderation|vision-preview|"
                       r"classify|summarize|arabic|translate|reasoning|vision", re.I)


def _err_message(resp):
    try:
        j = resp.json()
        e = j.get("error", j)
        return (e.get("message") if isinstance(e, dict) else str(e)) or resp.text[:200]
    except Exception:
        return (resp.text or "")[:200]


def _raise_http(provider, resp, model=""):
    s, msg = resp.status_code, _err_message(resp)
    nm = NAMES[provider]
    low = msg.lower()
    if s in (401, 403):
        raise LLMError(f"{nm} rejected the API key ({s}). Re-copy the key in Settings > AI.", "auth", provider, s)
    if s == 404:
        raise LLMError(f"{nm} says model '{model}' is not available to this key (404).", "model", provider, s)
    if s == 429:
        quota = any(w in low for w in ("month", "quota", "trial", "billing", "daily"))
        raise LLMError(f"{nm} is {'out of quota' if quota else 'rate limiting me'} (429).", "quota" if quota else "rate", provider, s)
    if s >= 500:
        raise LLMError(f"{nm} is having server trouble ({s}).", "network", provider, s)
    raise LLMError(f"{nm} error {s}: {msg[:120]}", "error", provider, s)


def _net_error(provider, e):
    return LLMError(f"I can't reach {NAMES[provider]}. Check your internet connection.", "network", provider)


def _strip_think(t):
    return re.sub(r"<think>.*?</think>", "", t or "", flags=re.S).strip()


# ------------------------------------------------------------------------------ tool calling (the "one brain")
@dataclass
class ToolCall:
    name: str
    args: dict
    id: str = ""

    def __post_init__(self):
        self.id = self.id or ("call_" + uuid.uuid4().hex[:10])


@dataclass
class AIMessage:
    """One assistant turn: some text, some tool calls, or both."""
    content: str = ""
    tool_calls: list = field(default_factory=list)
    plan: str = ""                                  # Cohere's "tool_plan" (kept so the conversation stays valid)

    def canonical(self) -> dict:
        """The OpenAI-shaped assistant message to append to the conversation before the tool results."""
        m = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            m["tool_calls"] = [{"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.args, ensure_ascii=False)}}
                               for c in self.tool_calls]
        return m


def _parse_args(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    if not raw:
        return {}
    try:
        v = json.loads(raw)
        return v if isinstance(v, dict) else {}
    except Exception:
        m = re.search(r"\{.*\}", str(raw), re.S)
        if m:
            try:
                v = json.loads(m.group(0))
                return v if isinstance(v, dict) else {}
            except Exception:
                pass
    return {}


def _calls_from_openai(msg: dict) -> list:
    out = []
    for tc in msg.get("tool_calls") or []:
        fn = tc.get("function") or {}
        if fn.get("name"):
            out.append(ToolCall(fn["name"], _parse_args(fn.get("arguments")), tc.get("id") or ""))
    return out


_FAILED_GEN = re.compile(r"<function=([\w\-\.]+)[^{<]*(\{.*?\})\s*\)?\s*(?:</function>|$)", re.S)


def _recover_failed_generation(text: str) -> list:
    """Groq's models sometimes emit a call as `<function=name{...}</function>` text and the API rejects it
    (tool_use_failed). The call itself is fine - read it back out instead of failing the whole request."""
    calls = []
    for name, raw in _FAILED_GEN.findall(text or ""):
        args = _parse_args(raw)
        calls.append(ToolCall(name, args))
    return calls


def _to_cohere(messages):
    out = []
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "tool_plan": m.get("content") or "Calling the tools I need.", "tool_calls": m["tool_calls"]})
        elif m["role"] == "tool":
            out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
        else:
            out.append({"role": m["role"], "content": m.get("content") or ""})
    return out


def _to_ollama(messages):
    out = []
    for m in messages:
        if m["role"] == "assistant" and m.get("tool_calls"):
            out.append({"role": "assistant", "content": m.get("content") or "",
                        "tool_calls": [{"function": {"name": c["function"]["name"], "arguments": _parse_args(c["function"]["arguments"])}} for c in m["tool_calls"]]})
        elif m["role"] == "tool":
            out.append({"role": "tool", "content": m["content"], "tool_name": m.get("name", "")})
        else:
            out.append({"role": m["role"], "content": m.get("content") or ""})
    return out


# --------------------------------------------------------------------------------------------- base
class Provider:
    name = ""
    _models = None
    _models_ts = 0.0
    _bad = None

    def __init__(self):
        self._bad = {}

    def key(self):
        return ""

    def configured(self):
        return bool(self.key())

    def rank(self, model, role):
        return 0

    def discover(self, force=False):
        """List usable chat models (cached 10 min). Returns [] when discovery isn't possible."""
        if self._models is not None and not force and time.time() - self._models_ts < 600:
            return self._models
        try:
            self._models = [m for m in self._list_models() if not _NON_CHAT.search(m)]
            self._models_ts = time.time()
        except LLMError:
            raise
        except Exception as e:
            log.info("%s model discovery failed: %s", self.name, e)
            return self._models or []
        return self._models

    def candidates(self, role):
        found = self.discover()
        cfg = self.configured_model()
        ranked = sorted(found, key=lambda m: self.rank(m, role))
        out = []
        for m in ([cfg] if cfg and role != "decision" else []) + ranked:
            if m and m not in out and self._bad.get(m, 0) < time.time() and (not found or m in found or m == cfg):
                out.append(m)
        if cfg and found and cfg not in found:   # configured model not offered by the API: skip it
            out = [m for m in out if m != cfg]
        return out[:4] or ([cfg] if cfg else [])

    def configured_model(self):
        return ""

    def mark_bad(self, model, seconds=1800):
        self._bad[model] = time.time() + seconds

    def reset(self):
        self._models, self._bad = None, {}

    def chat(self, messages, temperature, max_tokens, timeout, role):
        raise NotImplementedError

    def chat_tools(self, messages, tools, temperature, max_tokens, timeout, role, force=False):
        raise LLMError(f"{NAMES.get(self.name, self.name)} can't call tools.", "model", self.name)


def _openai_tools_request(provider, base, headers, model, messages, tools, temperature, max_tokens, timeout, extra=None, force=False):
    """Shared by Groq and OpenAI-compatible services. Returns an AIMessage (text and/or tool calls). force=True: the model MUST call a tool."""
    body = {"model": model, "messages": messages, "tools": tools, "tool_choice": "required" if force else "auto", "temperature": temperature, "max_tokens": max_tokens}
    body.update(extra or {})
    try:
        r = requests.post(base + "/chat/completions", headers=headers, json=body, timeout=timeout)
        if r.status_code == 400 and "reasoning_effort" in body and "reasoning" in _err_message(r).lower():
            body.pop("reasoning_effort")
            r = requests.post(base + "/chat/completions", headers=headers, json=body, timeout=timeout)
    except requests.RequestException as e:
        raise _net_error(provider, e)
    if r.status_code == 200:
        ch = (r.json().get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        calls = _calls_from_openai(msg)
        text = _strip_think(msg.get("content"))
        if calls or text:
            return AIMessage(text, calls)
        raise LLMError(f"{NAMES[provider]} returned an empty answer.", "error", provider)
    if r.status_code == 400:                                       # Groq: the model wrote the call as text
        try:
            fg = (r.json().get("error") or {}).get("failed_generation") or ""
        except Exception:
            fg = ""
        calls = _recover_failed_generation(fg)
        if calls:
            log.info("%s: recovered %d tool call(s) from a malformed generation", provider, len(calls))
            return AIMessage("", calls)
        if "tool" in _err_message(r).lower():
            raise LLMError(f"{NAMES[provider]} could not use tools with {model}.", "model", provider, 400)
    _raise_http(provider, r, model)


class Groq(Provider):
    name = "groq"
    base = "https://api.groq.com/openai/v1"
    PREF = {"chat": [r"gpt-oss-120b", r"llama-3\.3-70b", r"llama-4-maverick", r"qwen", r"kimi", r"gpt-oss-20b", r"llama-4-scout", r"llama-3\.1-8b"],
            "decision": [r"llama-3\.3-70b", r"gpt-oss-20b", r"llama-3\.1-8b", r"llama-4", r"gpt-oss-120b", r"qwen"],
            # tool calling: models that follow function schemas most reliably first
            "agent": [r"llama-3\.3-70b", r"gpt-oss-120b", r"llama-4-maverick", r"qwen", r"kimi", r"gpt-oss-20b", r"llama-4-scout", r"llama-3\.1-8b"]}

    def key(self):
        return clean_secret(Config.get("GroqAPIKey"))

    def configured_model(self):
        return clean_secret(Config.get("ModelName", ""))

    def rank(self, m, role):
        for i, rx in enumerate(self.PREF.get(role, self.PREF["chat"])):
            if re.search(rx, m):
                return i
        return 50

    def _list_models(self):
        r = requests.get(self.base + "/models", headers={"Authorization": f"Bearer {self.key()}"}, timeout=8)
        if r.status_code != 200:
            _raise_http("groq", r)
        return [m["id"] for m in r.json().get("data", []) if m.get("active", True)]

    def chat(self, messages, temperature, max_tokens, timeout, role):
        cands = self.candidates(role)
        if not cands:
            raise LLMError("Groq returned no usable models for this key. Enable models at console.groq.com > Settings > Limits.", "access", "groq", 404)
        last = None
        for model in cands:
            try:
                body = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
                if "gpt-oss" in model:      # reasoning models spend tokens thinking: keep it short so the answer isn't cut off
                    body["reasoning_effort"] = "low"
                    body["max_tokens"] = max(max_tokens, 600)
                hdr = {"Authorization": f"Bearer {self.key()}"}
                r = requests.post(self.base + "/chat/completions", headers=hdr, json=body, timeout=timeout)
                if r.status_code == 400 and "reasoning_effort" in body:     # model rejected the extra field: retry plain
                    body.pop("reasoning_effort")
                    r = requests.post(self.base + "/chat/completions", headers=hdr, json=body, timeout=timeout)
            except requests.RequestException as e:
                raise _net_error("groq", e)
            if r.status_code == 200:
                text = _strip_think(r.json()["choices"][0]["message"].get("content"))
                if text:
                    _tls.model = model
                    return text
                last = LLMError("Groq returned an empty answer.", "error", "groq")
                continue
            try:
                _raise_http("groq", r, model)
            except LLMError as e:
                last = e
                if e.kind == "model":
                    self.mark_bad(model)
                    log.warning("Groq model %s unavailable (404); trying the next one", model)
                    continue
                raise
        if last and last.kind == "model":
            raise LLMError("Groq: none of the models are accessible with this key (404 on " + ", ".join(cands) +
                           "). The key's project has no model access - open console.groq.com > Settings > Limits and enable "
                           "models, or create a new key in a project that has them.", "access", "groq", 404)
        raise last

    def chat_tools(self, messages, tools, temperature, max_tokens, timeout, role, force=False):
        cands = self.candidates(role)
        if not cands:
            raise LLMError("Groq returned no usable models for this key. Enable models at console.groq.com > Settings > Limits.", "access", "groq", 404)
        hdr = {"Authorization": f"Bearer {self.key()}"}
        last = None
        for model in cands:
            extra = {"reasoning_effort": "low"} if "gpt-oss" in model else {}
            try:
                msg = _openai_tools_request("groq", self.base, hdr, model, messages, tools, temperature, max(max_tokens, 700) if extra else max_tokens, timeout, extra, force)
                _tls.model = model
                return msg
            except LLMError as e:
                last = e
                if e.kind == "model":
                    self.mark_bad(model, 600 if e.status == 400 else 1800)
                    log.warning("Groq model %s can't be used for tools (%s); trying the next one", model, e.user_message)
                    continue
                raise
        raise last or LLMError("Groq did not answer.", "error", "groq")


class Cohere(Provider):
    name = "cohere"
    base = "https://api.cohere.com"
    PREF = [r"command-a-\d", r"command-r-plus", r"command-r-\d", r"command-r7b", r"command"]

    def key(self):
        return clean_secret(Config.get("CohereAPIKey"))

    def configured_model(self):
        return clean_secret(Config.get("CohereModel", ""))

    def rank(self, m, role):
        for i, rx in enumerate(self.PREF):
            if re.search(rx, m):
                return i
        return 50

    def _list_models(self):
        r = requests.get(self.base + "/v1/models", params={"endpoint": "chat", "page_size": 100},
                         headers={"Authorization": f"Bearer {self.key()}"}, timeout=8)
        if r.status_code != 200:
            _raise_http("cohere", r)
        return [m["name"] for m in r.json().get("models", [])]

    def candidates(self, role):
        c = super().candidates(role)
        return c or ["command-a-03-2025", "command-r-plus-08-2024", "command-r-08-2024"]

    def chat(self, messages, temperature, max_tokens, timeout, role):
        last = None
        for model in self.candidates(role):
            try:
                r = requests.post(self.base + "/v2/chat", headers={"Authorization": f"Bearer {self.key()}", "Content-Type": "application/json"},
                                  json={"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens},
                                  timeout=timeout)
            except requests.RequestException as e:
                raise _net_error("cohere", e)
            if r.status_code == 200:
                parts = r.json().get("message", {}).get("content", [])
                text = _strip_think("".join(p.get("text", "") for p in parts if isinstance(p, dict)))
                if text:
                    _tls.model = model
                    return text
                last = LLMError("Cohere returned an empty answer.", "error", "cohere")
                continue
            try:
                _raise_http("cohere", r, model)
            except LLMError as e:
                last = e
                if e.kind == "model":
                    self.mark_bad(model)
                    continue
                raise
        raise last or LLMError("Cohere did not answer.", "error", "cohere")

    def chat_tools(self, messages, tools, temperature, max_tokens, timeout, role, force=False):
        last = None
        for model in self.candidates(role):
            try:
                body = {"model": model, "messages": _to_cohere(messages), "tools": tools, "temperature": temperature, "max_tokens": max_tokens}
                if force:
                    body["tool_choice"] = "REQUIRED"
                r = requests.post(self.base + "/v2/chat", headers={"Authorization": f"Bearer {self.key()}", "Content-Type": "application/json"},
                                  json=body, timeout=timeout)
            except requests.RequestException as e:
                raise _net_error("cohere", e)
            if r.status_code == 200:
                msg = r.json().get("message", {})
                parts = msg.get("content") or []
                text = _strip_think("".join(p.get("text", "") for p in parts if isinstance(p, dict)))
                calls = _calls_from_openai(msg)
                if calls or text:
                    _tls.model = model
                    return AIMessage(text, calls, plan=msg.get("tool_plan") or "")
                last = LLMError("Cohere returned an empty answer.", "error", "cohere")
                continue
            try:
                _raise_http("cohere", r, model)
            except LLMError as e:
                last = e
                if e.kind == "model":
                    self.mark_bad(model)
                    continue
                raise
        raise last or LLMError("Cohere did not answer.", "error", "cohere")


class Ollama(Provider):
    name = "ollama"
    PREF = [r"qwen2\.5", r"llama3\.[123]", r"gemma", r"mistral", r"phi", r"qwen", r"llama"]

    def url(self):
        return Config.get("OllamaURL", "http://localhost:11434").rstrip("/")

    def configured(self):
        return self.running()

    def configured_model(self):
        return Config.get("OllamaModel", "").strip()

    _up, _up_ts = False, 0.0

    def running(self, force=False):
        if not force and time.time() - self._up_ts < 15:
            return self._up
        try:
            self._up = requests.get(self.url() + "/api/tags", timeout=0.6).status_code == 200
        except Exception:
            self._up = False
        self._up_ts = time.time()
        return self._up

    def rank(self, m, role):
        for i, rx in enumerate(self.PREF):
            if re.search(rx, m):
                return i
        return 50

    def _list_models(self):
        r = requests.get(self.url() + "/api/tags", timeout=4)
        return [m["name"] for m in r.json().get("models", [])]

    def chat(self, messages, temperature, max_tokens, timeout, role):
        if not self.running(True):
            raise LLMError("Ollama isn't running. Start it from Settings > Local AI (or run 'ollama serve').", "network", "ollama")
        installed = self.discover(True)
        if not installed:
            raise LLMError("Ollama has no models installed yet. Pull one in Settings > Local AI.", "model", "ollama")
        cfg = self.configured_model()
        model = cfg if cfg in installed else sorted(installed, key=lambda m: self.rank(m, role))[0]
        try:
            r = requests.post(self.url() + "/api/chat", json={
                "model": model, "messages": messages, "stream": False, "keep_alive": "30m",
                "options": {"temperature": temperature, "num_predict": max_tokens}}, timeout=max(timeout, 120))
        except requests.RequestException:
            raise LLMError("Local Ollama stopped responding.", "network", "ollama")
        if r.status_code != 200:
            _raise_http("ollama", r, model)
        _tls.model = model
        return _strip_think(r.json()["message"]["content"])

    def chat_tools(self, messages, tools, temperature, max_tokens, timeout, role, force=False):
        if not self.running(True):
            raise LLMError("Ollama isn't running. Start it from Settings > Local AI (or run 'ollama serve').", "network", "ollama")
        installed = self.discover(True)
        if not installed:
            raise LLMError("Ollama has no models installed yet. Pull one in Settings > Local AI.", "model", "ollama")
        cfg = self.configured_model()
        model = cfg if cfg in installed else sorted(installed, key=lambda m: self.rank(m, role))[0]
        try:
            r = requests.post(self.url() + "/api/chat", json={
                "model": model, "messages": _to_ollama(messages), "tools": tools, "stream": False, "keep_alive": "30m",
                "options": {"temperature": temperature, "num_predict": max_tokens}}, timeout=max(timeout, 120))
        except requests.RequestException:
            raise LLMError("Local Ollama stopped responding.", "network", "ollama")
        if r.status_code != 200:
            if "tool" in _err_message(r).lower():
                raise LLMError(f"The local model {model} can't use tools. Pull a tool-capable one (qwen2.5, llama3.1 or llama3.2).", "model", "ollama", r.status_code)
            _raise_http("ollama", r, model)
        msg = r.json().get("message", {})
        calls = []
        for tc in msg.get("tool_calls") or []:
            fn = tc.get("function") or {}
            if fn.get("name"):
                calls.append(ToolCall(fn["name"], _parse_args(fn.get("arguments"))))
        text = _strip_think(msg.get("content"))
        if not (calls or text):
            raise LLMError("The local model returned an empty answer.", "error", "ollama")
        _tls.model = model
        return AIMessage(text, calls)


class OpenAI(Provider):
    name = "openai"

    def key(self):
        return clean_secret(Config.get("OpenAIAPIKey"))

    def configured_model(self):
        return Config.get("OpenAIModel", "gpt-4o-mini").strip()

    def chat(self, messages, temperature, max_tokens, timeout, role):
        base = Config.get("OpenAIBaseURL", "https://api.openai.com/v1").rstrip("/")
        model = self.configured_model()
        try:
            r = requests.post(base + "/chat/completions", headers={"Authorization": f"Bearer {self.key()}"},
                              json={"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}, timeout=timeout)
        except requests.RequestException as e:
            raise _net_error("openai", e)
        if r.status_code != 200:
            _raise_http("openai", r, model)
        _tls.model = model
        return _strip_think(r.json()["choices"][0]["message"]["content"])

    def chat_tools(self, messages, tools, temperature, max_tokens, timeout, role, force=False):
        base = Config.get("OpenAIBaseURL", "https://api.openai.com/v1").rstrip("/")
        model = self.configured_model()
        msg = _openai_tools_request("openai", base, {"Authorization": f"Bearer {self.key()}"}, model, messages, tools, temperature, max_tokens, timeout, None, force)
        _tls.model = model
        return msg


class Builtin(Provider):
    """Jarvis' own local AI (Backend/LocalLLM.py): a llama.cpp engine + GGUF models that Jarvis downloads and runs itself.
    No account, no network, nothing leaves the PC. Which model answers (tiny 'fast' one or the bigger 'smart' one) is decided there."""
    name = "builtin"
    _KIND = {"setup": "model", "memory": "model", "model": "model", "engine": "network", "error": "error"}

    def configured(self):
        from Backend import LocalLLM
        try:
            return LocalLLM.engine.configured()
        except Exception:
            return False

    def _ask(self, messages, tools, temperature, max_tokens, timeout, role, force=False):
        from Backend import LocalLLM
        try:
            m, j = LocalLLM.engine.complete(role, messages, tools, temperature, max_tokens, timeout, force)
        except LocalLLM.LocalError as e:
            raise LLMError(e.user_message, self._KIND.get(e.kind, "error"), "builtin")
        _tls.model = m.name
        msg = ((j.get("choices") or [{}])[0]).get("message") or {}
        return _calls_from_openai(msg), _strip_think(msg.get("content"))

    def chat(self, messages, temperature, max_tokens, timeout, role):
        calls, text = self._ask(messages, None, temperature, max_tokens, timeout, role)
        if not text:
            raise LLMError("The built-in model returned an empty answer.", "error", "builtin")
        return text

    def chat_tools(self, messages, tools, temperature, max_tokens, timeout, role, force=False):
        calls, text = self._ask(messages, tools, temperature, max_tokens, timeout, role, force)
        if not (calls or text):
            raise LLMError("The built-in model returned an empty answer.", "error", "builtin")
        return AIMessage(text, calls)


PROVIDERS = {p.name: p for p in (Groq(), Cohere(), Ollama(), OpenAI(), Builtin())}
_COOLDOWN = {"auth": 600, "access": 600, "quota": 1800, "rate": 45, "network": 20, "model": 120}
_LOCAL = ("builtin", "ollama")


def mode() -> str:
    m = Config.get("AIMode", "").lower()
    if m in ("auto", "cloud", "local"):
        return m
    return "local" if Config.get("LLMProvider") == "ollama" else "auto"



def order(role="chat", simple=False):
    """Providers to try, best first. `simple` = a short command ('open chrome'): the small built-in model is quicker than any round trip to the cloud."""
    cloud = {"decision": ["cohere", "groq", "openai"]}.get(role, ["groq", "cohere", "openai"])
    local = list(_LOCAL)
    pref = Config.get("DecisionProvider" if role == "decision" else "ChatProvider", "auto").lower()
    if pref in _LOCAL:
        local = [pref] + [x for x in local if x != pref]
    elif pref in cloud:
        cloud = [pref] + [x for x in cloud if x != pref]
    m = mode()
    if m == "local":
        return local
    if m == "cloud":
        return cloud
    lf = Config.get("LocalFirst", "Auto").lower()
    if pref in _LOCAL or role == "background" or lf == "on" or (simple and lf != "off"):
        return local + cloud
    return cloud + local


def configured() -> bool:
    return any(PROVIDERS[n].configured() for n in order("chat"))


def last() -> dict:
    return getattr(_tls, "meta", {}) or {}


def chat(messages, temperature=0.7, max_tokens=1024, timeout=25, role="chat") -> str:
    return _dispatch(role, lambda p: p.chat(messages, temperature, max_tokens, timeout, role), _is_simple(messages))


def _is_simple(messages) -> bool:
    try:
        from Backend import LocalLLM
        return LocalLLM.looks_simple(messages)
    except Exception:
        return False


def chat_tools(messages, tools, temperature=0.3, max_tokens=900, timeout=30, role="agent", force=False) -> AIMessage:
    """One step of the agent loop: the AI answers with text, tool calls, or both. Provider fallback / cooldowns work exactly like chat().
    force=True asks the provider to REQUIRE a tool call (used when a request obviously needs one and the AI only talked)."""
    return _dispatch(role, lambda p: p.chat_tools(messages, tools, temperature, max_tokens, timeout, role, force), _is_simple(messages))


def _dispatch(role, call, simple=False):
    t_all = time.time()
    tried, failures = [], []
    for ignore_cooldown in (False, True):
        for name in order(role, simple):
            p = PROVIDERS[name]
            if not p.configured():
                continue
            if Health.cooling(name) and not ignore_cooldown:
                failures.append((name, f"cooling down ({Health.cooldown_left(name)}s)"))
                continue
            if name in tried:
                continue
            tried.append(name)
            _tls.model = ""
            t0 = time.time()
            try:
                text = call(p)
                ms = (time.time() - t0) * 1000
                Health.ok(name, ms)
                fallback = bool(failures) and name != order(role, simple)[0]
                if fallback:
                    Health.fell_back(name)
                    _emit({"type": "fallback", "to": name, "failed": [f[0] for f in failures if "cooling" not in f[1]],
                           "why": next((f[1] for f in failures if "cooling" not in f[1]), "")})
                _tls.meta = {"provider": name, "model": getattr(_tls, "model", ""), "fallback": fallback, "ms": int(ms),
                             "failed": list(failures)}
                return text
            except LLMError as e:
                e.provider = e.provider or name
                n = Health.get(name)["consecutive"] + 1
                Health.fail(name, e.user_message, e.kind, _COOLDOWN.get(e.kind, 0) if (e.kind in ("auth", "access", "quota", "rate") or n >= 2) else 0)
                failures.append((name, e.user_message))
                log.warning("AI %s failed (%s): %s", name, e.kind, e.user_message)
                _emit({"type": "failure", "provider": name, "kind": e.kind, "message": e.user_message})
            except Exception as e:      # never leak raw exceptions
                Health.fail(name, repr(e), "error")
                failures.append((name, f"unexpected error: {e.__class__.__name__}"))
                log.exception("AI %s crashed", name)
        if tried:
            break
    _tls.meta = {"failed": failures}
    if failures:
        real = [f for f in failures if "cooling" not in f[1]] or failures
        kinds = {Health.get(n)["last_kind"] for n, _ in real}
        kind = "network" if kinds == {"network"} else ("auth" if "auth" in kinds else "error")
        raise LLMError(" ".join(f"{m}" for _, m in real[:3]) + (" No other AI is available." if len(real) < 2 else ""), kind,
                       real[0][0])
    only_local = mode() == "local"
    raise LLMError("Local AI mode is on, but no local model is installed yet. Open Settings > Local AI and install the small starter model (about 400 MB)." if only_local else
                   "No AI is connected yet. Open Settings > Local AI to install Jarvis' own offline model, or add a free Groq or Cohere key in Settings > AI.", "no_key")


def diagnose(only=None):
    """Test every configured provider (or just `only`). Returns [{provider, ok, detail, models, ms}]."""
    out = []
    for name, p in PROVIDERS.items():
        if only and name != only:
            continue
        row = {"provider": name, "label": NAMES[name], "configured": p.configured(), "ok": False, "detail": "", "models": [], "ms": 0}
        if not p.configured():
            row["detail"] = ("Ollama isn't running." if name == "ollama" else
                             "Not installed yet - open Settings > Local AI." if name == "builtin" else "No API key set.")
            out.append(row)
            continue
        p.reset()
        t0 = time.time()
        try:
            row["models"] = p.discover(True)
        except LLMError as e:
            row["detail"] = e.user_message
            Health.fail(name, e.user_message, e.kind, _COOLDOWN.get(e.kind, 0))
            out.append(row)
            continue
        try:
            p.chat([{"role": "user", "content": "Reply with the single word: ready"}], 0, 8, 20, "chat")
            row["ok"], row["detail"] = True, f"OK - answered with {getattr(_tls, 'model', '') or 'default model'}"
            Health.ok(name, (time.time() - t0) * 1000)
            Health.reset_cooldown(name)
        except LLMError as e:
            row["detail"] = e.user_message
            Health.fail(name, e.user_message, e.kind, _COOLDOWN.get(e.kind, 0))
        row["ms"] = int((time.time() - t0) * 1000)
        out.append(row)
    return out


# ------------------------------------------------------------------------------------- Ollama helpers (UI)
def ollama_models():
    p = PROVIDERS["ollama"]
    return p.discover(True) if p.running(True) else []


def ollama_start():
    import subprocess, sys, shutil
    exe = shutil.which("ollama")
    if not exe:
        return False, "Ollama isn't installed. Install it from ollama.com/download."
    flags = 0x08000000 | 0x00000008 if sys.platform == "win32" else 0
    subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    for _ in range(20):
        time.sleep(0.4)
        if PROVIDERS["ollama"].running(True):
            return True, "Ollama started."
    return False, "Ollama was launched but isn't answering yet."


def ollama_pull(model, progress=lambda pct, text: None):
    """Download a model (streams progress). A download only - nothing is removed."""
    import json
    url = PROVIDERS["ollama"].url() + "/api/pull"
    try:
        with requests.post(url, json={"model": model, "stream": True}, stream=True, timeout=30) as r:
            if r.status_code != 200:
                return False, _err_message(r)
            for line in r.iter_lines():
                if not line:
                    continue
                j = json.loads(line)
                if j.get("error"):
                    return False, j["error"]
                if j.get("total"):
                    progress(int(100 * j.get("completed", 0) / j["total"]), j.get("status", ""))
                else:
                    progress(0, j.get("status", ""))
        PROVIDERS["ollama"].reset()
        return True, f"{model} is ready."
    except Exception as e:
        return False, f"Download failed: {e}"
