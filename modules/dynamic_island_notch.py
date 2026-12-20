"""
modules/dynamic_island_notch.py
─────────────────────────────────────────────────────────────────────────────
VoiceOS / macOS-Notch-Style UI Components for J.A.R.V.I.S. Dynamic Island:
- Concave-ear top-attached Notch QPainterPath renderer (matte obsidian aesthetic)
- NotchAnswerCard (query header, scrollable rich answer body, open/copy action pill)
- NotchToggleSwitch (sleek ON/OFF pill switch)
- NotchAppsDrawer (connected apps & J.A.R.V.I.S. subsystem toggles, persisted JSON)
- NotchFooterBar (hotkey hint + Apps drawer toggle + Powered by J.A.R.V.I.S. badge)
"""

from __future__ import annotations

import json
import os
from typing import Callable, Dict, List, Optional, Tuple

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APPS_STATE_PATH = os.path.join(BASE_DIR, "data", "island_apps_state.json")

DEFAULT_CONNECTED_APPS: List[Tuple[str, str, str, bool]] = [
    ("gmail", "Gmail", "อ่าน/ค้นหา/ส่งอีเมล", True),
    ("line", "LINE Bot", "รับคำสั่งและแจ้งเตือนผ่าน LINE", True),
    ("discord", "Discord Bot", "เชื่อมต่อเซิร์ฟเวอร์และห้องเสียง", True),
    ("vision_stream", "Vision Stream", "สังเกตหน้าจอ/วิดีโอแบบ Filmstrip", False),
    ("computer_control", "Computer Control", "คุมเมาส์/คีย์บอร์ด (พร้อม Takeover Guard)", True),
    ("smart_home", "Smart Home (HA)", "ควบคุมอุปกรณ์บ้านผ่าน Home Assistant", False),
]


def load_apps_state() -> Dict[str, bool]:
    defaults = {app_id: enabled for app_id, _, _, enabled in DEFAULT_CONNECTED_APPS}
    try:
        if os.path.exists(APPS_STATE_PATH):
            with open(APPS_STATE_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for k, v in saved.items():
                    defaults[str(k)] = bool(v)
    except Exception:
        pass
    return defaults


def save_apps_state(state: Dict[str, bool]) -> None:
    try:
        os.makedirs(os.path.dirname(APPS_STATE_PATH), exist_ok=True)
        with open(APPS_STATE_PATH, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def build_notch_path(w: float, h: float, ear_r: float = 10.0, bottom_r: float = 20.0) -> QPainterPath:
    """
    Constructs a macOS-notch-style silhouette flush against y=0 with concave
    top outer ears and smooth rounded bottom corners.
    """
    er = max(0.0, min(ear_r, w * 0.12, h * 0.45))
    br = max(0.0, min(bottom_r, (w - 2 * er) * 0.4, h * 0.48))

    path = QPainterPath()
    # Start top-left edge
    path.moveTo(0.0, 0.0)
    # Concave curve inward into the left vertical wall of the notch body
    path.quadTo(er, 0.0, er, er)
    # Left vertical wall down to bottom-left arc
    path.lineTo(er, h - br)
    # Bottom-left rounded corner
    path.quadTo(er, h, er + br, h)
    # Bottom horizontal edge
    path.lineTo(w - er - br, h)
    # Bottom-right rounded corner
    path.quadTo(w - er, h, w - er, h - br)
    # Right vertical wall up to right ear
    path.lineTo(w - er, er)
    # Concave curve outward to top-right edge
    path.quadTo(w - er, 0.0, w, 0.0)
    path.closeSubpath()
    return path


class NotchToggleSwitch(QPushButton):
    """Compact iOS/macOS style pill toggle switch."""

    def __init__(self, checked: bool = False, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(36, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet("background: transparent; border: none;")

    def paintEvent(self, event) -> None:  # type: ignore[override]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track_color = QColor("#22C55E") if self.isChecked() else QColor(255, 255, 255, 42)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(0, 0, self.width(), self.height(), 10, 10)

        knob_d = 14
        knob_x = self.width() - knob_d - 3 if self.isChecked() else 3
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(knob_x, 3, knob_d, knob_d)


class NotchAnswerCard(QWidget):
    """
    Displays the latest J.A.R.V.I.S. question and multi-line answer cleanly
    inside the expanded Notch panel, with copy/open action pill.
    """

    open_requested = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setStyleSheet("background: transparent;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(6)

        self.query_label = QLabel("", self)
        self.query_label.setFont(QFont("Segoe UI", 9))
        self.query_label.setWordWrap(True)
        self.query_label.setStyleSheet(
            """
            QLabel {
                color: #E2E8F0;
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.08);
                border-radius: 10px;
                padding: 6px 10px;
            }
            """
        )
        self.query_label.setVisible(False)
        layout.addWidget(self.query_label)

        self.scroll = QScrollArea(self)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet(
            """
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { width: 4px; background: transparent; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,0.22); border-radius: 2px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            """
        )

        self.answer_label = QLabel("", self.scroll)
        self.answer_label.setFont(QFont("Segoe UI", 9))
        self.answer_label.setWordWrap(True)
        self.answer_label.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.answer_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.answer_label.setStyleSheet(
            "color: #F8FAFC; background: transparent; padding: 2px 4px; line-height: 1.4;"
        )
        self.scroll.setWidget(self.answer_label)
        layout.addWidget(self.scroll, 1)

        actions_row = QHBoxLayout()
        actions_row.setContentsMargins(2, 0, 2, 0)
        actions_row.setSpacing(6)

        self.btn_open = QPushButton("↗ เปิดคำตอบเต็ม", self)
        self.btn_open.setFixedHeight(24)
        self.btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        self.btn_open.setStyleSheet(
            """
            QPushButton {
                color: #E2E8F0;
                background: rgba(255, 255, 255, 0.10);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 8px;
                padding: 0 10px;
            }
            QPushButton:hover {
                background: rgba(0, 229, 255, 0.22);
                border-color: rgba(0, 229, 255, 0.55);
                color: #FFFFFF;
            }
            """
        )
        self.btn_open.clicked.connect(self.open_requested.emit)
        actions_row.addWidget(self.btn_open)
        actions_row.addStretch(1)
        layout.addLayout(actions_row)

    def set_content(self, query: str, answer: str) -> None:
        q = (query or "").strip()
        self.query_label.setText(q)
        self.query_label.setVisible(bool(q))
        self.answer_label.setText((answer or "").strip())
        self.scroll.verticalScrollBar().setValue(0)


class NotchAppsDrawer(QWidget):
    """
    VoiceOS-style Connected Apps & Modules drawer with ON/OFF toggle switches.
    """

    app_toggled = pyqtSignal(str, bool)

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        on_toggle: Optional[Callable[[str, bool], None]] = None,
    ) -> None:
        super().__init__(parent)
        self._state = load_apps_state()
        self._on_toggle = on_toggle
        self.setStyleSheet("background: transparent;")

        root = QVBoxLayout(self)
        root.setContentsMargins(8, 4, 8, 4)
        root.setSpacing(6)

        header = QLabel("แอปและโมดูลที่เชื่อมต่อกับ J.A.R.V.I.S.", self)
        header.setFont(QFont("Segoe UI", 8, QFont.Weight.DemiBold))
        header.setStyleSheet("color: #94A3B8; background: transparent; padding-left: 2px;")
        root.addWidget(header)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet(
            """
            QScrollArea { background: transparent; border: none; }
            QScrollBar:vertical { width: 4px; background: transparent; }
            QScrollBar::handle:vertical { background: rgba(255,255,255,0.22); border-radius: 2px; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0px; }
            """
        )

        container = QWidget()
        container.setStyleSheet("background: transparent;")
        list_layout = QVBoxLayout(container)
        list_layout.setContentsMargins(0, 0, 2, 0)
        list_layout.setSpacing(4)

        self.switches: Dict[str, NotchToggleSwitch] = {}
        for app_id, name, desc, default_enabled in DEFAULT_CONNECTED_APPS:
            row = QWidget(container)
            row.setStyleSheet(
                """
                QWidget {
                    background: rgba(255, 255, 255, 0.04);
                    border-radius: 9px;
                }
                """
            )
            rl = QHBoxLayout(row)
            rl.setContentsMargins(10, 5, 10, 5)
            rl.setSpacing(8)

            text_col = QVBoxLayout()
            text_col.setContentsMargins(0, 0, 0, 0)
            text_col.setSpacing(0)

            lbl_name = QLabel(name, row)
            lbl_name.setFont(QFont("Segoe UI", 9, QFont.Weight.DemiBold))
            lbl_name.setStyleSheet("color: #F1F5F9; background: transparent;")
            text_col.addWidget(lbl_name)

            lbl_desc = QLabel(desc, row)
            lbl_desc.setFont(QFont("Segoe UI", 7))
            lbl_desc.setStyleSheet("color: #94A3B8; background: transparent;")
            text_col.addWidget(lbl_desc)

            rl.addLayout(text_col, 1)

            sw = NotchToggleSwitch(checked=self._state.get(app_id, default_enabled), parent=row)
            sw.toggled.connect(lambda checked, aid=app_id: self._handle_toggle(aid, checked))
            self.switches[app_id] = sw
            rl.addWidget(sw)

            list_layout.addWidget(row)

        list_layout.addStretch(1)
        scroll.setWidget(container)
        root.addWidget(scroll, 1)

    def _handle_toggle(self, app_id: str, enabled: bool) -> None:
        self._state[app_id] = bool(enabled)
        save_apps_state(self._state)
        self.app_toggled.emit(app_id, bool(enabled))
        if self._on_toggle is not None:
            self._on_toggle(app_id, bool(enabled))


class NotchFooterBar(QWidget):
    """Subtle bottom bar with hotkey hint, Apps toggle button, and branding badge."""

    apps_clicked = pyqtSignal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(26)
        self.setStyleSheet("background: transparent;")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 2)
        layout.setSpacing(6)

        self.hint_label = QLabel("พิมพ์หรือกด Alt + Space เพื่อพูด", self)
        self.hint_label.setFont(QFont("Segoe UI", 7))
        self.hint_label.setStyleSheet("color: #64748B; background: transparent;")
        layout.addWidget(self.hint_label, 1)

        self.btn_apps = QPushButton("Apps", self)
        self.btn_apps.setFixedHeight(19)
        self.btn_apps.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_apps.setFont(QFont("Segoe UI", 7, QFont.Weight.Bold))
        self.btn_apps.setStyleSheet(
            """
            QPushButton {
                color: #CBD5E1;
                background: rgba(255, 255, 255, 0.08);
                border: 1px solid rgba(255, 255, 255, 0.12);
                border-radius: 6px;
                padding: 0 8px;
            }
            QPushButton:hover {
                background: rgba(255, 255, 255, 0.18);
                color: #FFFFFF;
            }
            """
        )
        self.btn_apps.clicked.connect(self.apps_clicked.emit)
        layout.addWidget(self.btn_apps)

        badge = QLabel("J.A.R.V.I.S.", self)
        badge.setFont(QFont("Segoe UI", 7, QFont.Weight.DemiBold))
        badge.setStyleSheet(
            """
            color: #94A3B8;
            background: rgba(255, 255, 255, 0.05);
            border-radius: 6px;
            padding: 1px 6px;
            """
        )
        layout.addWidget(badge)
