# -*- coding: utf-8 -*-
"""Rich result cards shared by chat and the Dynamic Island. Every card takes a palette so it looks right on the
light/dark app surface AND on the island's black pill."""
import math
import time
import uuid
from urllib.parse import urlparse

from PyQt5.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget)

from Backend import Browsers, Config
from . import appicons, icons, theme

_opened = set()          # browse tokens already opened (prevents double-opening from chat + island)


def _P(pal):
    return pal or theme.C


def _label(text, pal, pt=None, bold=False, color="text", wrap=False):
    l = QLabel(text)
    l.setFont(theme.font(pt, bold))
    l.setStyleSheet(f"color: {_P(pal)[color]}; background: transparent;")
    l.setWordWrap(wrap)
    return l


def _icon_label(name, color, pal, size=22):
    l = QLabel()
    l.setPixmap(icons.pixmap(name, _P(pal)[color], size))
    l.setFixedSize(size + 4, size + 4)
    l.setStyleSheet("background: transparent;")
    return l


class _Bar(QWidget):
    def __init__(self, value, pal, colorkey="accent", h=8):
        super().__init__()
        self.value, self.colorkey, self.pal = max(0, min(100, value)), colorkey, _P(pal)
        self.setFixedHeight(h)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0, 0, self.width(), self.height())
        p.setBrush(QColor(self.pal["border"])); p.setPen(Qt.NoPen); p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        p.setBrush(QColor(self.pal[self.colorkey]))
        p.drawRoundedRect(QRectF(0, 0, max(r.height(), r.width() * self.value / 100), r.height()), r.height() / 2, r.height() / 2)


class _Ring(QWidget):
    def __init__(self, seconds, ends, pal):
        super().__init__()
        self.total, self.ends, self.pal = max(1, seconds), ends, _P(pal)
        self.setFixedSize(64, 64)
        self.label = QLabel(self); self.label.setAlignment(Qt.AlignCenter); self.label.setGeometry(0, 0, 64, 64)
        self.label.setFont(theme.font(10, True, mono=True)); self.label.setStyleSheet(f"background: transparent; color: {self.pal['text']};")
        self._t = QTimer(self); self._t.timeout.connect(self._tick); self._t.start(250)
        self._tick()

    def left(self):
        return max(0, self.ends - time.time())

    def _tick(self):
        s = int(math.ceil(self.left()))
        self.label.setText(f"{s // 60:02d}:{s % 60:02d}" if s < 3600 else f"{s // 3600}:{(s % 3600) // 60:02d}")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(5, 5, 54, 54)
        p.setPen(QPen(QColor(self.pal["border"]), 5)); p.drawEllipse(r)
        p.setPen(QPen(QColor(self.pal["warn"]), 5, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(r, 90 * 16, int(-360 * 16 * self.left() / self.total))


class _DisplayMap(QWidget):
    def __init__(self, items, pal):
        super().__init__()
        self.items, self.pal = items, _P(pal)
        self.setFixedHeight(64)
        self.setMinimumWidth(40 * max(1, len(items)) + 20)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        total_w = sum(i["w"] for i in self.items) or 1
        scale = (self.width() - 8 * len(self.items)) / total_w
        x = 0
        for it in self.items:
            w, h = max(30, it["w"] * scale), max(22, min(56, it["h"] * scale))
            r = QRectF(x, (self.height() - h) / 2, w, h)
            ac = QColor(self.pal["accent"])
            p.setPen(QPen(ac, 1.6)); p.setBrush(QColor(ac.red(), ac.green(), ac.blue(), 40)); p.drawRoundedRect(r, 6, 6)
            p.setPen(QColor(self.pal["text"])); p.setFont(theme.font(9, True))
            p.drawText(r, Qt.AlignCenter, f"{it['index']}{' ★' if it.get('primary') else ''}")
            x += w + 8


# ===================================================================== browser card
class BrowseCard(QWidget):
    """Browser-related result: shows what will open, a countdown, and lets you pick the browser/app."""
    finished = pyqtSignal(str)

    def __init__(self, card, pal, auto):
        super().__init__()
        self.pal, self.card = _P(pal), card
        self.token = card.get("token") or uuid.uuid4().hex
        self.url = card.get("url", "")
        self.links = card.get("links") or []
        self.secs = int(card.get("auto_secs", 3)) if auto and card.get("auto_secs", 3) else 0
        self._hover, self._done = False, False
        pref = Config.get("PreferredBrowser", "")
        self.browser = pref or None
        self.setStyleSheet("background: transparent;")
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        top = QHBoxLayout(); top.setSpacing(12)
        top.addWidget(_icon_label(card.get("icon", "globe"), "accent", pal, 26))
        col = QVBoxLayout(); col.setSpacing(1)
        col.addWidget(_label(card.get("title", ""), pal, 11.5, True, wrap=True))
        sub = card.get("subtitle") or (urlparse(self.url).netloc or self.url)
        col.addWidget(_label(sub, pal, 9.5, False, "muted", wrap=True))
        top.addLayout(col, 1)
        v.addLayout(top)
        for ln in self.links[:4]:
            b = QPushButton(f"  {ln['title'][:58]}   ·   {urlparse(ln['url']).netloc.replace('www.', '')}")
            b.setCursor(Qt.PointingHandCursor); b.setIcon(icons.icon("arrow-up-right", self.pal["accent"], 14))
            b.setStyleSheet(f"QPushButton{{text-align:left; background:{self.pal['panel2']}; color:{self.pal['text']}; border:none; border-radius:9px; padding:7px 10px;}}"
                            f"QPushButton:hover{{background:{self.pal['hover']}; color:{self.pal['accent']};}}")
            b.clicked.connect(lambda _=False, u=ln["url"]: self._open(u, explicit=True))
            v.addWidget(b)
        self.row = QHBoxLayout(); self.row.setSpacing(8)
        self.go = QPushButton(); self.go.setCursor(Qt.PointingHandCursor)
        self.go.setStyleSheet(f"QPushButton{{background:{self.pal['accent']}; color:white; border:none; border-radius:15px; padding:7px 16px; font-weight:600;}}"
                              f"QPushButton:hover{{background:{self.pal['accent2']};}}")
        self.go.setToolTip("Open now\nOpens the link in your default browser (or the one you chose).")
        self.go.clicked.connect(lambda: self._open(self.url, explicit=True))
        self.pick = QPushButton("Browser"); self.pick.setCursor(Qt.PointingHandCursor)
        self.pick.setIcon(icons.icon("chevron-down", self.pal["text"], 14))
        self.pick.setStyleSheet(f"QPushButton{{background:{self.pal['panel2']}; color:{self.pal['text']}; border:1px solid {self.pal['border']}; border-radius:15px; padding:7px 14px;}}"
                                f"QPushButton:hover{{border-color:{self.pal['accent']};}}")
        self.pick.setToolTip("Choose browser\nPick any installed browser, or another app, to open this link.")
        self.pick.clicked.connect(self._menu)
        self.cancel = QPushButton("Cancel"); self.cancel.setCursor(Qt.PointingHandCursor)
        self.cancel.setStyleSheet(f"QPushButton{{background:transparent; color:{self.pal['muted']}; border:none; padding:7px 10px;}} QPushButton:hover{{color:{self.pal['text']};}}")
        self.cancel.setToolTip("Cancel\nDon't open the link automatically.")
        self.cancel.clicked.connect(self._cancel)
        self.status = _label("", pal, 10, True, "ok")
        for w in (self.go, self.pick, self.cancel):
            self.row.addWidget(w)
        self.row.addWidget(self.status); self.row.addStretch()
        if self.url:
            v.addLayout(self.row)
        self._refresh_text()
        self._t = QTimer(self); self._t.timeout.connect(self._tick)
        if self.secs and self.url:
            self._t.start(1000)
        else:
            self.cancel.hide()

    def _bname(self):
        if self.browser:
            b = next((x for x in Browsers.list_browsers() if x["id"] == self.browser), None)
            if b:
                return b["name"]
        return Browsers.default_name().replace("your default browser", "default browser")

    def _refresh_text(self):
        short = self._bname().replace("Google ", "").replace("Microsoft ", "").replace("Mozilla ", "")
        self.go.setText(f"Open in {short}" + (f"  ({self.secs})" if self.secs else ""))
        self.go.setMinimumWidth(self.go.sizeHint().width() + 8)

    def enterEvent(self, e):
        self._hover = True; super().enterEvent(e)

    def leaveEvent(self, e):
        self._hover = False; super().leaveEvent(e)

    def _tick(self):
        if self._done or self._hover:
            return
        self.secs -= 1
        if self.secs <= 0:
            self._t.stop(); self._open(self.url, explicit=False)
        else:
            self._refresh_text()

    def _cancel(self):
        self._t.stop(); self.secs = 0; self.cancel.hide(); self._refresh_text()

    def _open(self, url, explicit):
        if self._done and not explicit:
            return
        if not explicit and self.token in _opened:      # another view (chat/island) already opened it
            self._mark("Opened"); return
        self._t.stop()
        ok, msg = Browsers.open_url(url, self.browser)
        if url == self.url:
            _opened.add(self.token)
        self._mark(msg if ok else msg, ok)

    def _mark(self, msg, ok=True):
        self._done = True
        for w in (self.go, self.pick, self.cancel):
            w.hide()
        self.status.setText(("✓ " if ok else "⚠ ") + msg)
        self.status.setStyleSheet(f"color: {self.pal['ok' if ok else 'err']}; background: transparent; font-weight:600;")
        self.finished.emit(msg)

    def _menu(self):
        self._hover = True
        m = QMenu(self)
        remember = {"on": False}
        for b in Browsers.list_browsers():
            a = m.addAction(b["name"] + ("  (default)" if b.get("default") else ""))
            a.triggered.connect(lambda _=False, bid=b["id"]: self._chosen(bid, remember["on"]))
        m.addSeparator()
        other = m.addAction("Choose another app…")
        other.triggered.connect(self._other)
        rem = m.addAction("Remember my choice"); rem.setCheckable(True)
        rem.toggled.connect(lambda on: remember.__setitem__("on", on))
        m.exec_(self.pick.mapToGlobal(self.pick.rect().bottomLeft()))
        self._hover = False

    def _chosen(self, bid, remember):
        self.browser = bid
        if remember:
            Config.save({"PreferredBrowser": bid})
        self._open(self.url, explicit=True)

    def _other(self):
        path, _ = QFileDialog.getOpenFileName(None, "Choose a browser or app to open this link", "C:/Program Files",
                                              "Programs (*.exe);;All files (*)")
        if path:
            b = Browsers.add_custom(path)
            if b:
                self._chosen(b["id"], False)


# ===================================================================== builder
def build(card: dict, parent=None, pal=None, auto=True) -> QWidget:
    """Return a widget for the card dict, or None."""
    if not card:
        return None
    pal = _P(pal)
    t = card.get("type")
    if t == "browse":
        return BrowseCard(card, pal, auto)
    w = QWidget(parent)
    w.setStyleSheet("background: transparent;")
    lay = None
    if t not in ("windows", "stats", "device"):          # list cards own a vertical layout instead (one layout per widget!)
        lay = QHBoxLayout(w); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(12)

    if t == "level":
        lay.addWidget(_icon_label(card.get("icon", "volume-2"), "accent", pal, 26))
        col_ = QVBoxLayout(); col_.setSpacing(5)
        top = QHBoxLayout(); top.addWidget(_label(card.get("label", ""), pal, 10, True)); top.addStretch()
        top.addWidget(_label(f"{int(card.get('value', 0))}%", pal, 10, True, "accent"))
        col_.addLayout(top); col_.addWidget(_Bar(card.get("value", 0), pal))
        lay.addLayout(col_, 1)
    elif t == "timer":
        lay.addWidget(_Ring(card["seconds"], card["ends"], pal))
        col_ = QVBoxLayout(); col_.setSpacing(2)
        col_.addWidget(_label(card.get("label", "Timer"), pal, 12, True)); col_.addWidget(_label("Counting down", pal, 9, False, "muted"))
        lay.addLayout(col_, 1)
    elif t == "weather":
        lay.addWidget(_icon_label("cloud", "accent", pal, 34)); lay.addWidget(_label(f"{card['temp']}°", pal, 28, True))
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card["city"], pal, 11, True)); col_.addWidget(_label(card["desc"], pal, 10, False, "muted"))
        col_.addWidget(_label(f"Feels {card['feels']}°  ·  {card['humidity']}% humidity  ·  {card['wind']} km/h", pal, 9, False, "muted"))
        lay.addLayout(col_, 1)
    elif t == "window":
        if card.get("exe"):
            ic = QLabel(); ic.setPixmap(appicons.pixmap(card["exe"], card.get("process", "?"), 30)); ic.setFixedSize(34, 34); ic.setStyleSheet("background:transparent;")
            lay.addWidget(ic)
        else:
            lay.addWidget(_icon_label("layout", "accent", pal, 26))
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card.get("verb", ""), pal, 9, False, "muted"))
        title = card.get("title", "")
        col_.addWidget(_label(title if len(title) < 46 else title[:44] + "…", pal, 11, True))
        lay.addLayout(col_, 1)
        lay.addWidget(_label(f"Display {card.get('display', 1)}", pal, 9.5, True, "accent"))
    elif t == "windows":
        v = QVBoxLayout(w); v.setSpacing(4)
        for it in card["items"][:6]:
            row = QHBoxLayout(); row.setSpacing(8)
            if it.get("exe"):
                ic = QLabel(); ic.setPixmap(appicons.pixmap(it["exe"], it["process"], 18)); ic.setFixedSize(20, 20); ic.setStyleSheet("background:transparent;")
                row.addWidget(ic)
            else:
                row.addWidget(_icon_label("minus" if it.get("min") else "square", "muted", pal, 12))
            row.addWidget(_label(f"{it['process'].title()}  ·  {it['title'][:34]}", pal, 9.5), 1)
            row.addWidget(_label(f"D{it['display']}", pal, 9, True, "accent"))
            v.addLayout(row)
        return w
    elif t == "displays":
        lay.addWidget(_DisplayMap(card["items"], pal)); lay.addStretch()
    elif t == "stats":
        v = QVBoxLayout(w); v.setSpacing(5)
        for k, label in (("cpu", "CPU"), ("ram", "Memory"), ("disk", "Disk")):
            row = QHBoxLayout(); row.setSpacing(10)
            lab = _label(label, pal, 9, True, "muted"); lab.setFixedWidth(52); row.addWidget(lab)
            row.addWidget(_Bar(card.get(k, 0), pal, "warn" if card.get(k, 0) > 80 else "accent"), 1)
            row.addWidget(_label(f"{card.get(k, 0):.0f}%", pal, 9.5, True))
            v.addLayout(row)
        b = card.get("battery")
        if b:
            row = QHBoxLayout(); row.addWidget(_icon_label("battery-charging" if b["plugged"] else "battery", "ok", pal, 14))
            row.addWidget(_label(f"Battery {b['percent']}%" + ("  ·  charging" if b["plugged"] else ""), pal, 9.5)); row.addStretch(); v.addLayout(row)
        return w
    elif t == "shot":
        from PyQt5.QtGui import QGuiApplication, QImage, QPixmap
        import os, subprocess, sys as _sys
        path = card["path"]
        pm = QPixmap(path)
        thumb = QLabel(); thumb.setFixedSize(116, 72); thumb.setStyleSheet("background: transparent; border-radius: 8px;")
        if not pm.isNull():
            thumb.setPixmap(pm.scaled(116, 72, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation).copy(0, 0, 116, 72))
        lay.addWidget(thumb)
        col_ = QVBoxLayout(); col_.setSpacing(6)
        col_.addWidget(_label(card.get("title", "Screenshot saved"), pal, 11.5, True))
        col_.addWidget(_label(card.get("subtitle", ""), pal, 9, False, "muted"))
        row = QHBoxLayout(); row.setSpacing(6)
        def mk(text, ic, tip, fn):
            b = QPushButton("  " + text); b.setCursor(Qt.PointingHandCursor); b.setIcon(icons.icon(ic, pal["text"], 14)); b.setToolTip(tip)
            b.setStyleSheet(f"QPushButton{{background:{pal['panel2']}; color:{pal['text']}; border:1px solid {pal['border']}; border-radius:13px; padding:5px 11px;}}"
                            f"QPushButton:hover{{border-color:{pal['accent']}; color:{pal['accent']};}}")
            b.setMinimumWidth(b.sizeHint().width() + 6); b.clicked.connect(fn); row.addWidget(b)
        def opn():
            try:
                os.startfile(path)
            except Exception:
                pass
        def folder():
            try:
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)]) if _sys.platform == "win32" else None
            except Exception:
                pass
        mk("Open", "image", "Open\nView the screenshot in your image viewer.", opn)
        mk("Folder", "folder", "Show in folder\nReveal the file in File Explorer.", folder)
        mk("Copy", "copy", "Copy image\nPut the screenshot on the clipboard so you can paste it.", lambda: QGuiApplication.clipboard().setImage(QImage(path)))
        row.addStretch(); col_.addLayout(row)
        lay.addLayout(col_, 1)
    elif t == "notify":
        lay.addWidget(_icon_label(card.get("icon", "bell"), "warn", pal, 28))
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card.get("title", ""), pal, 12, True)); col_.addWidget(_label(card.get("subtitle", ""), pal, 10, False, "muted", wrap=True))
        lay.addLayout(col_, 1)
    elif t == "device":
        v = QVBoxLayout(w); v.setSpacing(5)
        for k, val in card["rows"][:6]:
            row = QHBoxLayout(); row.setSpacing(10)
            lab = _label(k, pal, 9, True, "muted"); lab.setFixedWidth(78); row.addWidget(lab)
            row.addWidget(_label(val, pal, 9.5, wrap=True), 1)
            v.addLayout(row)
        return w
    else:  # info
        lay.addWidget(_icon_label(card.get("icon", "check-circle"), "accent", pal, 26))
        col_ = QVBoxLayout(); col_.setSpacing(1)
        col_.addWidget(_label(card.get("title", ""), pal, 12, True, wrap=True))
        if card.get("subtitle"):
            col_.addWidget(_label(card["subtitle"], pal, 9.5, False, "muted", wrap=True))
        lay.addLayout(col_, 1)
    return w
