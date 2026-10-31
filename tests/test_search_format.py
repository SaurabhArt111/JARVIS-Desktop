# -*- coding: utf-8 -*-
"""Web research (search -> read the pages -> pick the passages that answer) and how answers are formatted in the chat."""
import pytest

from Backend.ai import RealtimeSearchEngine as R
from Frontend.GUI.markdown import plain, to_html

DDG = """<a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fnews.example.com%2Fmatch&amp;rut=x">India beat Australia</a>
<a class="result__snippet">India won the final by five wickets.</a>
<a class="result__a" href="https://sport.example.org/report">Match report</a><a class="result__snippet">A thrilling chase at the stadium.</a>"""
PAGE1 = """<html><nav><p>Home News Sport Menu items that are long enough to look like text</p></nav><article>
<p>India won the final against Australia by five wickets on Sunday, chasing 241 with two overs to spare.</p>
<p>Virat Kohli scored an unbeaten 88 and was named player of the match in front of a full crowd.</p>
<p>The weather stayed dry for the whole evening and the pitch was described as excellent for batting by both captains.</p>
""" + "<p>Filler paragraph about unrelated things like ticket prices and parking at the venue for visitors.</p>" * 6 + "</article><footer><p>Copyright lines</p></footer></html>"
PAGE2 = "<html><body><p>The report says the chase at the stadium was led by Kohli, who finished on 88 not out.</p></body></html>"


class Resp:
    def __init__(self, text="", status=200, ctype="text/html", js=None):
        self.text, self.status_code, self.headers, self._js, self.encoding = text, status, {"Content-Type": ctype}, js, "utf-8"

    def raise_for_status(self):
        pass

    def json(self):
        return self._js

    def iter_content(self, n):
        yield self.text.encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.fixture()
def web(monkeypatch):
    from Backend.core import Config
    Config.save({"SerpAPIKey": ""})
    monkeypatch.setattr(R.requests, "post", lambda url, **k: Resp(DDG))
    pages = {"https://news.example.com/match": PAGE1, "https://sport.example.org/report": PAGE2}
    monkeypatch.setattr(R.requests, "get", lambda url, **k: Resp(pages.get(url, ""), 200 if url in pages else 404))


def test_duckduckgo_links_are_unwrapped_to_the_real_pages(web):
    rs = R.web_search("who won the final")
    assert [u for _, _, u in rs] == ["https://news.example.com/match", "https://sport.example.org/report"]


def test_page_text_keeps_the_article_and_drops_menus():
    t = R.page_text(PAGE1)
    assert "five wickets" in t and "Menu items" not in t and "Copyright" not in t


def test_research_reads_the_pages_and_picks_the_answering_passages(web):
    r = R.research("who was player of the match in the final India Australia")
    texts = " ".join(p[3] for p in r["passages"])
    assert "Kohli" in texts and "player of the match" in texts
    assert r["sources"][0][1].startswith("https://")
    assert "parking" not in r["passages"][0][3]                                   # the best passage is the relevant one


def test_web_search_tool_hands_passages_and_sources_to_the_answer(web):
    from Backend.ai import Tools
    o = Tools.execute("web_search", {"query": "india australia final result"}, None)
    assert o.ok and o.info and "[1]" in o.text and "today is" in o.text
    assert o.result.extra["sources"]


def test_markdown_is_rendered_and_never_injects_html():
    h = to_html("**Steps:**\n1. Open Settings\n2. Click *Save*\n- uses `pip install x`\n<script>alert(1)</script> see https://example.com")
    assert "<b>Steps:</b>" in h and "<ol" in h and "<li>Open Settings</li>" in h and "<i>Save</i>" in h and "<ul" in h
    assert "font-family:Consolas" in h and "&lt;script&gt;" in h and "<script>" not in h and 'href="https://example.com"' in h
    assert plain("**Done** - see [the docs](https://x.y)") == "Done - see the docs"


def test_chat_answers_keep_their_formatting_for_the_screen():
    from Backend.ai import Chatbot
    assert Chatbot.clean("**Tip:**\n* first\n* second") == "**Tip:**\n- first\n- second"
