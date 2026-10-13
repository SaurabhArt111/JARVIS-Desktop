# -*- coding: utf-8 -*-
"""Real-time answers: web search (SerpAPI if configured, DuckDuckGo otherwise) + LLM."""
import datetime
import re
import html

import requests

from Backend import Config, LLM
from Backend.Chatbot import clean, remember, history, system_prompt
from Backend.Config import log

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"


def _serp(query, n=5):
    key = Config.get("SerpAPIKey")
    if not key:
        return None
    try:
        from serpapi import GoogleSearch
        res = GoogleSearch({"q": query, "num": n, "api_key": key, "engine": "google"}).get_dict()
        out = []
        for r in res.get("organic_results", [])[:n]:
            out.append((r.get("title", ""), r.get("snippet", ""), r.get("link", "")))
        return out
    except Exception as e:
        log.warning("SerpAPI failed: %s", e)
        return None


def _ddg(query, n=5):
    try:
        r = requests.post("https://html.duckduckgo.com/html/", data={"q": query},
                          headers={"User-Agent": UA}, timeout=10)
        r.raise_for_status()
        out = []
        for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>',
                             r.text, re.S):
            strip = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
            out.append((strip(m.group(2)), strip(m.group(3)), m.group(1)))
            if len(out) >= n:
                break
        return out
    except Exception as e:
        log.warning("DuckDuckGo search failed: %s", e)
        return []


def web_search(query, n=5):
    return _serp(query, n) or _ddg(query, n)


def RealtimeSearchEngine(prompt: str) -> str:
    RealtimeSearchEngine.sources = []
    results = web_search(prompt)
    if results:
        ctx = "\n".join(f"- {t}: {s}" for t, s, _ in results)
        note = f"Web search results for '{prompt}':\n{ctx}"
    else:
        note = ("Live web search returned nothing (offline or blocked). Answer from your own knowledge "
                "and say clearly that it may be out of date.")
    now = datetime.datetime.now().strftime("%A %d %B %Y, %I:%M %p")
    msgs = [{"role": "system", "content": system_prompt() + "\nAnswer the question using the search results. "
             "Be concise and factual and do not read out URLs."},
            {"role": "system", "content": f"Now: {now}\n{note}"}]
    msgs += [m for m in history()[-6:]] + [{"role": "user", "content": prompt}]
    answer = clean(LLM.chat(msgs, temperature=0.4, max_tokens=700, role="chat"))
    remember("user", prompt)
    remember("assistant", answer)
    RealtimeSearchEngine.sources = [(t, l) for t, _, l in results[:4] if l]
    return answer
