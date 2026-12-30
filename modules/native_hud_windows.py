"""
modules/native_hud_windows.py
─────────────────────────────────────────────────────
Native PyQt6 Floating HUD Windows for J.A.R.V.I.S. (NO web browser required).
Pairs directly with modules/dynamic_island.py:
  1. FloatingResearchWallWindow — frameless multi-card library wall pulled from
     jarvis_core.research_wall.
  2. LiveVisionOverlayWindow    — live webcam feed (optional lazy cv2) with
     tactical glowing corner-bracket boxes driven by jarvis_core.vision_hud.
"""

from __future__ import annotations

import base64
import logging
import os
import sys
from typing import Any, Dict, List, Optional

logger = logging.getLogger("JARVIS.NativeHUD")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from PyQt6.QtCore import Qt, QTimer, QRectF, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

KIND_COLORS = {
    "doc": "#a78bfa",
    "report": "#38bdf8",
    "relation": "#fbbf24",
    "metric": "#34d399",
    "log": "#94a3b8",
    "overview": "#38bdf8",
    "price": "#34d399",
    "google": "#4285f4",
    "youtube": "#ff0033",
    "tiktok": "#00f2ea",
    "facebook": "#1877f2",
    "instagram": "#e1306c",
    "x": "#e2e8f0",
    "reddit": "#ff6600",
    "images": "#c084fc",
}


def notify_island(title: str, message: str, icon: str = "⚡", answer_query: str = "") -> None:
    """Safely send native notifications to the Dynamic Island without crashing if offline."""
    try:
        from modules.dynamic_island import send_answer_to_island, send_toast_to_island

        if answer_query:
            send_answer_to_island(answer_query, message)
        else:
            send_toast_to_island(title, message, icon)
    except Exception as exc:
        logger.debug(f"[NativeHUD] Dynamic Island IPC skipped: {exc}")


class _ResearchCardWidget(QFrame):
    """Single sleek translucent HUD card inside FloatingResearchWallWindow."""

    def __init__(self, card: Dict[str, Any], parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        accent = KIND_COLORS.get(str(card.get("kind", "report")), "#38bdf8")
        self.setStyleSheet(
            f"""
            QFrame {{
                background: rgba(8, 16, 32, 232);
                border: 1px solid rgba(56, 189, 248, 0.30);
                border-top: 3px solid {accent};
                border-radius: 10px;
            }}
            QLabel {{
                background: transparent;
                border: none;
            }}
            """
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)

        title = QLabel(str(card.get("title") or "Untitled"))
        title.setWordWrap(True)
        title.setStyleSheet("color: #f8fafc; font-size: 13px; font-weight: 700;")
        layout.addWidget(title)

        sub = QLabel(str(card.get("subtitle") or card.get("source") or ""))
        sub.setStyleSheet(f"color: {accent}; font-size: 10px; font-weight: 600;")
        layout.addWidget(sub)

        body = QLabel(str(card.get("body") or ""))
        body.setWordWrap(True)
        body.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        body.setStyleSheet("color: #cbd5e1; font-size: 11px;")
        layout.addWidget(body, 1)

        tags = card.get("tags") or []
        if tags:
            tag_lbl = QLabel("  ".join(f"#{t}" for t in tags[:4]))
            tag_lbl.setStyleSheet("color: #38bdf8; font-size: 10px;")
            layout.addWidget(tag_lbl)


FILTER_GROUPS: Dict[str, Optional[tuple]] = {
    "ทั้งหมด": None,
    "เว็บ": ("overview", "google", "report"),
    "วิดีโอ": ("youtube", "tiktok"),
    "โซเชียล": ("facebook", "instagram", "x", "reddit"),
    "ราคา": ("price", "metric"),
    "คลังในเครื่อง": ("doc", "relation", "log"),
}


class FloatingResearchWallWindow(QWidget):
    """Native PyQt6 floating multi-card Research Wall (no browser required)."""

    def __init__(self, base_dir: str = ROOT_DIR, initial_topic: str = "") -> None:
        super().__init__()
        self.base_dir = base_dir
        self._all_cards: List[Dict[str, Any]] = []
        self._current_topic: str = ""
        self._active_filter: str = "ทั้งหมด"
        self._filter_buttons: Dict[str, QPushButton] = {}
        self.setWindowTitle("J.A.R.V.I.S. — Native Research Wall")
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(980, 620)
        self._build_ui()
        if initial_topic:
            self.topic_input.setText(initial_topic)
            self.pull_topic(initial_topic)

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        shell = QFrame(self)
        shell.setStyleSheet(
            """
            QFrame#hudShell {
                background: rgba(5, 10, 22, 238);
                border: 1px solid rgba(56, 189, 248, 0.45);
                border-radius: 14px;
            }
            """
        )
        shell.setObjectName("hudShell")
        outer.addWidget(shell)

        root = QVBoxLayout(shell)
        root.setContentsMargins(16, 12, 16, 14)
        root.setSpacing(10)

        # Header bar
        hdr = QHBoxLayout()
        brand = QLabel("◆ J.A.R.V.I.S. // NATIVE RESEARCH WALL")
        brand.setStyleSheet("color: #38bdf8; font-size: 13px; font-weight: 700; letter-spacing: 1px;")
        hdr.addWidget(brand)
        hdr.addStretch(1)
        self.count_lbl = QLabel("0 การ์ด")
        self.count_lbl.setStyleSheet("color: #94a3b8; font-size: 11px;")
        hdr.addWidget(self.count_lbl)

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 28)
        close_btn.setStyleSheet(
            "QPushButton { background: rgba(255,46,85,0.22); color: #ffe4e6; border: 1px solid #ff2e55; border-radius: 6px; }"
            "QPushButton:hover { background: rgba(255,46,85,0.45); }"
        )
        close_btn.clicked.connect(self.close)
        hdr.addWidget(close_btn)
        root.addLayout(hdr)

        # Search row
        bar = QHBoxLayout()
        self.topic_input = QLineEdit()
        self.topic_input.setPlaceholderText("พิมพ์หัวข้อที่ต้องการกางข้อมูล เช่น JARVIS, ESP32, Arduino...")
        self.topic_input.setStyleSheet(
            "QLineEdit { background: rgba(2,6,16,0.9); border: 1px solid rgba(56,189,248,0.35); "
            "border-radius: 7px; padding: 7px 10px; color: #e2e8f0; font-size: 12px; }"
        )
        self.topic_input.returnPressed.connect(lambda: self.pull_topic(self.topic_input.text()))
        bar.addWidget(self.topic_input, 1)

        pull_btn = QPushButton("ดึงข้อมูลขึ้นจอ")
        pull_btn.setStyleSheet(
            "QPushButton { background: rgba(56,189,248,0.22); color: #e0f2fe; border: 1px solid #38bdf8; "
            "border-radius: 7px; padding: 7px 14px; font-weight: 600; }"
            "QPushButton:hover { background: rgba(56,189,248,0.38); }"
        )
        pull_btn.clicked.connect(lambda: self.pull_topic(self.topic_input.text()))
        bar.addWidget(pull_btn)

        clr_btn = QPushButton("เคลียร์")
        clr_btn.setStyleSheet(
            "QPushButton { background: rgba(148,163,184,0.15); color: #cbd5e1; border: 1px solid #475569; "
            "border-radius: 7px; padding: 7px 12px; }"
        )
        clr_btn.clicked.connect(self.clear_cards)
        bar.addWidget(clr_btn)
        root.addLayout(bar)

        # Platform / source filter bar
        flt_row = QHBoxLayout()
        flt_row.setSpacing(6)
        for label in FILTER_GROUPS.keys():
            fb = QPushButton(label)
            fb.setCheckable(True)
            fb.setChecked(label == "ทั้งหมด")
            fb.setCursor(Qt.CursorShape.PointingHandCursor)
            fb.setStyleSheet(
                "QPushButton { background: rgba(15,23,42,0.75); color: #94a3b8; border: 1px solid #334155; "
                "border-radius: 12px; padding: 3px 10px; font-size: 11px; }"
                "QPushButton:checked { background: rgba(56,189,248,0.28); color: #e0f2fe; border: 1px solid #38bdf8; font-weight: 600; }"
            )
            fb.clicked.connect(lambda _checked=False, name=label: self.set_filter(name))
            self._filter_buttons[label] = fb
            flt_row.addWidget(fb)
        flt_row.addStretch(1)
        root.addLayout(flt_row)

        # Scrollable card grid
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.grid_host = QWidget()
        self.grid_host.setStyleSheet("background: transparent;")
        self.grid = QGridLayout(self.grid_host)
        self.grid.setSpacing(10)
        self.grid.setContentsMargins(0, 0, 4, 0)
        scroll.setWidget(self.grid_host)
        root.addWidget(scroll, 1)

    def pull_topic(self, topic: str) -> Dict[str, Any]:
        from jarvis_core.research_wall import pull_research_wall

        clean = (topic or "").strip()
        if not clean:
            return {"count": 0, "cards": []}
        state = pull_research_wall(clean, self.base_dir)
        self.render_cards(state.get("cards") or [], topic=clean)
        notify_island(
            "Research Wall",
            f"กางข้อมูล '{clean}' จำนวน {state.get('count', 0)} การ์ด",
            icon="🗂️",
        )
        return state

    def clear_cards(self) -> None:
        from jarvis_core.research_wall import clear_research_wall

        clear_research_wall()
        self.render_cards([], topic="")

    def set_filter(self, name: str) -> None:
        if name not in FILTER_GROUPS:
            return
        self._active_filter = name
        for k, btn in self._filter_buttons.items():
            btn.setChecked(k == name)
        self._render_filtered()

    def _render_filtered(self) -> None:
        while self.grid.count():
            item = self.grid.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()
        allowed = FILTER_GROUPS.get(self._active_filter)
        shown = [
            c for c in self._all_cards
            if allowed is None or str(c.get("kind") or "").lower() in allowed
        ]
        cols = 3
        for idx, card in enumerate(shown):
            self.grid.addWidget(_ResearchCardWidget(card, self.grid_host), idx // cols, idx % cols)
        label = f"{len(shown)}/{len(self._all_cards)} การ์ด" if allowed is not None else f"{len(shown)} การ์ด"
        if self._current_topic:
            label += f" • '{self._current_topic}'"
        self.count_lbl.setText(label)

    def render_cards(self, cards: List[Dict[str, Any]], topic: str = "") -> None:
        self._all_cards = list(cards)
        self._current_topic = topic
        self._render_filtered()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)


class SingleFloatingCardWindow(QWidget):
    """
    Independent frameless, draggable floating card placed directly on the Windows desktop
    (just like the floating report wall in the ROSE clip — no enclosing container box!).
    """

    _image_fetched = pyqtSignal(bytes)

    def __init__(
        self,
        card: Dict[str, Any],
        on_close_all=None,
        card_width: int = 310,
        card_height: int = 235,
    ) -> None:
        super().__init__()
        self._on_close_all = on_close_all
        self._drag_offset = None
        self._card_width = card_width
        self._img_lbl: Optional[QLabel] = None
        accent = KIND_COLORS.get(str(card.get("kind", "report")), "#38bdf8")

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(card_width, card_height)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        frame = QFrame(self)
        frame.setStyleSheet(
            f"""
            QFrame {{
                background: rgba(6, 12, 26, 232);
                border: 1px solid rgba(56, 189, 248, 0.36);
                border-top: 3px solid {accent};
                border-radius: 10px;
            }}
            QLabel {{
                background: transparent;
                border: none;
            }}
            QScrollArea {{
                background: transparent;
                border: none;
            }}
            QScrollBar:vertical {{
                width: 4px;
                background: transparent;
            }}
            QScrollBar::handle:vertical {{
                background: rgba(148, 163, 184, 0.38);
                border-radius: 2px;
            }}
            """
        )
        outer.addWidget(frame)

        layout = QVBoxLayout(frame)
        layout.setContentsMargins(12, 8, 12, 9)
        layout.setSpacing(4)

        hdr = QHBoxLayout()
        badge = QLabel(str(card.get("kind") or "info").upper())
        badge.setStyleSheet(
            f"background: rgba(15,23,42,0.9); color: {accent}; border: 1px solid {accent}; "
            "border-radius: 4px; padding: 1px 5px; font-size: 8px; font-weight: 700;"
        )
        hdr.addWidget(badge)

        title = QLabel(str(card.get("title") or "Report"))
        title.setWordWrap(True)
        title.setStyleSheet("color: #f8fafc; font-size: 11px; font-weight: 700;")
        hdr.addWidget(title, 1)

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(20, 20)
        close_btn.setToolTip("ปิดการ์ดนี้ (Esc = ปิดทั้งหมด)")
        close_btn.setStyleSheet(
            "QPushButton { background: transparent; color: #94a3b8; border: none; font-size: 11px; }"
            "QPushButton:hover { color: #ff2e55; }"
        )
        close_btn.clicked.connect(self.close)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        sub = QLabel(str(card.get("subtitle") or card.get("source") or ""))
        sub.setStyleSheet(f"color: {accent}; font-size: 10px; font-weight: 600;")
        layout.addWidget(sub)

        body_scroll = QScrollArea()
        body_scroll.setWidgetResizable(True)
        body_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QLabel(str(card.get("body") or ""))
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        body.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        body.setStyleSheet("color: #cbd5e1; font-size: 10.5px; padding-right: 3px;")
        body_scroll.setWidget(body)
        layout.addWidget(body_scroll, 1)

        # Optional thumbnail preview (base64 loads instantly; remote URL fetches asynchronously)
        raw_b64 = card.get("image_base64")
        img_url = str(card.get("image_url") or "").strip()
        if raw_b64:
            pix = self._decode_base64_pixmap(raw_b64)
            if pix is not None:
                self._attach_pixmap(layout, pix)
        elif img_url.startswith(("http://", "https://")):
            self._img_lbl = QLabel("กำลังโหลดตัวอย่างภาพ...")
            self._img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._img_lbl.setStyleSheet("color: #64748b; font-size: 9px;")
            self._img_lbl.setMaximumHeight(82)
            layout.addWidget(self._img_lbl)
            self._image_fetched.connect(self._on_remote_image_ready)
            self._start_async_image_fetch(img_url)

        # Optional clickable platform links
        links = card.get("links") or []
        if links:
            btn_row = QHBoxLayout()
            btn_row.setSpacing(4)
            for lnk in links[:2]:
                url = str(lnk.get("url") or "").strip()
                lbl_txt = str(lnk.get("label") or "เปิดดู ↗")[:22]
                if not url.startswith(("http://", "https://")):
                    continue
                b = QPushButton(lbl_txt)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setToolTip(url)
                b.setStyleSheet(
                    f"QPushButton {{ background: rgba(15,23,42,0.85); color: {accent}; "
                    f"border: 1px solid {accent}; border-radius: 5px; padding: 3px 6px; font-size: 9px; }}"
                    f"QPushButton:hover {{ background: {accent}; color: #050912; }}"
                )
                b.clicked.connect(lambda _checked=False, u=url: QDesktopServices.openUrl(QUrl(u)))
                btn_row.addWidget(b)
            layout.addLayout(btn_row)

        tags = card.get("tags") or []
        if tags:
            tag_lbl = QLabel("  ".join(f"#{t}" for t in tags[:4]))
            tag_lbl.setStyleSheet(f"color: {accent}; font-size: 9px;")
            layout.addWidget(tag_lbl)

    def _attach_pixmap(self, layout: QVBoxLayout, pix: QPixmap) -> None:
        lbl = QLabel()
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setPixmap(
            pix.scaled(
                max(80, self._card_width - 28),
                82,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        layout.addWidget(lbl)
        self._img_lbl = lbl

    def _on_remote_image_ready(self, raw: bytes) -> None:
        if self._img_lbl is None:
            return
        if not raw:
            self._img_lbl.hide()
            return
        pix = QPixmap()
        if pix.loadFromData(raw):
            self._img_lbl.setText("")
            self._img_lbl.setPixmap(
                pix.scaled(
                    max(80, self._card_width - 28),
                    82,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        else:
            self._img_lbl.hide()

    def _start_async_image_fetch(self, img_url: str) -> None:
        import threading

        def _worker() -> None:
            raw = b""
            try:
                import urllib.request

                req = urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=4) as resp:  # nosec B310
                    raw = resp.read(512 * 1024)
            except Exception:
                raw = b""
            try:
                self._image_fetched.emit(raw)
            except RuntimeError:
                pass

        threading.Thread(target=_worker, daemon=True, name="hud-img-fetch").start()

    @staticmethod
    def _decode_base64_pixmap(raw_b64: str) -> Optional[QPixmap]:
        try:
            data = raw_b64.split(",", 1)[1] if "," in raw_b64 else raw_b64
            pix = QPixmap()
            if pix.loadFromData(base64.b64decode(data)):
                return pix
        except Exception:
            pass
        return None

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape and callable(self._on_close_all):
            self._on_close_all()
            return
        super().keyPressEvent(event)


def _layout_state_path(base_dir: str = ROOT_DIR) -> str:
    return os.path.join(base_dir, "data", ".last_card_layout.json")


def _close_signal_path(base_dir: str = ROOT_DIR) -> str:
    return os.path.join(base_dir, "data", ".close_research_wall")


def _pid_file_path(base_dir: str = ROOT_DIR) -> str:
    return os.path.join(base_dir, "data", ".research_wall_pid")


def _load_prev_positions(base_dir: str = ROOT_DIR) -> List[tuple]:
    import json

    p = _layout_state_path(base_dir)
    if not os.path.exists(p):
        return []
    try:
        data = json.load(open(p, "r", encoding="utf-8"))
        raw = data.get("positions") or []
        return [(int(x), int(y)) for x, y in raw if isinstance(x, (int, float)) and isinstance(y, (int, float))][:20]
    except Exception:
        return []


def _save_positions(positions: List[tuple], seed: int, base_dir: str = ROOT_DIR) -> None:
    import json

    p = _layout_state_path(base_dir)
    try:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"seed": seed, "positions": [[x, y] for x, y in positions]}, f)
    except OSError:
        pass


def signal_close_desktop_cards(base_dir: str = ROOT_DIR) -> bool:
    """Signal any running floating desktop card window(s) to close gracefully."""
    import time as _t

    sig = _close_signal_path(base_dir)
    os.makedirs(os.path.dirname(sig), exist_ok=True)
    with open(sig, "w", encoding="utf-8") as f:
        f.write(str(_t.time()))

    # Also terminate PID gently if still alive after signal
    pid_file = _pid_file_path(base_dir)
    if os.path.exists(pid_file):
        try:
            pid = int(open(pid_file, "r", encoding="utf-8").read().strip())
            if pid > 0 and pid != os.getpid():
                import signal as _sig

                _t.sleep(0.55)
                try:
                    os.kill(pid, _sig.SIGTERM)
                except OSError:
                    pass
        except Exception:
            pass
        try:
            os.remove(pid_file)
        except OSError:
            pass
    notify_island("Research Wall", "ปิดการ์ดทั้งหมดบนหน้าเดสก์ท็อปเรียบร้อยครับ", icon="✕")
    return True


def _overlaps_any(x: int, y: int, w: int, h: int, placed: List[tuple], pad: int = 18) -> bool:
    for px, py in placed:
        if not (x + w + pad <= px or px + w + pad <= x or y + h + pad <= py or py + h + pad <= y):
            return True
    return False


def compute_desktop_card_positions(
    screen_w: int,
    screen_h: int,
    count: int,
    card_w: int = 310,
    card_h: int = 215,
    margin_x: int = 26,
    top_offset: int = 62,
    gap: int = 16,
    seed: Optional[int] = None,
    avoid_positions: Optional[List[tuple]] = None,
    base_dir: Optional[str] = None,
) -> List[tuple]:
    """
    Scatter floating cards organically across the ENTIRE desktop (ROSE-style)
    with non-overlapping placement and guaranteed variation from the previous launch.
    """
    import random
    import time as _t

    if count <= 0:
        return []

    prev = list(avoid_positions) if avoid_positions is not None else (_load_prev_positions(base_dir) if base_dir else [])
    min_x = margin_x
    max_x = max(min_x, screen_w - card_w - margin_x)
    min_y = top_offset
    max_y = max(min_y, screen_h - card_h - 52)

    # Small upper-center keep-clear zone so we don't cover Dynamic Island pill
    notch_x1 = screen_w // 2 - 210
    notch_x2 = screen_w // 2 + 210
    notch_y2 = top_offset + 52

    best_positions: List[tuple] = []
    best_seed = int(seed if seed is not None else (_t.time_ns() & 0x7FFFFFFF))

    for attempt in range(12):
        cur_seed = best_seed + attempt * 7919
        rng = random.Random(cur_seed)
        placed: List[tuple] = []

        for _i in range(count):
            chosen = None
            # Try strict non-overlapping full-screen random scatter first
            for pad in (gap, 4, -28):
                for _try in range(120):
                    rx = rng.randint(min_x, max_x)
                    ry = rng.randint(min_y, max_y)
                    # Keep the tiny top-center Dynamic Island strip clear
                    if ry < notch_y2 and not (rx + card_w < notch_x1 or rx > notch_x2):
                        continue
                    # Avoid landing on the exact same slot as the previous launch
                    if prev and any(abs(rx - px) < 75 and abs(ry - py) < 60 for px, py in prev):
                        continue
                    if not _overlaps_any(rx, ry, card_w, card_h, placed, pad=pad):
                        chosen = (rx, ry)
                        break
                if chosen is not None:
                    break
            if chosen is None:
                chosen = (rng.randint(min_x, max_x), rng.randint(min_y, max_y))
            placed.append(chosen)

        best_positions = placed
        best_seed = cur_seed
        # Check average distance from previous layout to ensure visibly distinct layout
        if not prev:
            break
        diff_ok = sum(
            1 for p in placed if all(abs(p[0] - q[0]) >= 65 or abs(p[1] - q[1]) >= 55 for q in prev)
        )
        if diff_ok >= max(1, count // 2):
            break

    if base_dir:
        _save_positions(best_positions, best_seed, base_dir=base_dir)
    return best_positions


class DesktopCardScatterManager:
    """Spawns & manages multiple independent floating cards scattered across the desktop."""

    def __init__(self, base_dir: str = ROOT_DIR) -> None:
        self.base_dir = base_dir
        self.windows: List[SingleFloatingCardWindow] = []
        self._close_timer: Optional[QTimer] = None
        self._started_at: float = 0.0

    def _register_close_watcher(self) -> None:
        import time as _t

        self._started_at = _t.time()
        # Write PID file so `--close` CLI can cleanly stop us from anywhere
        try:
            pid_file = _pid_file_path(self.base_dir)
            os.makedirs(os.path.dirname(pid_file), exist_ok=True)
            with open(pid_file, "w", encoding="utf-8") as f:
                f.write(str(os.getpid()))
        except OSError:
            pass
        # Clear stale close signal before starting
        sig = _close_signal_path(self.base_dir)
        if os.path.exists(sig):
            try:
                os.remove(sig)
            except OSError:
                pass

        self._close_timer = QTimer()
        self._close_timer.timeout.connect(self._poll_close_signal)
        self._close_timer.start(350)

    def _poll_close_signal(self) -> None:
        sig = _close_signal_path(self.base_dir)
        if os.path.exists(sig):
            try:
                os.remove(sig)
            except OSError:
                pass
            self.close_all()
            app = QApplication.instance()
            if app is not None:
                app.quit()

    def close_all(self) -> None:
        if self._close_timer is not None:
            self._close_timer.stop()
        for w in list(self.windows):
            w.close()
        self.windows.clear()
        pid_file = _pid_file_path(self.base_dir)
        if os.path.exists(pid_file):
            try:
                os.remove(pid_file)
            except OSError:
                pass

    def show_cards(self, cards: List[Dict[str, Any]], topic: str = "", watch_close: bool = True) -> int:
        """Scatter an arbitrary list of HUD cards (library OR deep product intel) across the desktop."""
        self.close_all()
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen is not None else None
        sw = geo.width() if geo else 1366
        sh = geo.height() if geo else 768
        sx0 = geo.x() if geo else 0
        sy0 = geo.y() if geo else 0

        # Scale card footprint slightly smaller when displaying 8–12 cards together
        if len(cards) >= 8:
            card_w = min(295, max(225, sw // 5))
            card_h = min(240, max(180, (sh - 120) // 3))
        else:
            card_w = min(320, max(245, sw // 4))
            card_h = min(230, max(175, (sh - 130) // 3))

        coords = compute_desktop_card_positions(
            sw, sh, len(cards), card_w=card_w, card_h=card_h, base_dir=self.base_dir
        )

        for card, (px, py) in zip(cards, coords):
            win = SingleFloatingCardWindow(card, on_close_all=self.close_all, card_width=card_w, card_height=card_h)
            win.move(sx0 + px, sy0 + py)
            win.show()
            self.windows.append(win)

        if watch_close:
            self._register_close_watcher()

        notify_island(
            "J.A.R.V.I.S. Intel Wall",
            f"กระจายการ์ด '{topic}' ทั่วหน้าเดสก์ท็อป {len(self.windows)} ใบ (กด Esc หรือสั่ง 'ปิดการ์ด' ได้ครับ)",
            icon="🗂️",
        )
        return len(self.windows)

    def show_topic(self, topic: str, watch_close: bool = True) -> Dict[str, Any]:
        from jarvis_core.research_wall import pull_research_wall

        state = pull_research_wall(topic, self.base_dir)
        self.show_cards(state.get("cards") or [], topic=topic, watch_close=watch_close)
        return state


class LiveVisionOverlayWindow(QWidget):
    """Native PyQt6 Live Webcam Window with glowing tactical object boxes."""

    def __init__(self, camera_index: int = 0) -> None:
        super().__init__()
        self.camera_index = camera_index
        self._cap = None
        self._last_jpeg_b64: Optional[str] = None
        self._current_pixmap: Optional[QPixmap] = None
        self._boxes: List[Dict[str, Any]] = []
        self.setWindowTitle("J.A.R.V.I.S. — Live Vision HUD")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(840, 540)
        self._build_ui()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick_frame)

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        self.setStyleSheet("background: #050912; border: 1px solid #38bdf8; border-radius: 10px;")

        hdr = QHBoxLayout()
        lbl = QLabel("◆ J.A.R.V.I.S. // NATIVE LIVE VISION HUD")
        lbl.setStyleSheet("color: #38bdf8; font-weight: 700; border: none;")
        hdr.addWidget(lbl)
        hdr.addStretch(1)
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(26, 26)
        close_btn.setStyleSheet("background: #ff2e55; color: white; border: none; border-radius: 5px;")
        close_btn.clicked.connect(self.close)
        hdr.addWidget(close_btn)
        layout.addLayout(hdr)

        self.video_lbl = QLabel("กำลังเตรียมกล้อง...")
        self.video_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_lbl.setStyleSheet("background: #02050b; color: #94a3b8; border: 1px solid #1e293b;")
        self.video_lbl.setMinimumSize(640, 380)
        layout.addWidget(self.video_lbl, 1)

        bar = QHBoxLayout()
        self.cmd_input = QLineEdit()
        self.cmd_input.setPlaceholderText("เช่น: วงคีย์บอร์ด | เพิ่มเมาส์ | ล้างทั้งหมดเหลือแค่คีย์บอร์ด")
        self.cmd_input.setStyleSheet("background: #0b1426; color: #e2e8f0; border: 1px solid #38bdf8; padding: 6px; border-radius: 6px;")
        self.cmd_input.returnPressed.connect(self.run_command_from_input)
        bar.addWidget(self.cmd_input, 1)
        go_btn = QPushButton("สั่ง HUD")
        go_btn.setStyleSheet("background: rgba(56,189,248,0.25); color: #e0f2fe; border: 1px solid #38bdf8; padding: 6px 14px; border-radius: 6px;")
        go_btn.clicked.connect(self.run_command_from_input)
        bar.addWidget(go_btn)

        intel_btn = QPushButton("🔍 ค้นลึกหลายเว็บ")
        intel_btn.setStyleSheet("background: rgba(52,211,153,0.22); color: #d1fae5; border: 1px solid #34d399; padding: 6px 12px; border-radius: 6px;")
        intel_btn.clicked.connect(self.run_deep_intel_from_frame)
        bar.addWidget(intel_btn)
        layout.addLayout(bar)

        self.status_lbl = QLabel("พร้อมใช้งานครับเจ้านาย")
        self.status_lbl.setStyleSheet("color: #38bdf8; font-size: 11px; border: none;")
        layout.addWidget(self.status_lbl)

    def start_camera(self) -> bool:
        try:
            import cv2  # lazy import

            self._cap = cv2.VideoCapture(self.camera_index)
            if not self._cap.isOpened():
                self.status_lbl.setText("ไม่สามารถเปิดกล้องได้ครับท่าน")
                return False
            self._timer.start(50)
            self.status_lbl.setText("กล้องทำงานแล้ว — พิมพ์สั่งวงวัตถุได้เลยครับ")
            return True
        except Exception as exc:
            self.status_lbl.setText(f"OpenCV ไม่พร้อมใช้งาน: {exc}")
            return False

    def _tick_frame(self) -> None:
        if self._cap is None:
            return
        import cv2

        ok, frame = self._cap.read()
        if not ok:
            return
        ok_jpg, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
        if ok_jpg:
            self._last_jpeg_b64 = base64.b64encode(buf.tobytes()).decode("ascii")

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        pix = QPixmap.fromImage(qimg).scaled(
            self.video_lbl.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.FastTransformation,
        )
        self._draw_boxes_on_pixmap(pix)
        self.video_lbl.setPixmap(pix)

    def _draw_boxes_on_pixmap(self, pix: QPixmap) -> None:
        if not self._boxes:
            return
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        pw, ph = pix.width(), pix.height()
        for b in self._boxes:
            ymin, xmin, ymax, xmax = b.get("box_norm", [0, 0, 0, 0])
            x, y = (xmin / 1000.0) * pw, (ymin / 1000.0) * ph
            w, h = ((xmax - xmin) / 1000.0) * pw, ((ymax - ymin) / 1000.0) * ph
            col = QColor(b.get("color", "#ff2e55"))
            fill = QColor(col)
            fill.setAlpha(45)
            painter.fillRect(QRectF(x, y, w, h), fill)
            painter.setPen(QPen(col, 2.5))
            painter.drawRect(QRectF(x, y, w, h))
            painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
            painter.setPen(QColor("#ffffff"))
            painter.drawText(int(x + 6), max(16, int(y - 6)), str(b.get("label", "")))
        painter.end()

    def run_command_from_input(self) -> None:
        from jarvis_core.vision_hud import apply_vision_command, parse_vision_command

        raw = self.cmd_input.text().strip()
        if not raw:
            return
        self.cmd_input.clear()
        parsed = parse_vision_command(raw)
        try:
            st = apply_vision_command(
                action=parsed["action"],
                targets=parsed["targets"],
                image_base64=self._last_jpeg_b64,
                raw_command=raw,
            )
            self._boxes = st.get("boxes") or []
            reply = st.get("last_reply") or "อัปเดตกรอบเรียบร้อยครับ"
            self.status_lbl.setText(reply)
            notify_island("Vision HUD", reply, icon="🎯")
        except Exception as exc:
            self.status_lbl.setText(f"ผิดพลาด: {exc}")

    def run_deep_intel_from_frame(self) -> None:
        from jarvis_core.deep_product_intel import gather_deep_product_cards

        if not self._last_jpeg_b64:
            self.status_lbl.setText("ยังไม่มีภาพจากกล้องครับท่าน")
            return
        self.status_lbl.setText("กำลังระบุสินค้าและค้นรีวิวหลายแพลตฟอร์ม...")
        QApplication.processEvents()
        try:
            intel = gather_deep_product_cards(image_base64=self._last_jpeg_b64, base_dir=ROOT_DIR)
            mgr = DesktopCardScatterManager(base_dir=ROOT_DIR)
            mgr.show_cards(intel["cards"], topic=intel["query"])
            self._intel_mgr = mgr  # keep window references alive
            self.status_lbl.setText(f"กางข้อมูล '{intel['query']}' ครบ {intel['count']} การ์ด ({intel['elapsed_sec']}s)")
        except Exception as exc:
            self.status_lbl.setText(f"ค้นลึกไม่สำเร็จ: {exc}")

    def closeEvent(self, event) -> None:
        self._timer.stop()
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        super().closeEvent(event)


def launch_research_wall(topic: str = "JARVIS", mode: str = "desktop") -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    if mode == "panel":
        win = FloatingResearchWallWindow(initial_topic=topic)
        win.show()
        app.exec()
    elif mode == "intel":
        from jarvis_core.deep_product_intel import gather_deep_product_cards

        intel = gather_deep_product_cards(query=topic, base_dir=ROOT_DIR)
        mgr = DesktopCardScatterManager()
        mgr.show_cards(intel["cards"], topic=intel["query"])
        app.exec()
    elif mode == "intel_camera":
        from jarvis_core.deep_product_intel import capture_webcam_frame_base64, gather_deep_product_cards

        frame_b64 = capture_webcam_frame_base64()
        if not frame_b64:
            print("Failed to capture webcam frame.")
            sys.exit(1)
        intel = gather_deep_product_cards(image_base64=frame_b64, base_dir=ROOT_DIR)
        mgr = DesktopCardScatterManager()
        mgr.show_cards(intel["cards"], topic=intel["query"])
        app.exec()
    elif mode == "last_intel":
        from jarvis_core.deep_product_intel import load_last_intel_cache

        cached = load_last_intel_cache()
        if not cached or not cached.get("cards"):
            print("No cached intel cards found.")
            sys.exit(1)
        mgr = DesktopCardScatterManager()
        mgr.show_cards(cached["cards"], topic=cached.get("query", "Product Intel"))
        app.exec()
    else:
        mgr = DesktopCardScatterManager()
        mgr.show_topic(topic)
        app.exec()


if __name__ == "__main__":
    raw_args = sys.argv[1:]
    if any(a in ("--close", "close", "--clear", "clear") for a in raw_args):
        signal_close_desktop_cards(ROOT_DIR)
        print("Closed all floating desktop cards.")
        sys.exit(0)
    chosen_mode = "desktop"
    if "--panel" in raw_args:
        chosen_mode = "panel"
        raw_args = [a for a in raw_args if a != "--panel"]
    elif "--intel-camera" in raw_args:
        chosen_mode = "intel_camera"
        raw_args = [a for a in raw_args if a != "--intel-camera"]
    elif "--show-last-intel" in raw_args:
        chosen_mode = "last_intel"
        raw_args = [a for a in raw_args if a != "--show-last-intel"]
    elif "--intel" in raw_args:
        chosen_mode = "intel"
        raw_args = [a for a in raw_args if a != "--intel"]
    arg_topic = " ".join(raw_args).strip() or "JARVIS"
    launch_research_wall(arg_topic, mode=chosen_mode)
