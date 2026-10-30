# -*- coding: utf-8 -*-
"""Web search (SerpAPI if configured, DuckDuckGo otherwise). The answer is worded by the brain (Backend/ai/Brain.py)."""
import re
import html

import requests

from Backend.core import Config
from Backend.core.Config import log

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
