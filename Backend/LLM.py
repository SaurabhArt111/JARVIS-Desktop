# -*- coding: utf-8 -*-
"""LLM gateway with provider fallback and friendly errors.

Providers: Groq (default), Ollama (local/offline), any OpenAI-compatible API.
Failures never crash the app; they raise `LLMError` with a message that is safe
to show/speak to the user.
"""
import json
import time

import requests

from Backend import Config
from Backend.Config import log


class LLMError(Exception):
    def __init__(self, user_message: str, kind: str = "error"):
        super().__init__(user_message)
        self.user_message = user_message
        self.kind = kind  # no_key | auth | rate | network | model | error


def _groq_models():
    primary = Config.get("ModelName", "llama-3.3-70b-versatile")
    out = []
    for m in (primary, "llama-3.3-70b-versatile", "llama-3.1-8b-instant"):
        if m and m not in out:
            out.append(m)
    return out


def _classify(exc: Exception) -> LLMError:
    s = str(exc).lower()
    if "401" in s or "invalid api key" in s or "authentication" in s:
        return LLMError("My AI key was rejected. Please check the API key in Settings.", "auth")
    if "429" in s or "rate limit" in s or "rate_limit" in s:
        return LLMError("I'm being rate limited by the AI service. Give me a few seconds.", "rate")
    if any(w in s for w in ("connection", "timed out", "timeout", "resolve", "unreachable", "network")):
        return LLMError("I can't reach the AI service. Check your internet connection.", "network")
    if "model" in s and any(w in s for w in ("not found", "decommission", "does not exist", "deprecated")):
        return LLMError("The selected AI model isn't available. Pick another one in Settings.", "model")
    return LLMError(f"The AI service returned an error: {str(exc)[:140]}", "error")


class _Groq:
    name = "groq"

    def available(self):
        return bool(Config.get("GroqAPIKey"))

    def chat(self, messages, temperature, max_tokens, timeout):
        from groq import Groq
        client = Groq(api_key=Config.get("GroqAPIKey"), timeout=timeout, max_retries=1)
        last = None
        for model in _groq_models():
            try:
                r = client.chat.completions.create(model=model, messages=messages,
                                                   temperature=temperature, max_tokens=max_tokens)
                return (r.choices[0].message.content or "").strip()
            except Exception as e:  # try next model on model errors only
                last = _classify(e)
                log.warning("Groq model %s failed: %s", model, e)
                if last.kind != "model":
                    raise last
        raise last or LLMError("No AI model responded.")


class _Ollama:
    name = "ollama"

    def available(self):
        return Config.get("LLMProvider") == "ollama"

    def chat(self, messages, temperature, max_tokens, timeout):
        url = Config.get("OllamaURL", "http://localhost:11434").rstrip("/") + "/api/chat"
        try:
            r = requests.post(url, json={
                "model": Config.get("OllamaModel", "llama3.1"), "messages": messages, "stream": False,
                "options": {"temperature": temperature, "num_predict": max_tokens}}, timeout=timeout)
            r.raise_for_status()
            return r.json()["message"]["content"].strip()
        except Exception as e:
            raise LLMError("Local Ollama isn't responding. Is it running?", "network") from e


class _OpenAI:
    name = "openai"

    def available(self):
        return bool(Config.get("OpenAIAPIKey"))

    def chat(self, messages, temperature, max_tokens, timeout):
        url = Config.get("OpenAIBaseURL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
        try:
            r = requests.post(url, headers={"Authorization": f"Bearer {Config.get('OpenAIAPIKey')}"},
                              json={"model": Config.get("OpenAIModel", "gpt-4o-mini"), "messages": messages,
                                    "temperature": temperature, "max_tokens": max_tokens}, timeout=timeout)
            if r.status_code == 401:
                raise LLMError("My AI key was rejected. Please check the API key in Settings.", "auth")
            r.raise_for_status()
            return r.json()["choices"][0]["message"]["content"].strip()
        except LLMError:
            raise
        except Exception as e:
            raise _classify(e) from e


_PROVIDERS = {"groq": _Groq(), "ollama": _Ollama(), "openai": _OpenAI()}


def configured() -> bool:
    return any(p.available() for p in _PROVIDERS.values())


def status_text() -> str:
    if configured():
        return "online"
    return "no_key"


def chat(messages, temperature=0.7, max_tokens=1024, timeout=25) -> str:
    """Send a chat completion. Tries the preferred provider, then the others."""
    pref = Config.get("LLMProvider", "groq")
    order = [pref] + [n for n in _PROVIDERS if n != pref]
    errors = []
    for name in order:
        p = _PROVIDERS[name]
        if not p.available():
            continue
        for attempt in (1, 2):
            try:
                text = p.chat(messages, temperature, max_tokens, timeout)
                if text:
                    return text
                raise LLMError("The AI returned an empty answer.")
            except LLMError as e:
                errors.append(e)
                log.warning("LLM %s attempt %d: %s", name, attempt, e.user_message)
                if e.kind in ("auth", "model", "no_key") or attempt == 2:
                    break
                time.sleep(0.8)
    if errors:
        raise errors[0]
    raise LLMError("I need an AI key to answer that. Open Settings and add your Groq API key "
                   "(free at console.groq.com), or choose a local Ollama model.", "no_key")
