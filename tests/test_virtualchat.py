# -*- coding: utf-8 -*-
import datetime as dt
import random
import time

import pytest
from PyQt5.QtWidgets import QApplication

from Frontend.GUI import theme


@pytest.fixture(scope="module")
def app():
    a = QApplication.instance() or QApplication([])
    theme.apply("Dark", "Blue", "Medium")
    return a


def pump(app, n=8):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.004)


def history(n, seed=1):
    random.seed(seed)
    t = dt.datetime.now() - dt.timedelta(days=4)
    out = []
    for i in range(n):
        t += dt.timedelta(minutes=random.randint(1, 40))
        out.append({"role": "user" if i % 2 == 0 else "assistant", "content": f"msg {i} " + "lorem ipsum " * random.randint(1, 30), "ts": t.isoformat(timespec="seconds")})
    return out


@pytest.fixture()
def view(app):
    from Frontend.GUI.visuals.virtualchat import VirtualChatView
    v = VirtualChatView()
    v.resize(900, 560)
    v.show()
    yield v
    v.hide()


def test_thousands_of_messages_use_only_a_handful_of_widgets(app, view):
    t = time.time()
    view.load(history(4000))
    pump(app)
    assert time.time() - t < 2.0
    assert view.message_count() == 4000 and len(view._live) < 25
    sb = view.verticalScrollBar()
    assert sb.value() == sb.maximum()                                    # opens at the newest message


def test_scrolling_keeps_messages_exactly_where_they_should_be(app, view):
    view.load(history(1500, 2))
    pump(app)
    sb = view.verticalScrollBar()
    sb.setValue(int(sb.maximum() * 0.4)); pump(app)
    rec = view._items[next(i for i in sorted(view._live) if view._tops[i] - sb.value() > 150)]
    prev = view._tops[view._items.index(rec)] - sb.value()
    worst = 0
    for _ in range(120):
        sb.setValue(sb.value() - 25); pump(app, 2)
        cur = view._tops[view._items.index(rec)] - sb.value()
        worst = max(worst, abs((cur - prev) - 25)); prev = cur
    assert worst <= 1                                                      # no jumping while heights get measured above the viewport
    assert all(abs(w.y() - int(view._tops[i] - sb.value())) <= 1 for i, w in view._live.items())


def test_new_messages_follow_only_when_you_are_at_the_bottom(app, view):
    view.load(history(300, 3))
    pump(app)
    sb = view.verticalScrollBar()
    view.add("assistant", "fresh one"); pump(app)
    assert sb.value() == sb.maximum()
    sb.setValue(sb.maximum() // 2); pump(app)
    pos = sb.value()
    view.add("user", "while reading"); pump(app)
    assert abs(sb.value() - pos) <= 2


def test_search_filters_the_whole_history(app, view):
    msgs = history(800, 4)
    msgs[123]["content"] = "the needle is here"
    view.load(msgs); pump(app)
    view.set_filter("needle"); pump(app)
    assert [r["text"] for r in view._items if r["kind"] == "msg"] == ["the needle is here"]
    view.set_filter(""); pump(app)
    assert sum(1 for r in view._items if r["kind"] == "msg") == 800


def test_day_separators_and_old_messages_without_a_time(app, view):
    view.load([{"role": "user", "content": "very old", "ts": ""}, {"role": "assistant", "content": "today", "ts": dt.datetime.now().isoformat()}])
    texts = [r["text"] for r in view._items if r["kind"] == "sep"]
    assert texts == ["Earlier", "Today"]
