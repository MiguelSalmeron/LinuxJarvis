from __future__ import annotations

import json
import math
import os
import platform
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil

from PyQt6.QtCore import (
    QEasingCurve, QMimeData, QObject, QPointF, QRectF, QSize, Qt,
    QTimer, QUrl, pyqtSignal, QPropertyAnimation,
)
from PyQt6.QtGui import (
    QBrush, QColor, QDragEnterEvent, QDropEvent, QFont, QFontDatabase,
    QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
    QRadialGradient, QShortcut,
)
from PyQt6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QPushButton, QScrollArea, QSizePolicy, QTextEdit,
    QVBoxLayout, QWidget, QProgressBar, QStackedWidget, QGraphicsOpacityEffect,
    QMenu,
)

def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent

BASE_DIR   = _base_dir()
CONFIG_DIR = BASE_DIR / "config"
API_FILE   = CONFIG_DIR / "api_keys.json"

_DEFAULT_W, _DEFAULT_H = 920, 680
_MIN_W,     _MIN_H     = 820, 580
_LEFT_W  = 130
_RIGHT_W = 300

_OS = platform.system()  # "Windows" | "Darwin" | "Linux"
_UI_FONT = "Segoe UI" if _OS == "Windows" else "Cantarell" if _OS == "Linux" else "Helvetica Neue"


class C:
    BG        = "#00060a"
    PANEL     = "#010d14"
    PANEL2    = "#010f18"
    BORDER    = "#0d3347"
    BORDER_B  = "#1a5c7a"
    BORDER_A  = "#0f4060"
    PRI       = "#00d4ff"
    PRI_DIM   = "#007a99"
    PRI_GHO   = "#001f2e"
    ACC       = "#ff6b00"
    ACC2      = "#ffcc00"
    GREEN     = "#00ff88"
    GREEN_D   = "#00aa55"
    RED       = "#ff3355"
    MUTED_C   = "#ff3366"
    TEXT      = "#8ffcff"
    TEXT_DIM  = "#3a8a9a"
    TEXT_MED  = "#5ab8cc"
    WHITE     = "#d8f8ff"
    DARK      = "#000d14"
    BAR_BG    = "#011520"
    WARN      = "#ff8844"
    ERROR     = "#ff3355"


def qcol(h: str, a: int = 255) -> QColor:
    c = QColor(h); c.setAlpha(a); return c


def _font_mono(size: int, bold: bool = False) -> QFont:
    f = QFont("Courier New", size)
    if bold:
        f.setWeight(QFont.Weight.Bold)
    return f


def _font_ui(size: int, bold: bool = False) -> QFont:
    f = QFont(_UI_FONT, size)
    if bold:
        f.setWeight(QFont.Weight.Bold)
    return f


def _ss_input() -> str:
    return f"""
        QLineEdit {{
            background: {C.DARK}; color: {C.WHITE};
            border: 1px solid {C.BORDER}; border-radius: 4px; padding: 4px 10px;
            font-family: '{_UI_FONT}'; font-size: 10pt;
        }}
        QLineEdit:focus {{ border: 1px solid {C.PRI}; }}
    """


def _ss_btn_primary(size: int = 36) -> str:
    return f"""
        QPushButton {{
            background: {C.PANEL}; color: {C.PRI};
            border: 1px solid {C.PRI_DIM}; border-radius: 4px;
            font-family: '{_UI_FONT}'; font-size: 11pt; font-weight: bold;
            min-width: {size}px; max-width: {size}px;
            min-height: {size}px; max-height: {size}px;
        }}
        QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
    """


def _ss_btn_ghost() -> str:
    return f"""
        QPushButton {{
            background: {C.PANEL}; color: {C.TEXT_MED};
            border: 1px solid {C.BORDER}; border-radius: 3px;
            font-family: '{_UI_FONT}';
        }}
        QPushButton:hover {{
            color: {C.PRI}; border: 1px solid {C.PRI}; background: {C.PRI_GHO};
        }}
    """


def _ss_panel() -> str:
    return f"""
        background: {C.PANEL};
        border: 1px solid {C.BORDER};
        border-radius: 4px;
    """


def _ss_scrollbar(width: int = 6) -> str:
    return f"""
        QScrollBar:vertical {{
            background: {C.BG}; width: {width}px; border: none;
        }}
        QScrollBar::handle:vertical {{
            background: {C.BORDER_B}; border-radius: 3px; min-height: 20px;
        }}
    """


def _ss_mic_active() -> str:
    return f"""
        QPushButton {{
            background: #00140a; color: {C.GREEN};
            border: 1px solid {C.GREEN}; border-radius: 4px;
            font-family: '{_UI_FONT}'; font-size: 8pt; font-weight: bold;
        }}
        QPushButton:hover {{ background: #001f10; }}
    """


def _ss_mic_muted() -> str:
    return f"""
        QPushButton {{
            background: #140006; color: {C.MUTED_C};
            border: 1px solid {C.MUTED_C}; border-radius: 4px;
            font-family: '{_UI_FONT}'; font-size: 8pt; font-weight: bold;
        }}
    """

class _SysMetrics:
    def __init__(self):
        self.cpu  = 0.0
        self.mem  = 0.0
        self.net  = 0.0   
        self.gpu  = -1.0  
        self.tmp  = -1.0  
        self._lock = threading.Lock()
        self._last_net = psutil.net_io_counters()
        self._last_net_t = time.time()
        self._running = True
        t = threading.Thread(target=self._loop, daemon=True)
        t.start()

    def _loop(self):
        while self._running:
            try:
                self._update()
            except Exception:
                pass
            time.sleep(1.5)

    def _update(self):
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory().percent

        nc  = psutil.net_io_counters()
        now = time.time()
        dt  = now - self._last_net_t
        if dt > 0:
            sent = (nc.bytes_sent - self._last_net.bytes_sent) / dt
            recv = (nc.bytes_recv - self._last_net.bytes_recv) / dt
            net  = (sent + recv) / (1024 * 1024)
        else:
            net = 0.0
        self._last_net   = nc
        self._last_net_t = now

        gpu = self._get_gpu()

        tmp = self._get_temp()

        with self._lock:
            self.cpu = cpu
            self.mem = mem
            self.net = net
            self.gpu = gpu
            self.tmp = tmp

    def _get_gpu(self) -> float:
        # NVIDIA
        try:
            r = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu",
                 "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=2
            )
            if r.returncode == 0:
                vals = [float(v.strip()) for v in r.stdout.strip().split("\n") if v.strip()]
                if vals:
                    return sum(vals) / len(vals)
        except Exception:
            pass

        # AMD (Linux)
        if _OS == "Linux":
            try:
                r = subprocess.run(
                    ["rocm-smi", "--showuse", "--csv"],
                    capture_output=True, text=True, timeout=2
                )
                if r.returncode == 0:
                    for line in r.stdout.strip().split("\n"):
                        parts = line.split(",")
                        if len(parts) >= 2:
                            try:
                                return float(parts[1].strip().replace("%", ""))
                            except ValueError:
                                pass
            except Exception:
                pass

            # Intel GPU (Linux)
            try:
                r = subprocess.run(
                    ["intel_gpu_top", "-J", "-s", "500"],
                    capture_output=True, text=True, timeout=1
                )
                if r.returncode == 0 and "Render/3D" in r.stdout:
                    import re
                    m = re.search(r'"busy":\s*([\d.]+)', r.stdout)
                    if m:
                        return float(m.group(1))
            except Exception:
                pass

        # macOS — powermetrics (GPU Engine)
        if _OS == "Darwin":
            try:
                r = subprocess.run(
                    ["sudo", "-n", "powermetrics", "-n", "1", "-i", "500",
                     "--samplers", "gpu_power"],
                    capture_output=True, text=True, timeout=2
                )
                if r.returncode == 0 and "GPU" in r.stdout:
                    import re
                    m = re.search(r'GPU\s+Active:\s+([\d.]+)%', r.stdout)
                    if m:
                        return float(m.group(1))
            except Exception:
                pass

        return -1.0

    def _get_temp(self) -> float:
        try:
            temps = psutil.sensors_temperatures()
            candidates = ["coretemp", "k10temp", "cpu_thermal", "acpitz",
                          "cpu-thermal", "zenpower", "it8688"]
            for name in candidates:
                if name in temps:
                    entries = temps[name]
                    if entries:
                        return entries[0].current
            for entries in temps.values():
                if entries:
                    return entries[0].current
        except Exception:
            pass
        if _OS == "Darwin":
            try:
                r = subprocess.run(
                    ["osx-cpu-temp"], capture_output=True, text=True, timeout=2
                )
                if r.returncode == 0:
                    import re
                    m = re.search(r"([\d.]+)", r.stdout)
                    if m:
                        return float(m.group(1))
            except Exception:
                pass

        if _OS == "Windows":
            try:
                r = subprocess.run(
                    ["powershell", "-Command",
                     "(Get-WmiObject MSAcpi_ThermalZoneTemperature -Namespace root/wmi).CurrentTemperature"],
                    capture_output=True, text=True, timeout=3
                )
                if r.returncode == 0 and r.stdout.strip():
                    raw = float(r.stdout.strip().split("\n")[0])
                    return (raw / 10.0) - 273.15
            except Exception:
                pass

        return -1.0

    def snapshot(self) -> dict:
        with self._lock:
            return {
                "cpu": self.cpu,
                "mem": self.mem,
                "net": self.net,
                "gpu": self.gpu,
                "tmp": self.tmp,
            }


_metrics = _SysMetrics()

class HudCanvas(QWidget):
    _ANIM_STATES = frozenset({"LISTENING", "SPEAKING", "THINKING", "PROCESSING"})

    def __init__(self, face_path: str, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)
        self.setMinimumSize(300, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.muted    = False
        self.speaking = False
        self.state    = "INITIALISING"

        self._tick       = 0
        self._scale      = 1.0
        self._tgt_scale  = 1.0
        self._halo       = 55.0
        self._tgt_halo   = 55.0
        self._last_t     = time.time()
        self._ring_angle = 0.0
        self._pulses: list[float] = []
        self._blink      = True
        self._blink_tick = 0
        self._face_px: QPixmap | None = None
        self._load_face(face_path)

        self._tmr = QTimer(self)
        self._tmr.timeout.connect(self._step)
        self._tmr.start(33)

    def _load_face(self, path: str):
        try:
            from PIL import Image, ImageDraw
            import io
            img = Image.open(path).convert("RGBA")
            sz  = min(img.size)
            img = img.resize((sz, sz), Image.LANCZOS)
            mk  = Image.new("L", (sz, sz), 0)
            ImageDraw.Draw(mk).ellipse((2, 2, sz - 2, sz - 2), fill=255)
            img.putalpha(mk)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            px = QPixmap(); px.loadFromData(buf.getvalue())
            self._face_px = px
        except Exception:
            self._face_px = None

    def _needs_animation(self) -> bool:
        if self.muted:
            return False
        if self.speaking:
            return True
        return self.state in self._ANIM_STATES

    def _step(self):
        if not self._needs_animation():
            return

        self._tick += 1
        now = time.time()
        if now - self._last_t > (0.12 if self.speaking else 0.5):
            if self.speaking:
                self._tgt_scale = random.uniform(1.04, 1.10)
                self._tgt_halo  = random.uniform(120, 160)
            elif self.muted:
                self._tgt_scale = 1.0
                self._tgt_halo  = 20.0
            elif self.state == "THINKING":
                self._tgt_scale = random.uniform(1.002, 1.012)
                self._tgt_halo  = random.uniform(70, 95)
            elif self.state == "LISTENING":
                self._tgt_scale = random.uniform(1.002, 1.008)
                self._tgt_halo  = random.uniform(55, 75)
            else:
                self._tgt_scale = random.uniform(1.001, 1.005)
                self._tgt_halo  = random.uniform(40, 55)
            self._last_t = now

        sp = 0.38 if self.speaking else 0.15
        self._scale += (self._tgt_scale - self._scale) * sp
        self._halo  += (self._tgt_halo  - self._halo)  * sp

        ring_spd = 1.8 if self.speaking else 0.6 if self.state == "LISTENING" else 0.3
        self._ring_angle = (self._ring_angle + ring_spd) % 360

        fw  = min(self.width(), self.height())
        lim = fw * 0.74
        if self.speaking:
            self._pulses = [r + 3.5 for r in self._pulses if r + 3.5 < lim]
            if len(self._pulses) < 1 and random.random() < 0.06:
                self._pulses.append(0.0)
        else:
            self._pulses.clear()

        self._blink_tick += 1
        if self._blink_tick >= 38:
            self._blink = not self._blink
            self._blink_tick = 0
        self.update()

    def _state_color(self) -> QColor:
        if self.muted:
            return qcol(C.MUTED_C)
        if self.speaking:
            return qcol(C.PRI)
        if self.state == "LISTENING":
            return qcol(C.GREEN)
        if self.state in ("THINKING", "PROCESSING"):
            return qcol(C.ACC2)
        return qcol(C.PRI)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), qcol(C.BG))

        W, H = self.width(), self.height()
        cx, cy = W / 2, H / 2
        fw = min(W, H)
        r_face = fw * 0.31
        accent = self._state_color()

        # halo glow (4 layers)
        for i in range(4):
            r   = r_face * (1.55 - i * 0.12)
            frc = 1.0 - i / 4
            a   = max(0, min(255, int(self._halo * 0.12 * frc)))
            p.setPen(QPen(qcol(accent.name(), a), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))

        # pulse ring when speaking
        for pr in self._pulses:
            a = max(0, int(180 * (1.0 - pr / (fw * 0.74))))
            p.setPen(QPen(qcol(C.PRI, a), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(cx - pr, cy - pr, pr * 2, pr * 2))

        # single rotating arc ring (listening / speaking)
        if self._needs_animation() and not self.muted:
            ring_r = fw * 0.44
            a_val  = max(0, min(255, int(self._halo * 0.9)))
            p.setPen(QPen(qcol(accent.name(), a_val), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            rect = QRectF(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
            arc_len = 90 if self.speaking else 60
            p.drawArc(rect, int(self._ring_angle * 16), int(arc_len * 16))

        # face
        if self._face_px:
            fsz    = int(fw * 0.62 * self._scale)
            scaled = self._face_px.scaled(
                fsz, fsz,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            p.drawPixmap(int(cx - fsz / 2), int(cy - fsz / 2), scaled)
        else:
            orb_r = int(fw * 0.27 * self._scale)
            oc    = (200, 0, 50) if self.muted else (0, 60, 110)
            for i in range(4, 0, -1):
                r2  = int(orb_r * i / 4)
                frc = i / 4
                a   = max(0, min(255, int(self._halo * 0.8 * frc)))
                p.setBrush(QBrush(QColor(int(oc[0]*frc), int(oc[1]*frc), int(oc[2]*frc), a)))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawEllipse(QRectF(cx - r2, cy - r2, r2 * 2, r2 * 2))
            p.setPen(QPen(qcol(C.PRI, min(255, int(self._halo * 2))), 1))
            p.setFont(_font_mono(13, bold=True))
            p.drawText(QRectF(cx - 80, cy - 14, 160, 28),
                       Qt.AlignmentFlag.AlignCenter, "J.A.R.V.I.S")

        # status text
        sy = cy + fw * 0.40
        if self.muted:
            txt, col = "MUTED", qcol(C.MUTED_C)
        elif self.speaking:
            txt, col = "SPEAKING", qcol(C.PRI)
        elif self.state == "THINKING":
            sym = "◈" if self._blink else "◇"
            txt, col = f"{sym} THINKING", qcol(C.ACC2)
        elif self.state == "PROCESSING":
            sym = "▷" if self._blink else "▶"
            txt, col = f"{sym} PROCESSING", qcol(C.ACC2)
        elif self.state == "LISTENING":
            sym = "●" if self._blink else "○"
            txt, col = f"{sym} LISTENING", qcol(C.GREEN)
        else:
            txt, col = self.state, qcol(C.PRI_DIM)

        p.setPen(QPen(col, 1))
        p.setFont(_font_mono(10, bold=True))
        p.drawText(QRectF(0, sy, W, 24), Qt.AlignmentFlag.AlignCenter, txt)

class MetricBar(QWidget):

    def __init__(self, label: str, color: str = C.PRI, parent=None):
        super().__init__(parent)
        self._label = label
        self._color = color
        self._value = 0.0       # 0–100
        self._text  = "--"
        self.setFixedHeight(32)
        self.setMinimumWidth(80)

    def set_value(self, pct: float, text: str):
        self._value = max(0.0, min(100.0, pct))
        self._text  = text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        W, H = self.width(), self.height()

        p.setBrush(QBrush(qcol(C.PANEL2)))
        p.setPen(QPen(qcol(C.BORDER_A), 1))
        p.drawRoundedRect(QRectF(1, 1, W - 2, H - 2), 4, 4)

        bar_h   = 3
        bar_y   = H - bar_h - 4
        bar_w   = W - 12
        bar_x   = 6
        fill_w  = int(bar_w * self._value / 100)

        p.setBrush(QBrush(qcol(C.BAR_BG)))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), 2, 2)

        if self._value > 85:
            bar_col = qcol(C.ERROR)
        elif self._value > 65:
            bar_col = qcol(C.WARN)
        else:
            bar_col = qcol(C.PRI)

        if fill_w > 0:
            p.setBrush(QBrush(bar_col))
            p.drawRoundedRect(QRectF(bar_x, bar_y, fill_w, bar_h), 2, 2)

        p.setFont(_font_ui(7, bold=True))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(8, 4, 50, 12), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._label)

        p.setFont(_font_ui(8, bold=True))
        p.setPen(QPen(bar_col if self._text != "--" else qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(0, 3, W - 6, 14), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._text)

class LogWidget(QTextEdit):
    _sig = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setReadOnly(True)
        self.setFont(_font_ui(9))
        self.setStyleSheet(f"""
            QTextEdit {{
                {_ss_panel()}
                color: {C.TEXT};
                padding: 6px;
                selection-background-color: {C.PRI_GHO};
                font-family: '{_UI_FONT}';
            }}
            {_ss_scrollbar(6)}
        """)
        self._sig.connect(self._append_instant)

    def append_log(self, text: str):
        self._sig.emit(text)

    def _tag_for(self, text: str) -> str:
        tl = text.lower()
        if tl.startswith("you:"):
            return "you"
        if tl.startswith("jarvis:"):
            return "ai"
        if tl.startswith("file:"):
            return "file"
        if "err" in tl or "fail" in tl:
            return "err"
        return "sys"

    def _append_instant(self, text: str):
        tag = self._tag_for(text)
        col = {
            "you":  qcol(C.WHITE),
            "ai":   qcol(C.PRI),
            "err":  qcol(C.ERROR),
            "file": qcol(C.GREEN),
            "sys":  qcol(C.ACC2),
        }.get(tag, qcol(C.TEXT))
        cur = self.textCursor()
        fmt = cur.charFormat()
        fmt.setForeground(QBrush(col))
        cur.movePosition(cur.MoveOperation.End)
        cur.insertText(text + "\n", fmt)
        self.setTextCursor(cur)
        self.ensureCursorVisible()

_FILE_ICONS = {
    "image":   ("🖼", "#00d4ff"), "video":   ("🎬", "#ff6b00"),
    "audio":   ("🎵", "#cc44ff"), "pdf":     ("📄", "#ff4444"),
    "word":    ("📝", "#4488ff"), "excel":   ("📊", "#44bb44"),
    "code":    ("💻", "#ffcc00"), "archive": ("📦", "#ff8844"),
    "pptx":    ("📊", "#ff6622"), "text":    ("📃", "#aaaaaa"),
    "data":    ("🔧", "#88ddff"), "unknown": ("📎", "#888888"),
}
_EXT_TO_CAT = {
    **dict.fromkeys(["jpg","jpeg","png","gif","webp","bmp","tiff","svg","ico"], "image"),
    **dict.fromkeys(["mp4","avi","mov","mkv","wmv","flv","webm","m4v"],         "video"),
    **dict.fromkeys(["mp3","wav","ogg","m4a","aac","flac","wma","opus"],        "audio"),
    **dict.fromkeys(["pdf"],                                                     "pdf"),
    **dict.fromkeys(["doc","docx"],                                              "word"),
    **dict.fromkeys(["xls","xlsx","ods"],                                        "excel"),
    **dict.fromkeys(["ppt","pptx"],                                              "pptx"),
    **dict.fromkeys(["py","js","ts","jsx","tsx","html","css","java","c","cpp",
                     "cs","go","rs","rb","php","swift","kt","sh","sql","lua"],   "code"),
    **dict.fromkeys(["zip","rar","tar","gz","7z","bz2","xz"],                   "archive"),
    **dict.fromkeys(["txt","md","rst","log"],                                    "text"),
    **dict.fromkeys(["csv","tsv","json","xml"],                                  "data"),
}

def _file_category(path: Path) -> str:
    return _EXT_TO_CAT.get(path.suffix.lower().lstrip("."), "unknown")

def _fmt_size(size: int) -> str:
    if   size < 1024:    return f"{size} B"
    elif size < 1024**2: return f"{size/1024:.1f} KB"
    elif size < 1024**3: return f"{size/1024**2:.1f} MB"
    else:                return f"{size/1024**3:.1f} GB"


class FileDropZone(QWidget):
    file_selected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(100)
        self._current_file: str | None = None
        self._hovering  = False
        self._drag_over = False
        self._dash_offset = 0.0
        self._anim_tmr = QTimer(self)
        self._anim_tmr.timeout.connect(self._animate)
        self._anim_tmr.start(40)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self._canvas = _DropCanvas(self)
        layout.addWidget(self._canvas)

    def _animate(self):
        self._dash_offset = (self._dash_offset + 0.8) % 20
        self._canvas.update()

    def dragEnterEvent(self, e: QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._drag_over = True; self._canvas.update()

    def dragLeaveEvent(self, e):
        self._drag_over = False; self._canvas.update()

    def dropEvent(self, e: QDropEvent):
        self._drag_over = False
        urls = e.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            if Path(path).is_file():
                self._set_file(path)
        self._canvas.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._browse()

    def enterEvent(self, e):
        self._hovering = True; self._canvas.update()

    def leaveEvent(self, e):
        self._hovering = False; self._canvas.update()

    def current_file(self) -> str | None:
        return self._current_file

    def clear_file(self):
        self._current_file = None; self._canvas.update()

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select a file for JARVIS", str(Path.home()),
            "All Files (*.*);;"
            "Images (*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg);;"
            "Documents (*.pdf *.docx *.txt *.md *.pptx);;"
            "Data (*.csv *.xlsx *.json *.xml);;"
            "Code (*.py *.js *.ts *.html *.css *.java *.cpp *.go);;"
            "Audio (*.mp3 *.wav *.ogg *.m4a *.aac *.flac);;"
            "Video (*.mp4 *.avi *.mov *.mkv *.wmv *.webm);;"
            "Archives (*.zip *.rar *.tar *.gz *.7z)",
        )
        if path:
            self._set_file(path)

    def _set_file(self, path: str):
        self._current_file = path
        self._canvas.update()
        self.file_selected.emit(path)


class _DropCanvas(QWidget):
    def __init__(self, zone: FileDropZone):
        super().__init__(zone)
        self._z = zone

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        z    = self._z
        W, H = self.width(), self.height()
        pad  = 6
        rect = QRectF(pad, pad, W - pad * 2, H - pad * 2)

        bg_col = qcol("#001a24" if z._drag_over else ("#001218" if z._hovering else C.PANEL))
        p.setBrush(QBrush(bg_col)); p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(rect, 6, 6)

        if z._current_file:   border_col = qcol(C.GREEN, 200)
        elif z._drag_over:    border_col = qcol(C.PRI, 230)
        elif z._hovering:     border_col = qcol(C.BORDER_B, 200)
        else:                 border_col = qcol(C.BORDER, 160)

        pen = QPen(border_col, 1.5, Qt.PenStyle.DashLine)
        pen.setDashOffset(z._dash_offset)
        p.setPen(pen); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect, 6, 6)

        if z._current_file:   self._paint_file(p, W, H)
        elif z._drag_over:    self._paint_drag_over(p, W, H)
        else:                 self._paint_idle(p, W, H, z._hovering)

    def _paint_idle(self, p, W, H, hover):
        cx, cy = W / 2, H / 2
        col = qcol(C.PRI_DIM if not hover else C.PRI)
        p.setPen(QPen(col, 2)); p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(QPointF(cx, cy - 14), QPointF(cx, cy + 4))
        p.drawLine(QPointF(cx - 8, cy - 6), QPointF(cx, cy - 14))
        p.drawLine(QPointF(cx + 8, cy - 6), QPointF(cx, cy - 14))
        p.drawLine(QPointF(cx - 14, cy + 4), QPointF(cx + 14, cy + 4))
        p.setFont(_font_ui(8))
        p.setPen(QPen(qcol(C.PRI_DIM if not hover else C.TEXT), 1))
        p.drawText(QRectF(0, cy + 8, W, 16), Qt.AlignmentFlag.AlignCenter,
                   "Drop file here  or  Click to Browse")
        p.setFont(_font_ui(7))
        p.setPen(QPen(qcol("#1a4a5a"), 1))
        p.drawText(QRectF(0, cy + 24, W, 14), Qt.AlignmentFlag.AlignCenter,
                   "Images · Video · Audio · PDF · Docs · Code · Data")

    def _paint_drag_over(self, p, W, H):
        cx, cy = W / 2, H / 2
        p.setFont(QFont("Courier New", 20))
        p.setPen(QPen(qcol(C.PRI), 1))
        p.drawText(QRectF(0, cy - 24, W, 32), Qt.AlignmentFlag.AlignCenter, "⬇")
        p.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.PRI), 1))
        p.drawText(QRectF(0, cy + 12, W, 16), Qt.AlignmentFlag.AlignCenter, "Release to load")

    def _paint_file(self, p, W, H):
        path = Path(self._z._current_file)
        cat  = _file_category(path)
        icon, icon_col = _FILE_ICONS.get(cat, _FILE_ICONS["unknown"])
        size_str = _fmt_size(path.stat().st_size)
        ext_str  = path.suffix.upper().lstrip(".") or "FILE"

        block_x, block_w = 10, 60
        p.setFont(QFont("Segoe UI Emoji", 22) if _OS == "Windows" else QFont("Arial", 22))
        p.setPen(QPen(qcol(icon_col), 1))
        p.drawText(QRectF(block_x, 0, block_w, H), Qt.AlignmentFlag.AlignCenter, icon)

        tx = block_x + block_w + 6
        tw = W - tx - 38

        p.setFont(QFont("Courier New", 8, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.WHITE), 1))
        name = path.name if len(path.name) <= 34 else path.name[:31] + "..."
        p.drawText(QRectF(tx, H * 0.18, tw, 16),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)

        p.setFont(QFont("Courier New", 7))
        p.setPen(QPen(qcol(C.TEXT_DIM), 1))
        p.drawText(QRectF(tx, H * 0.18 + 18, tw, 14),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                   f"{ext_str}  ·  {size_str}")

        p.setFont(QFont("Courier New", 6))
        p.setPen(QPen(qcol("#1e5c6a"), 1))
        par = str(path.parent)
        if len(par) > 42: par = "…" + par[-41:]
        p.drawText(QRectF(tx, H * 0.18 + 34, tw, 12),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, par)

        p.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        p.setPen(QPen(qcol(C.RED, 180), 1))
        p.drawText(QRectF(W - 34, 0, 28, H), Qt.AlignmentFlag.AlignCenter, "✕")

    def mousePressEvent(self, e):
        z = self._z
        if z._current_file and e.pos().x() > self.width() - 34:
            z.clear_file()
        else:
            z.mousePressEvent(e)


class SetupOverlay(QWidget):
    done = pyqtSignal(str, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"""
            SetupOverlay {{
                background: rgba(0, 6, 10, 245);
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)

        detected = {"darwin": "mac", "windows": "windows"}.get(
            _OS.lower(), "linux"
        )
        self._sel_os = detected

        layout = QVBoxLayout(self)
        layout.setContentsMargins(30, 22, 30, 22)
        layout.setSpacing(8)

        def _lbl(txt, font_size=9, bold=False, color=C.PRI,
                 align=Qt.AlignmentFlag.AlignCenter):
            w = QLabel(txt)
            w.setAlignment(align)
            w.setFont(_font_ui(font_size, bold))
            w.setStyleSheet(f"color: {color}; background: transparent;")
            return w

        title_lbl = QLabel("INITIALISATION REQUIRED")
        title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title_lbl.setFont(_font_mono(12, bold=True))
        title_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        layout.addWidget(title_lbl)
        layout.addWidget(_lbl("Configure J.A.R.V.I.S. before first boot.", 9, color=C.PRI_DIM))
        layout.addSpacing(6)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER};"); layout.addWidget(sep)
        layout.addSpacing(4)

        layout.addWidget(_lbl("GEMINI API KEY", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        self._key_input = QLineEdit()
        self._key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_input.setPlaceholderText("AIza…")
        self._key_input.setFont(_font_ui(10))
        self._key_input.setFixedHeight(32)
        self._key_input.setStyleSheet(_ss_input())
        layout.addWidget(self._key_input)
        layout.addSpacing(12)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER};"); layout.addWidget(sep2)
        layout.addSpacing(4)

        layout.addWidget(_lbl("OPERATING SYSTEM", 8, color=C.TEXT_DIM,
                               align=Qt.AlignmentFlag.AlignLeft))
        det_name = {"windows": "Windows", "mac": "macOS", "linux": "Linux"}[detected]
        layout.addWidget(_lbl(f"Auto-detected: {det_name}", 8, color=C.TEXT_MED,
                               align=Qt.AlignmentFlag.AlignLeft))

        os_row = QHBoxLayout(); os_row.setSpacing(6)
        self._os_btns: dict[str, QPushButton] = {}
        for key, label in [("windows", "Windows"), ("mac", "macOS"), ("linux", "Linux")]:
            btn = QPushButton(label)
            btn.setFont(_font_ui(9, bold=True))
            btn.setFixedHeight(32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _, k=key: self._sel(k))
            os_row.addWidget(btn)
            self._os_btns[key] = btn
        layout.addLayout(os_row)
        self._sel(detected)
        layout.addSpacing(12)

        init_btn = QPushButton("INITIALISE")
        init_btn.setFont(_font_ui(10, bold=True))
        init_btn.setFixedHeight(36)
        init_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        init_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 4px;
            }}
            QPushButton:hover {{
                background: {C.PRI_GHO}; border: 1px solid {C.PRI};
            }}
        """)
        init_btn.clicked.connect(self._submit)
        layout.addWidget(init_btn)

    def _sel(self, key: str):
        self._sel_os = key
        for k, btn in self._os_btns.items():
            if k == key:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {C.PRI_GHO}; color: {C.PRI};
                        border: 1px solid {C.PRI}; border-radius: 4px; font-weight: bold;
                    }}
                """)
            else:
                btn.setStyleSheet(f"""
                    QPushButton {{
                        background: {C.DARK}; color: {C.TEXT_DIM};
                        border: 1px solid {C.BORDER}; border-radius: 4px;
                    }}
                    QPushButton:hover {{ color: {C.TEXT}; border: 1px solid {C.BORDER_B}; }}
                """)

    def _submit(self):
        key = self._key_input.text().strip()
        if not key:
            self._key_input.setStyleSheet(
                self._key_input.styleSheet() +
                f" QLineEdit {{ border: 1px solid {C.RED}; }}"
            )
            return
        self.done.emit(key, self._sel_os)


class ChatBubble(QWidget):
    def __init__(self, text: str, sender: str, timestamp: str = "", parent=None):
        super().__init__(parent)
        self.sender = sender
        self.text = text
        self.timestamp = timestamp or time.strftime("%H:%M")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 4, 16, 4)
        layout.setSpacing(0)

        # Configurar colores de consola minimalistas
        time_color = C.TEXT_DIM
        if sender == "you":
            prefix = f"<font color='{C.PRI}'><b>You:</b></font>"
            text_color = C.WHITE
        elif sender == "ai":
            prefix = f"<font color='{C.GREEN}'><b>Jarvis:</b></font>"
            text_color = C.TEXT
        elif sender == "file":
            prefix = f"<font color='{C.GREEN_D}'><b>File:</b></font>"
            text_color = C.TEXT_MED
        else:
            prefix = f"<font color='{C.TEXT_DIM}'><b>Sys:</b></font>"
            text_color = C.TEXT_DIM

        # Escapar el texto para evitar romper la etiqueta de Rich Text con caracteres especiales de HTML
        from html import escape
        escaped_text = escape(text).replace("\n", "<br>")

        # Formato de línea cyberpunk simétrico continuo
        full_html = f"<font color='{time_color}' face='Courier New'>{self.timestamp}</font> &nbsp; {prefix} &nbsp; <font color='{text_color}'>{escaped_text}</font>"

        self.label = QLabel(full_html)
        self.label.setFont(_font_ui(10))
        self.label.setWordWrap(True)
        self.label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.label.setStyleSheet("background: transparent; border: none;")

        layout.addWidget(self.label)


class ChatModeWidget(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setStyleSheet(f"background: {C.BG};")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        header = QWidget()
        header.setFixedHeight(28)
        header_lay = QHBoxLayout(header)
        header_lay.setContentsMargins(4, 0, 4, 0)

        title_text = QLabel("JARVIS")
        title_text.setFont(_font_mono(10, bold=True))
        title_text.setStyleSheet(f"color: {C.PRI};")

        mode_pill = QLabel("CHAT")
        mode_pill.setFont(_font_ui(7, bold=True))
        mode_pill.setStyleSheet(
            f"color: {C.PRI}; background: {C.PRI_GHO}; "
            f"border: 1px solid {C.PRI_DIM}; border-radius: 3px; padding: 2px 6px;"
        )

        header_lay.addWidget(title_text)
        header_lay.addSpacing(8)
        header_lay.addWidget(mode_pill)
        header_lay.addStretch()

        self.hud_btn = QPushButton("HUD [F1]")
        self.hud_btn.setFont(_font_ui(8, bold=True))
        self.hud_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hud_btn.setFixedSize(72, 24)
        self.hud_btn.setStyleSheet(_ss_btn_ghost())
        self.hud_btn.clicked.connect(lambda: self.main_window.switch_mode("hud"))
        header_lay.addWidget(self.hud_btn)
        layout.addWidget(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setStyleSheet(f"""
            QScrollArea {{ {_ss_panel()} }}
            {_ss_scrollbar(6)}
        """)

        self.scroll_widget = QWidget()
        self.scroll_widget.setStyleSheet(f"background: {C.PANEL};")
        self.scroll_layout = QVBoxLayout(self.scroll_widget)
        self.scroll_layout.setContentsMargins(0, 8, 0, 8)
        self.scroll_layout.setSpacing(2)
        self.scroll_layout.addStretch(1)

        self.scroll.setWidget(self.scroll_widget)
        layout.addWidget(self.scroll, stretch=1)

        self.file_info_bar = QWidget()
        self.file_info_bar.setFixedHeight(28)
        self.file_info_bar.setCursor(Qt.CursorShape.PointingHandCursor)
        self.file_info_bar.mousePressEvent = self._browse
        self.file_info_bar.setStyleSheet(
            f"background: {C.PANEL2}; border: 1px solid {C.BORDER_A}; border-radius: 4px;"
        )
        fib_lay = QHBoxLayout(self.file_info_bar)
        fib_lay.setContentsMargins(8, 0, 8, 0)

        self.file_icon = QLabel("FILE")
        self.file_icon.setFont(_font_ui(7, bold=True))
        self.file_icon.setStyleSheet(f"color: {C.TEXT_DIM};")
        self.file_lbl = QLabel("No file uploaded — drag & drop to analyze")
        self.file_lbl.setFont(_font_ui(8))
        self.file_lbl.setStyleSheet(f"color: {C.TEXT_DIM};")

        self.clear_file_btn = QPushButton("X")
        self.clear_file_btn.setFixedSize(18, 18)
        self.clear_file_btn.setFont(_font_ui(8, bold=True))
        self.clear_file_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_file_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.ERROR}; border: none;
            }}
            QPushButton:hover {{
                background: rgba(255, 51, 85, 0.2); border-radius: 9px;
            }}
        """)
        self.clear_file_btn.clicked.connect(self._clear_loaded_file)
        self.clear_file_btn.hide()

        fib_lay.addWidget(self.file_icon)
        fib_lay.addWidget(self.file_lbl)
        fib_lay.addStretch()
        fib_lay.addWidget(self.clear_file_btn)
        layout.addWidget(self.file_info_bar)

        # Contenedor de la barra de entrada en forma de píldora flotante minimalista (Pill Frame)
        self.pill_frame = QFrame()
        self.pill_frame.setObjectName("PillFrame")
        self.pill_frame.setFixedHeight(40)
        self.pill_frame.setStyleSheet(f"""
            QFrame#PillFrame {{
                background: {C.PANEL};
                border: 1px solid {C.BORDER_A};
                border-radius: 20px;
            }}
            QFrame#PillFrame:focus-within {{
                border: 1px solid {C.PRI};
                background: {C.PRI_GHO};
            }}
        """)

        pill_layout = QHBoxLayout(self.pill_frame)
        pill_layout.setContentsMargins(6, 2, 6, 2)
        pill_layout.setSpacing(6)

        # Botón de micrófono sutil a la izquierda dentro de la píldora
        self.mic_btn = QPushButton("🎤")
        self.mic_btn.setFixedSize(30, 30)
        self.mic_btn.setFont(_font_ui(10))
        self.mic_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mic_btn.clicked.connect(self.main_window._toggle_mute)
        pill_layout.addWidget(self.mic_btn)
        self._style_mic_btn()

        # Campo de entrada de texto plano/sin bordes
        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Send a message to JARVIS...")
        self.input_field.setFont(_font_ui(9))
        self.input_field.setStyleSheet(f"background: transparent; border: none; color: {C.WHITE}; padding-left: 2px;")
        self.input_field.returnPressed.connect(self._send_msg)
        pill_layout.addWidget(self.input_field)

        # Botón de enviar sutil a la derecha dentro de la píldora
        self.send_btn = QPushButton("➔")
        self.send_btn.setFixedSize(30, 30)
        self.send_btn.setFont(_font_ui(10, bold=True))
        self.send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.send_btn.setStyleSheet(f"""
            QPushButton {{
                background: transparent; color: {C.PRI}; border: none;
            }}
            QPushButton:hover {{
                color: {C.WHITE}; background: rgba(0, 212, 255, 0.15); border-radius: 15px;
            }}
        """)
        self.send_btn.clicked.connect(self._send_msg)
        pill_layout.addWidget(self.send_btn)

        layout.addWidget(self.pill_frame)
        self.setAcceptDrops(True)

    def _browse(self, event=None):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select a file for JARVIS", str(Path.home()),
            "All Files (*.*);;"
            "Images (*.jpg *.jpeg *.png *.gif *.webp *.bmp *.svg);;"
            "Documents (*.pdf *.docx *.txt *.md *.pptx);;"
            "Data (*.csv *.xlsx *.json *.xml);;"
            "Code (*.py *.js *.ts *.html *.css *.java *.cpp *.go);;"
            "Audio (*.mp3 *.wav *.ogg *.m4a *.aac *.flac);;"
            "Video (*.mp4 *.avi *.mov *.mkv *.wmv *.webm);;"
            "Archives (*.zip *.rar *.tar *.gz *.7z)",
        )
        if path:
            self.main_window._on_file_selected(path)
            self._update_file_view()

    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.file_info_bar.setStyleSheet(f"background: {C.PRI_GHO}; border: 1px solid {C.PRI}; border-radius: 4px;")
            self.file_lbl.setText("Release to upload file to JARVIS")
            self.file_lbl.setStyleSheet(f"color: {C.PRI}; font-weight: bold;")

    def dragLeaveEvent(self, event):
        self.file_info_bar.setStyleSheet(f"background: {C.PANEL2}; border: 1px solid {C.BORDER_A}; border-radius: 4px;")
        self._update_file_view()

    def dropEvent(self, event: QDropEvent):
        self.file_info_bar.setStyleSheet(f"background: {C.PANEL2}; border: 1px solid {C.BORDER_A}; border-radius: 4px;")
        urls = event.mimeData().urls()
        if urls:
            path = urls[0].toLocalFile()
            self.main_window._on_file_selected(path)
            self._update_file_view()

    def _update_file_view(self):
        curr_file = self.main_window._current_file
        if curr_file:
            p = Path(curr_file)
            size = _fmt_size(p.stat().st_size)
            self.file_icon.setText("FILE")
            self.file_lbl.setText(f"{p.name} ({size}) — ready")
            self.file_lbl.setStyleSheet(f"color: {C.GREEN};")
            self.clear_file_btn.show()
        else:
            self.file_icon.setText("FILE")
            self.file_lbl.setText("No file uploaded — drag & drop to analyze")
            self.file_lbl.setStyleSheet(f"color: {C.TEXT_DIM};")
            self.clear_file_btn.hide()

    def _clear_loaded_file(self):
        self.main_window._current_file = None
        self.main_window._drop_zone.clear()
        self.main_window._file_hint.setText("No file loaded — drop or click above to upload")
        self._update_file_view()

    def _style_mic_btn(self):
        muted = self.main_window._muted
        if muted:
            self.mic_btn.setText("🎤")
            self.mic_btn.setToolTip("Microphone MUTED - Click to unmute")
            self.mic_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; color: {C.RED}; border: none; font-size: 14px;
                }}
                QPushButton:hover {{
                    background: rgba(255, 51, 85, 0.15); border-radius: 15px;
                }}
            """)
        else:
            self.mic_btn.setText("🎤")
            self.mic_btn.setToolTip("Microphone ACTIVE - Click to mute")
            self.mic_btn.setStyleSheet(f"""
                QPushButton {{
                    background: transparent; color: {C.GREEN}; border: none; font-size: 14px;
                }}
                QPushButton:hover {{
                    background: rgba(0, 255, 136, 0.15); border-radius: 15px;
                }}
            """)

    def add_message(self, text: str, sender: str):
        if sender == "you" or sender == "ai":
            lower = text.lower().strip()
            if lower.startswith("you:"):
                text = text[4:].strip()
            elif lower.startswith("jarvis:"):
                text = text[7:].strip()
        
        text = text.replace("<ctrl0>", "").replace("<ctrl1>", "").replace("<ctrl2>", "").strip()
        if not text: return
        
        bubble = ChatBubble(text, sender)
        count = self.scroll_layout.count()
        self.scroll_layout.insertWidget(count - 1, bubble)
        QTimer.singleShot(50, self._scroll_to_bottom)

    def _scroll_to_bottom(self):
        sb = self.scroll.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _send_msg(self):
        txt = self.input_field.text().strip()
        if not txt: return
        self.input_field.clear()
        self.add_message(txt, "you")
        if self.main_window.on_text_command:
            threading.Thread(target=self.main_window.on_text_command, args=(txt,), daemon=True).start()


class ModeToggleButton(QPushButton):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self.main_window = main_window
        self.setFixedSize(56, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("Toggle Chat / HUD Mode")
        self.clicked.connect(self._toggle_mode)
        self.update_icon_for_mode("hud")

    def update_icon_for_mode(self, mode: str):
        if mode == "chat":
            self.setText("HUD")
            self.setToolTip("Switch to HUD Mode (F1)")
            self.setStyleSheet(f"""
                QPushButton {{
                    background: {C.PANEL}; color: {C.PRI};
                    border: 1px solid {C.PRI_DIM}; border-radius: 14px;
                    font-family: '{_UI_FONT}'; font-size: 8pt; font-weight: bold;
                }}
                QPushButton:hover {{
                    background: {C.PRI_GHO}; border: 1px solid {C.PRI};
                }}
            """)
        else:
            self.setText("CHAT")
            self.setToolTip("Switch to Chat Mode (F2)")
            self.setStyleSheet(f"""
                QPushButton {{
                    background: {C.PANEL}; color: {C.TEXT_MED};
                    border: 1px solid {C.BORDER_B}; border-radius: 14px;
                    font-family: '{_UI_FONT}'; font-size: 8pt; font-weight: bold;
                }}
                QPushButton:hover {{
                    background: {C.PRI_GHO}; color: {C.PRI}; border: 1px solid {C.PRI};
                }}
            """)

    def _toggle_mode(self):
        current_mode = getattr(self.main_window, "_ui_mode", "hud")
        new_mode = "chat" if current_mode == "hud" else "hud"
        self.main_window.switch_mode(new_mode)


class NotificationWidget(QFrame):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setFixedWidth(280)
        self.setFixedHeight(36)

        self.setStyleSheet(f"""
            QFrame {{
                background: {C.PANEL2};
                border: 1px solid {C.BORDER_B};
                border-radius: 6px;
            }}
        """)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 4, 10, 4)
        lay.setSpacing(8)

        icon = QLabel("!")
        icon.setFont(_font_mono(10, bold=True))
        icon.setStyleSheet(f"color: {C.PRI}; background: transparent; border: none;")
        lay.addWidget(icon)

        self.lbl = QLabel(text)
        self.lbl.setFont(_font_ui(8, bold=True))
        self.lbl.setStyleSheet(f"color: {C.TEXT}; background: transparent; border: none;")
        self.lbl.setWordWrap(True)
        lay.addWidget(self.lbl, stretch=1)
        
        self.opacity_effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity_effect)
        
        self._tmr = QTimer(self)
        self._tmr.setSingleShot(True)
        self._tmr.timeout.connect(self._fade_out)
        self._tmr.start(4500)
        
        self.anim = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.anim.setDuration(400)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.start()

    def _fade_out(self):
        self.anim_out = QPropertyAnimation(self.opacity_effect, b"opacity")
        self.anim_out.setDuration(400)
        self.anim_out.setStartValue(1.0)
        self.anim_out.setEndValue(0.0)
        self.anim_out.finished.connect(self.deleteLater)
        self.anim_out.start()


_active_window = None

def get_active_window():
    global _active_window
    return _active_window

def request_execution_permission(code: str) -> bool:
    win = get_active_window()
    if not win:
        print("[Security] ⚠️ No active MainWindow to request permission. Denying execution.")
        return False
    res = []
    win._exec_query_sig.emit(code, res)
    return res[0] if res else False


# ── Vision Mirror (Floating Webcam) ──────────────────────────────────────
class VisionMirror(QWidget):
    """
    Ventana flotante sin bordes, arrastrable y always-on-top que muestra
    la webcam del usuario. Emite un fotograma cada ~2 s al EventBus para
    que Gemini lo analice.
    """
    _frame_sig = pyqtSignal(object)   # QPixmap ready to paint
    _MIRROR_W, _MIRROR_H = 320, 240
    _CAPTURE_INTERVAL_S = 2.0         # un frame para la IA cada 2 s

    def __init__(self, parent=None):
        super().__init__(parent, Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedSize(self._MIRROR_W + 16, self._MIRROR_H + 36)

        self._pixmap: QPixmap | None = None
        self._drag_pos = None
        self._running = False
        self._capture_thread: threading.Thread | None = None

        self._frame_sig.connect(self._on_frame)

        # Posición inicial: esquina inferior derecha de la pantalla
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.width() - self.width() - 24,
                  screen.height() - self.height() - 24)

    # ── Pintura ──────────────────────────────────────────────────────
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Fondo redondeado
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)
        p.setClipPath(path)

        # Panel oscuro
        p.fillRect(self.rect(), qcol(C.PANEL, 230))

        # Borde glow
        pen = QPen(qcol(C.PRI, 160), 2)
        p.setPen(pen)
        p.drawRoundedRect(QRectF(1, 1, self.width()-2, self.height()-2), 14, 14)

        # Etiqueta superior
        p.setPen(qcol(C.PRI, 200))
        p.setFont(_font_ui(8, bold=True))
        p.drawText(12, 18, "⊙  VISION ACTIVE")

        # Fotograma de la cámara
        if self._pixmap:
            img_rect = QRectF(8, 28, self._MIRROR_W, self._MIRROR_H)
            clip = QPainterPath()
            clip.addRoundedRect(img_rect, 8, 8)
            p.setClipPath(clip)
            p.drawPixmap(int(img_rect.x()), int(img_rect.y()),
                         self._pixmap.scaled(
                             self._MIRROR_W, self._MIRROR_H,
                             Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation))
        else:
            # placeholder
            p.setPen(qcol(C.TEXT_DIM))
            p.setFont(_font_ui(9))
            p.drawText(QRectF(8, 28, self._MIRROR_W, self._MIRROR_H),
                       Qt.AlignmentFlag.AlignCenter, "Initializing camera…")
        p.end()

    # ── Arrastre ─────────────────────────────────────────────────────
    def mousePressEvent(self, ev):
        if ev.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = ev.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, ev):
        if self._drag_pos and ev.buttons() & Qt.MouseButton.LeftButton:
            self.move(ev.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, _):
        self._drag_pos = None

    # ── Control ──────────────────────────────────────────────────────
    def activate(self):
        """Enciende la cámara y muestra el espejo."""
        if self._running:
            return
        self._running = True
        self._capture_thread = threading.Thread(
            target=self._capture_loop, daemon=True, name="VisionCapture")
        self._capture_thread.start()
        self.show()
        self.raise_()

    def deactivate(self):
        """Apaga la cámara y oculta el espejo."""
        self._running = False
        self.hide()

    def is_active(self) -> bool:
        return self._running

    # ── Hilo de captura ──────────────────────────────────────────────
    def _capture_loop(self):
        from core.events import event_bus, EventType
        try:
            import cv2
        except ImportError:
            print("[Vision Mirror] ❌ OpenCV no encontrado.")
            self._running = False
            return

        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            print("[Vision Mirror] ❌ No se pudo abrir la cámara.")
            self._running = False
            return

        print("[Vision Mirror] 📷 Cámara abierta.")
        last_emit = 0.0

        try:
            while self._running:
                ret, frame = cap.read()
                if not ret:
                    time.sleep(0.05)
                    continue

                # Espejo horizontal para que se sienta natural
                frame = cv2.flip(frame, 1)

                # Convertir a QPixmap para el display (30 FPS del hilo)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = rgb.shape
                from PyQt6.QtGui import QImage
                qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
                pix = QPixmap.fromImage(qimg)
                self._frame_sig.emit(pix)

                # Emitir frame a la IA cada N segundos
                now = time.time()
                if now - last_emit >= self._CAPTURE_INTERVAL_S:
                    last_emit = now
                    try:
                        import io
                        from PIL import Image as PILImage
                        pil = PILImage.fromarray(rgb)
                        pil.thumbnail((1280, 720), PILImage.BILINEAR)
                        buf = io.BytesIO()
                        pil.save(buf, format="JPEG", quality=85)
                        jpg_bytes = buf.getvalue()
                        event_bus.publish_threadsafe(
                            EventType.VISION_FRAME,
                            {"bytes": jpg_bytes, "mime": "image/jpeg"})
                    except Exception as e:
                        print(f"[Vision Mirror] ⚠️ Frame emit error: {e}")

                time.sleep(0.033)  # ~30 FPS para el espejo
        except Exception as e:
            print(f"[Vision Mirror] ❌ Capture error: {e}")
        finally:
            cap.release()
            print("[Vision Mirror] 📷 Cámara cerrada.")

    def _on_frame(self, pix):
        self._pixmap = pix
        self.update()


class MainWindow(QMainWindow):
    _log_sig     = pyqtSignal(str)
    _state_sig   = pyqtSignal(str)
    _exec_query_sig = pyqtSignal(str, list)
    _unmute_sig   = pyqtSignal()
    _show_sig     = pyqtSignal()
    _vision_sig   = pyqtSignal(bool)

    def __init__(self, face_path: str):
        super().__init__()
        self.setWindowTitle("J.A.R.V.I.S — MARK XXXIX")
        self.setMinimumSize(_MIN_W, _MIN_H)
        self.resize(_DEFAULT_W, _DEFAULT_H)

        screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            (screen.width()  - _DEFAULT_W) // 2,
            (screen.height() - _DEFAULT_H) // 2,
        )

        self.on_text_command  = None
        self._muted           = False
        self._current_file: str | None = None

        self._ui_mode = "hud"

        central = QWidget()
        central.setStyleSheet(f"background: {C.BG};")
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_header())

        # Contenedor para Modo HUD
        self._hud_view_widget = QWidget()
        self._hud_view_widget.setStyleSheet("background: transparent;")
        hud_lay = QHBoxLayout(self._hud_view_widget)
        hud_lay.setContentsMargins(0, 0, 0, 0)
        hud_lay.setSpacing(0)

        self._left_panel = self._build_left_panel()
        hud_lay.addWidget(self._left_panel, stretch=0)

        self.hud = HudCanvas(face_path)
        self.hud.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        hud_lay.addWidget(self.hud, stretch=5)

        self._right_panel = self._build_right_panel()
        hud_lay.addWidget(self._right_panel, stretch=0)

        # Contenedor para Modo Chat
        self._chat_view_widget = ChatModeWidget(self)

        # Stack de Vistas
        self._view_stack = QStackedWidget()
        self._view_stack.addWidget(self._hud_view_widget)
        self._view_stack.addWidget(self._chat_view_widget)

        root.addWidget(self._view_stack, stretch=1)
        root.addWidget(self._build_footer())

        # Botón Flotante de Cambio de Modo
        self._mode_toggle_btn = ModeToggleButton(self, self)
        self._mode_toggle_btn.show()

        self._clock_tmr = QTimer(self)
        self._clock_tmr.timeout.connect(self._tick_clock)
        self._clock_tmr.start(1000)
        self._tick_clock()

        # Metrik güncelleme timer'ı
        self._metric_tmr = QTimer(self)
        self._metric_tmr.timeout.connect(self._update_metrics)
        self._metric_tmr.start(2000)
        self._update_metrics()

        global _active_window
        _active_window = self

        self._log_sig.connect(self._handle_log_signal)
        self._state_sig.connect(self._apply_state)
        self._exec_query_sig.connect(self._show_exec_query_dialog, Qt.ConnectionType.BlockingQueuedConnection)
        self._unmute_sig.connect(self._unmute_from_sig)
        self._show_sig.connect(self._show_from_sig)

        # Vision Mirror
        self._vision_mirror = VisionMirror()
        self._vision_sig.connect(self._set_vision)

        self._overlay: SetupOverlay | None = None
        self._ready = self._check_config()
        if not self._ready:
            self._show_setup()

        sc_hud = QShortcut(QKeySequence("F1"), self)
        sc_hud.activated.connect(lambda: self.switch_mode("hud"))
        sc_chat = QShortcut(QKeySequence("F2"), self)
        sc_chat.activated.connect(lambda: self.switch_mode("chat"))

        sc_vision = QShortcut(QKeySequence("F3"), self)
        sc_vision.activated.connect(self._toggle_vision)
        sc_mute = QShortcut(QKeySequence("F4"), self)
        sc_mute.activated.connect(self._toggle_mute)
        sc_full = QShortcut(QKeySequence("F11"), self)
        sc_full.activated.connect(self._toggle_fullscreen)

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _unmute_from_sig(self):
        if self._muted:
            self._toggle_mute()

    def _show_from_sig(self):
        if self.isMinimized():
            self.showNormal()
        elif not self.isVisible():
            self.show()
        self.activateWindow()
        self.raise_()

    def is_visible_and_active(self):
        return self.isVisible() and not self.isMinimized()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self._overlay and self._overlay.isVisible():
            ow, oh = 460, 390
            cw = self.centralWidget()
            self._overlay.setGeometry(
                (cw.width()  - ow) // 2,
                (cw.height() - oh) // 2,
                ow, oh,
            )
        if hasattr(self, "_mode_toggle_btn"):
            self._mode_toggle_btn.move(self.width() - 68, self.height() - 48)

    def closeEvent(self, event):
        import os
        os._exit(0)

    def _update_metrics(self):
        snap = _metrics.snapshot()

        # CPU
        cpu = snap["cpu"]
        self._bar_cpu.set_value(cpu, f"{cpu:.0f}%")

        # MEM
        mem = snap["mem"]
        self._bar_mem.set_value(mem, f"{mem:.0f}%")

        # NET
        net = snap["net"]
        if net < 1.0:
            net_str = f"{net*1024:.0f}KB/s"
        else:
            net_str = f"{net:.1f}MB/s"
        net_pct = min(100, net * 10)  # 10 MB/s = %100
        self._bar_net.set_value(net_pct, net_str)

        # GPU
        gpu = snap["gpu"]
        if gpu >= 0:
            self._bar_gpu.set_value(gpu, f"{gpu:.0f}%")
        else:
            self._bar_gpu.set_value(0, "N/A")

        # TMP
        tmp = snap["tmp"]
        if tmp >= 0:
            tmp_pct = min(100, (tmp / 100) * 100)
            self._bar_tmp.set_value(tmp_pct, f"{tmp:.0f}°C")
        else:
            self._bar_tmp.set_value(0, "N/A")

        try:
            boot_t  = psutil.boot_time()
            elapsed = time.time() - boot_t
            h = int(elapsed // 3600)
            m = int((elapsed % 3600) // 60)
            self._uptime_lbl.setText(f"UP  {h:02d}:{m:02d}")
        except Exception:
            self._uptime_lbl.setText("UP  --:--")

        try:
            proc_count = len(psutil.pids())
            self._proc_lbl.setText(f"PROC  {proc_count}")
        except Exception:
            self._proc_lbl.setText("PROC  --")


    def _build_header(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(44)
        w.setStyleSheet(f"background: {C.DARK}; border-bottom: 1px solid {C.BORDER_B};")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 0, 12, 0)

        menu_btn = QPushButton("MENU")
        menu_btn.setFixedSize(56, 24)
        menu_btn.setFont(_font_ui(8, bold=True))
        menu_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        menu_btn.setStyleSheet(_ss_btn_ghost())

        def show_menu():
            menu = QMenu(self)
            menu.setStyleSheet(f"""
                QMenu {{
                    background-color: {C.PANEL};
                    color: {C.TEXT};
                    border: 1px solid {C.BORDER};
                    font-family: '{_UI_FONT}';
                }}
                QMenu::item {{ padding: 6px 20px; font-size: 9pt; }}
                QMenu::item:selected {{ background-color: {C.PRI_GHO}; color: {C.PRI}; }}
            """)
            hud_action = menu.addAction("Modo HUD  [F1]")
            chat_action = menu.addAction("Modo Chat  [F2]")
            menu.addSeparator()
            mute_action = menu.addAction("Silenciar mic  [F4]")
            fs_action = menu.addAction("Pantalla completa  [F11]")

            action = menu.exec(menu_btn.mapToGlobal(QPointF(0, menu_btn.height()).toPoint()))
            if action == hud_action:
                self.switch_mode("hud")
            elif action == chat_action:
                self.switch_mode("chat")
            elif action == mute_action:
                self._toggle_mute()
            elif action == fs_action:
                self._toggle_fullscreen()

        menu_btn.clicked.connect(show_menu)
        lay.addWidget(menu_btn)
        lay.addSpacing(8)

        title = QLabel("J.A.R.V.I.S")
        title.setFont(_font_mono(15, bold=True))
        title.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        title.setToolTip("Just A Rather Very Intelligent System")
        lay.addWidget(title)
        lay.addStretch()

        right_col = QVBoxLayout()
        right_col.setSpacing(0)
        self._clock_lbl = QLabel("00:00:00")
        self._clock_lbl.setFont(_font_mono(12, bold=True))
        self._clock_lbl.setStyleSheet(f"color: {C.PRI}; background: transparent;")
        self._clock_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        right_col.addWidget(self._clock_lbl)
        self._date_lbl = QLabel("")
        self._date_lbl.setFont(_font_ui(7))
        self._date_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        self._date_lbl.setAlignment(Qt.AlignmentFlag.AlignRight)
        right_col.addWidget(self._date_lbl)
        lay.addLayout(right_col)
        return w

    def _tick_clock(self):
        self._clock_lbl.setText(time.strftime("%H:%M:%S"))
        self._date_lbl.setText(time.strftime("%a %d %b %Y"))

    def _build_left_panel(self) -> QWidget:
        w = QWidget()
        w.setFixedWidth(_LEFT_W)
        w.setStyleSheet(f"background: {C.DARK}; border-right: 1px solid {C.BORDER};")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 10, 8, 10)
        lay.setSpacing(5)

        hdr = QLabel("SYSTEM")
        hdr.setFont(_font_ui(7, bold=True))
        hdr.setStyleSheet(
            f"color: {C.TEXT_DIM}; background: transparent; "
            f"border-bottom: 1px solid {C.BORDER}; padding-bottom: 4px;"
        )
        lay.addWidget(hdr)

        self._bar_cpu = MetricBar("CPU")
        self._bar_mem = MetricBar("MEM")
        self._bar_net = MetricBar("NET")
        self._bar_gpu = MetricBar("GPU")
        self._bar_tmp = MetricBar("TMP")

        for bar in [self._bar_cpu, self._bar_mem, self._bar_net,
                    self._bar_gpu, self._bar_tmp]:
            lay.addWidget(bar)

        lay.addSpacing(4)

        info_panel = QWidget()
        info_panel.setStyleSheet(
            f"background: {C.PANEL2}; border: 1px solid {C.BORDER}; border-radius: 4px;"
        )
        ip_lay = QVBoxLayout(info_panel)
        ip_lay.setContentsMargins(6, 5, 6, 5)
        ip_lay.setSpacing(3)

        self._uptime_lbl = QLabel("UP  --:--")
        self._uptime_lbl.setFont(_font_ui(8, bold=True))
        self._uptime_lbl.setStyleSheet(f"color: {C.GREEN}; background: transparent; border: none;")
        ip_lay.addWidget(self._uptime_lbl)

        self._proc_lbl = QLabel("PROC  --")
        self._proc_lbl.setFont(_font_ui(8))
        self._proc_lbl.setStyleSheet(f"color: {C.TEXT_MED}; background: transparent; border: none;")
        ip_lay.addWidget(self._proc_lbl)

        os_name = {"Windows": "WIN", "Darwin": "macOS", "Linux": "LINUX"}.get(_OS, _OS.upper())
        os_lbl = QLabel(f"OS  {os_name}")
        os_lbl.setFont(_font_ui(8))
        os_lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent; border: none;")
        ip_lay.addWidget(os_lbl)

        lay.addWidget(info_panel)
        lay.addStretch()
        return w
    def _build_right_panel(self) -> QWidget:
        w = QWidget()
        w.setFixedWidth(_RIGHT_W)
        w.setStyleSheet(f"background: {C.DARK}; border-left: 1px solid {C.BORDER};")
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        def _sec(txt):
            l = QLabel(txt.upper())
            l.setFont(_font_ui(7, bold=True))
            l.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
            return l

        lay.addWidget(_sec("Activity log"))
        self._log = LogWidget()
        lay.addWidget(self._log, stretch=1)

        sep = QFrame(); sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep)

        lay.addWidget(_sec("File upload"))
        self._drop_zone = FileDropZone()
        self._drop_zone.file_selected.connect(self._on_file_selected)
        lay.addWidget(self._drop_zone)

        self._file_hint = QLabel("No file loaded — drop or click above to upload")
        self._file_hint.setFont(_font_ui(7))
        self._file_hint.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        self._file_hint.setWordWrap(True)
        lay.addWidget(self._file_hint)

        sep2 = QFrame(); sep2.setFrameShape(QFrame.Shape.HLine)
        sep2.setStyleSheet(f"color: {C.BORDER}; margin: 2px 0;")
        lay.addWidget(sep2)

        lay.addWidget(_sec("Command"))
        lay.addLayout(self._build_input_row())

        self._mute_btn = QPushButton("MIC")
        self._mute_btn.setFixedHeight(30)
        self._mute_btn.setFont(_font_ui(8, bold=True))
        self._mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mute_btn.clicked.connect(self._toggle_mute)
        self._style_mute_btn()
        lay.addWidget(self._mute_btn)

        return w

    def _build_input_row(self) -> QHBoxLayout:
        row = QHBoxLayout(); row.setSpacing(5)
        self._input = QLineEdit()
        self._input.setPlaceholderText("Type a command or question…")
        self._input.setFont(_font_ui(9))
        self._input.setFixedHeight(32)
        self._input.setStyleSheet(_ss_input())
        self._input.returnPressed.connect(self._send)
        row.addWidget(self._input)

        send = QPushButton("SEND")
        send.setFixedSize(52, 32)
        send.setFont(_font_ui(8, bold=True))
        send.setCursor(Qt.CursorShape.PointingHandCursor)
        send.setStyleSheet(f"""
            QPushButton {{
                background: {C.PANEL}; color: {C.PRI};
                border: 1px solid {C.PRI_DIM}; border-radius: 4px;
            }}
            QPushButton:hover {{ background: {C.PRI_GHO}; border: 1px solid {C.PRI}; }}
        """)
        send.clicked.connect(self._send)
        row.addWidget(send)
        return row

    def _build_footer(self) -> QWidget:
        w = QWidget()
        w.setFixedHeight(18)
        w.setStyleSheet(f"background: {C.DARK}; border-top: 1px solid {C.BORDER};")
        lay = QHBoxLayout(w)
        lay.setContentsMargins(12, 0, 12, 0)

        lbl = QLabel("Mark XXXIX  ·  F1 HUD  ·  F2 Chat  ·  F4 Mute")
        lbl.setFont(_font_ui(7))
        lbl.setStyleSheet(f"color: {C.TEXT_DIM}; background: transparent;")
        lay.addWidget(lbl)
        lay.addStretch()
        return w

    def _on_file_selected(self, path: str):
        self._current_file = path
        p    = Path(path)
        cat  = _file_category(p)
        icon, _ = _FILE_ICONS.get(cat, _FILE_ICONS["unknown"])
        size = _fmt_size(p.stat().st_size)
        self._file_hint.setText(f"{icon}  {p.name}  ·  {size}  ·  Tell JARVIS what to do with it")
        self._log.append_log(f"FILE: {p.name} ({size}) loaded")
        if self.on_text_command:
            msg = (
                f"[FILE_UPLOADED] path={path} | name={p.name} | "
                f"type={p.suffix.lstrip('.')} | size={size} | "
                f"Briefly tell the user you can see the file '{p.name}' "
                f"({size}) has been uploaded and ask what they'd like to do with it."
            )
            threading.Thread(target=self.on_text_command, args=(msg,), daemon=True).start()

    def _toggle_vision(self):
        """Toggle vision mirror on/off (F3 or voice command)."""
        if self._vision_mirror.is_active():
            self._vision_mirror.deactivate()
            self._log.append_log("SYS: Vision mode deactivated.")
        else:
            self._vision_mirror.activate()
            self._log.append_log("SYS: Vision mode activated — camera feed live.")

    def _set_vision(self, on: bool):
        """Thread-safe setter called via _vision_sig."""
        if on and not self._vision_mirror.is_active():
            self._vision_mirror.activate()
            self._log.append_log("SYS: Vision mode activated — camera feed live.")
        elif not on and self._vision_mirror.is_active():
            self._vision_mirror.deactivate()
            self._log.append_log("SYS: Vision mode deactivated.")

    def _toggle_mute(self):
        self._muted = not self._muted
        self.hud.muted = self._muted
        self.hud.update()
        self._style_mute_btn()
        if hasattr(self, "_chat_view_widget"):
            self._chat_view_widget._style_mic_btn()
        if self._muted:
            self._apply_state("MUTED")
            self._log.append_log("SYS: Microphone muted.")
        else:
            self._apply_state("LISTENING")
            self._log.append_log("SYS: Microphone active.")

    def _style_mute_btn(self):
        if self._muted:
            self._mute_btn.setText("MUTED")
            self._mute_btn.setStyleSheet(_ss_mic_muted())
        else:
            self._mute_btn.setText("MIC")
            self._mute_btn.setStyleSheet(_ss_mic_active())

    def _apply_state(self, state: str):
        self.hud.state    = state
        self.hud.speaking = (state == "SPEAKING")
        self.hud.update()

    def _send(self):
        txt = self._input.text().strip()
        if not txt: return
        self._input.clear()
        self._log.append_log(f"You: {txt}")
        if self.on_text_command:
            threading.Thread(target=self.on_text_command, args=(txt,), daemon=True).start()

    def _show_exec_query_dialog(self, code: str, result_container: list):
        from PyQt6.QtWidgets import QMessageBox
        box = QMessageBox(self)
        box.setWindowTitle("J.A.R.V.I.S — Execution Authorization")
        box.setText("<b>J.A.R.V.I.S. is requesting permission to execute autogenerated code:</b>")
        
        code_preview = code if len(code) <= 800 else code[:797] + "..."
        box.setInformativeText(f"<pre style='font-family: Courier New; font-size: 9pt; color: #8ffcff;'>{code_preview}</pre>\n\nDo you authorize this execution?")
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        box.setDefaultButton(QMessageBox.StandardButton.No)
        
        box.setStyleSheet(f"""
            QMessageBox {{
                background-color: {C.PANEL};
                color: {C.TEXT};
            }}
            QLabel {{
                color: {C.TEXT};
            }}
            QPushButton {{
                background-color: {C.PANEL2};
                color: {C.PRI};
                border: 1px solid {C.BORDER};
                padding: 5px 15px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {C.PRI_GHO};
                border: 1px solid {C.PRI};
            }}
        """)
        ret = box.exec()
        if ret == QMessageBox.StandardButton.Yes:
            result_container.append(True)
        else:
            result_container.append(False)

    def switch_mode(self, mode: str):
        if getattr(self, "_ui_mode", "hud") == mode:
            return
        
        self._ui_mode = mode
        
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity")
        self._fade_anim.setDuration(120)
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.7)
        
        def on_fade_half():
            if mode == "chat":
                self._view_stack.setCurrentWidget(self._chat_view_widget)
                self._chat_view_widget._update_file_view()
                self.setMinimumSize(420, 520)
                self.resize(480, 620)
            else:
                self._view_stack.setCurrentWidget(self._hud_view_widget)
                self.setMinimumSize(_MIN_W, _MIN_H)
                self.resize(_DEFAULT_W, _DEFAULT_H)
            
            if hasattr(self, "_mode_toggle_btn"):
                self._mode_toggle_btn.update_icon_for_mode(mode)
            
            self._fade_in_anim = QPropertyAnimation(self, b"windowOpacity")
            self._fade_in_anim.setDuration(120)
            self._fade_in_anim.setStartValue(0.7)
            self._fade_in_anim.setEndValue(1.0)
            self._fade_in_anim.start()
        
        self._fade_anim.finished.connect(on_fade_half)
        self._fade_anim.start()

    def _handle_log_signal(self, text: str):
        self._log.append_log(text)
        
        tl = text.lower().strip()
        if tl.startswith("you:"):
            self._chat_view_widget.add_message(text, "you")
        elif tl.startswith("jarvis:"):
            self._chat_view_widget.add_message(text, "ai")
        elif tl.startswith("file:"):
            self._chat_view_widget.add_message(text, "file")
            self._chat_view_widget._update_file_view()
        elif "err" in tl or "fail" in tl:
            self._chat_view_widget.add_message(text, "sys")
            if getattr(self, "_ui_mode", "hud") == "chat":
                self.show_notification(f"Alert: {text}")
        elif tl.startswith("sys:"):
            self._chat_view_widget.add_message(text, "sys")
            if getattr(self, "_ui_mode", "hud") == "chat" and "online" not in tl and "initialised" not in tl:
                self.show_notification(text)
                
        self._check_voice_or_text_mode_commands(text)

    def _check_voice_or_text_mode_commands(self, text: str):
        tl = text.lower().strip()
        if tl.startswith("you:"):
            cmd = tl[4:].strip()
            chat_triggers = ["modo chat", "modo solo chat", "solo chat", "activar modo chat", "cambiar a modo chat", "pon modo chat", "modo de chat"]
            hud_triggers = ["modo normal", "modo completo", "modo hud", "desactivar modo chat", "volver a modo normal", "salir del modo chat", "modo de consola", "modo consola"]
            
            if any(t in cmd for t in chat_triggers):
                QTimer.singleShot(100, lambda: self.switch_mode("chat"))
            elif any(t in cmd for t in hud_triggers):
                QTimer.singleShot(100, lambda: self.switch_mode("hud"))

    def show_notification(self, text: str):
        notif = NotificationWidget(text, self)
        notif_w = notif.width()
        notif_x = (self.width() - notif_w) // 2
        notif.move(notif_x, 60)
        notif.show()

    def _check_config(self) -> bool:
        if not API_FILE.exists(): return False
        try:
            d = json.loads(API_FILE.read_text(encoding="utf-8"))
            return bool(d.get("gemini_api_key")) and bool(d.get("os_system"))
        except Exception:
            return False

    def _show_setup(self):
        ov = SetupOverlay(self.centralWidget())
        cw = self.centralWidget()
        ow, oh = 460, 390
        ov.setGeometry(
            (cw.width()  - ow) // 2,
            (cw.height() - oh) // 2,
            ow, oh,
        )
        ov.done.connect(self._on_setup_done)
        ov.show()
        self._overlay = ov

    def _on_setup_done(self, key: str, os_name: str):
        os.makedirs(CONFIG_DIR, exist_ok=True)
        API_FILE.write_text(
            json.dumps({"gemini_api_key": key, "os_system": os_name}, indent=4),
            encoding="utf-8",
        )
        self._ready = True
        if self._overlay:
            self._overlay.hide()
            self._overlay = None
        self._apply_state("LISTENING")
        self._log.append_log(f"SYS: Initialised. OS={os_name.upper()}. JARVIS online.")

class _RootShim:
    def __init__(self, app: QApplication):
        self._app = app
    def mainloop(self):
        self._app.exec()
    def protocol(self, *_):
        pass


class JarvisUI:
    def __init__(self, face_path: str, size=None, start_hidden=False):
        self._app = QApplication.instance() or QApplication(sys.argv)
        self._app.setApplicationName("JARVIS")
        self._app.setApplicationDisplayName("JARVIS Mark XXXIX")
        self._app.setStyle("Fusion")
        self._win = MainWindow(face_path)
        if start_hidden:
            self._win.showMinimized()
            self._win._muted = True
            self._win._style_mute_btn()
            self._win.hud.muted = True
            self._win._apply_state("MUTED")
        else:
            self._win.show()
        self.root = _RootShim(self._app)

    @property
    def muted(self) -> bool:
        return self._win._muted

    @muted.setter
    def muted(self, v: bool):
        if v != self._win._muted:
            self._win._toggle_mute()

    @property
    def current_file(self) -> str | None:
        return self._win._drop_zone.current_file()

    @property
    def on_text_command(self):
        return self._win.on_text_command

    @on_text_command.setter
    def on_text_command(self, cb):
        self._win.on_text_command = cb

    def set_state(self, state: str):
        self._win._state_sig.emit(state)

    def write_log(self, text: str):
        self._win._log_sig.emit(text)

    def wait_for_api_key(self):
        while not self._win._ready:
            time.sleep(0.1)

    def start_speaking(self):
        self.set_state("SPEAKING")

    def stop_speaking(self):
        if not self.muted:
            self.set_state("LISTENING")

    def unmute(self):
        self._win._unmute_sig.emit()

    def show_window(self):
        self._win._show_sig.emit()

    def is_visible_and_active(self):
        return self._win.is_visible_and_active()

    def toggle_vision(self, on: bool):
        """Thread-safe vision toggle — callable from any thread."""
        self._win._vision_sig.emit(on)

    @property
    def vision_active(self) -> bool:
        return self._win._vision_mirror.is_active()
