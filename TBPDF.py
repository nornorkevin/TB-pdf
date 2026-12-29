import json
import math
import os
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        fitz = None

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None


# ============================================================
# 基础设置 & 敦煌藏红咖色主题色板
# ============================================================

CM = 72.0 / 2.54
CONFIG_DIR = Path.home() / ".jobum_pdf_tool"
CONFIG_FILE = CONFIG_DIR / "settings.json"

if sys.platform == "darwin":
    UI_FONT = "PingFang SC"
    BO_FONT = "Kailasa"
    NUM_FONT = "SF Pro Display"
elif os.name == "nt":
    UI_FONT = "Microsoft YaHei UI"
    BO_FONT = "Microsoft Himalaya"
    NUM_FONT = "Segoe UI"
else:
    UI_FONT = "Noto Sans CJK SC"
    BO_FONT = "Noto Sans Tibetan"
    NUM_FONT = "DejaVu Sans"


def resolve_system_fonts(root):
    """根据当前操作系统已安装字体自动选择最合适的 UI/藏文/数字字体，避免缺失字体导致豆腐块或排版错乱。"""
    global UI_FONT, BO_FONT, NUM_FONT
    try:
        from tkinter import font as tkfont
        available = set(tkfont.families(root))
    except Exception:
        return

    def pick(candidates, fallback):
        for name in candidates:
            if name in available:
                return name
        return fallback

    if sys.platform == "darwin":
        UI_FONT = pick(["PingFang SC", "Hiragino Sans GB", "Heiti SC", "Helvetica Neue", "Arial"], UI_FONT)
        BO_FONT = pick(["Kailasa", "Tibetan Machine Uni", "Noto Sans Tibetan", UI_FONT], BO_FONT)
        NUM_FONT = pick(["SF Pro Display", "Helvetica Neue", "Arial", UI_FONT], NUM_FONT)
    elif os.name == "nt":
        UI_FONT = pick(["Microsoft YaHei UI", "Microsoft YaHei", "SimHei", "Segoe UI", "Arial"], UI_FONT)
        BO_FONT = pick(["Microsoft Himalaya", "Noto Sans Tibetan", "Tibetan Machine Uni", UI_FONT], BO_FONT)
        NUM_FONT = pick(["Segoe UI", "Microsoft YaHei UI", "Arial"], NUM_FONT)
    else:
        UI_FONT = pick(["Noto Sans CJK SC", "WenQuanYi Micro Hei", "Source Han Sans SC", "DejaVu Sans"], UI_FONT)
        BO_FONT = pick(["Noto Sans Tibetan", "Tibetan Machine Uni", "Jomolhari", UI_FONT], BO_FONT)
        NUM_FONT = pick(["DejaVu Sans", "Liberation Sans", "Noto Sans", UI_FONT], NUM_FONT)

THEME = {
    # 宣纸暖白底色与卡片层级
    "bg_app": "#F4EFE6",          # 整体背景（浅暖沙/宣纸）
    "bg_card": "#FBF8F3",         # 卡片表面（温润米白）
    "bg_subtle": "#EDE5D8",       # 次级底色（画布/列表底）
    "bg_input": "#F7F2EA",        # 普通输入框极浅底色
    # 咖色墨韵
    "ink_primary": "#2D1E17",     # 主标题/正文（深沉熟咖）
    "ink_secondary": "#6E5242",   # 次要文字/提示（温润浅咖）
    "ink_muted": "#9B8271",       # 占位/禁用文字
    "border_soft": "#E2D6C5",     # 卡片极细边框
    "border_mid": "#CDBAA3",      # 控件描边
    # 敦煌藏红
    "crimson": "#9E2A2B",         # 主色（敦煌藏红）
    "crimson_hover": "#822021",   # 悬停深藏红
    "crimson_press": "#691819",   # 按下暗藏红
    "crimson_soft": "#F3E4E1",    # 浅藏红底（次级强调按钮）
    "crimson_line": "#B84748",    # 藏红细线条
    "crimson_track": "#DFD3C3",   # 滑块未滑过底轨
    # 状态色（与敦煌色系协调）
    "success": "#4A6B4E",         # 石绿
    "warning": "#B5651D",         # 赭黄
    "danger_bg": "#F7EAE8",       # 浅朱砂
    "danger_fg": "#8E2020",       # 深朱砂
}

SCAN_PRESETS = {
    "original": ("མ་དཔེ། 原图", {"scan_mode": "original", "scan_bleach": 0, "scan_contrast": 0, "scan_detail": 50}),
    "brighten": ("ཞི་འཇམ། 柔和增亮", {"scan_mode": "brighten", "scan_bleach": 78, "scan_contrast": 35, "scan_detail": 50}),
    "sharpen":  ("དཔེ་རྙིང་ 古籍锐化", {"scan_mode": "sharpen",  "scan_bleach": 95, "scan_contrast": 62, "scan_detail": 55}),
    "bw":       ("དཀར་ནག 纯黑白",   {"scan_mode": "bw",       "scan_bleach": 100, "scan_contrast": 68, "scan_detail": 52}),
}

DEFAULTS = {
    "crop_enabled": True,
    "source_width": "37",
    "source_height": "8.5",
    "canvas_width": "37",
    "canvas_height": "8.5",
    "left": "0",
    "right": "0",
    "top": "0",
    "bottom": "0",
    "rotate_angle": "0",
    "zoom_percent": "100",
    "fit_rotated": True,
    "grayscale": False,
    "grayscale_zoom": "2",
    "scan_enabled": False,
    "scan_mode": "sharpen",
    "scan_bleach": "95",
    "scan_contrast": "62",
    "scan_detail": "55",
    "output_folder": "最终PDF文件",
    "output_suffix": "_最终",
}

IMPOSITION_MODES = {
    6: {"label": "3 条 / 6 页 (1,3,5,6,4,2)", "pattern": [1, 3, 5, 6, 4, 2]},
    8: {"label": "4 条 / 8 页 (1,3,5,7,8,6,4,2)", "pattern": [1, 3, 5, 7, 8, 6, 4, 2]},
}

TXT_ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "gbk")


class PageSizeError(Exception):
    """当前页面尺寸不足以完成中心裁剪。"""


class UserStopped(Exception):
    """用户手动停止处理。"""


# ============================================================
# 自定义 Apple 风格控件（圆角按钮、无背景藏红滑块、无背景数字框、卡片）
# ============================================================

def draw_rounded_rect(canvas, x1, y1, x2, y2, r, **kwargs):
    """在 Canvas 上绘制平滑圆角矩形。"""
    r = max(0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
    ]
    return canvas.create_polygon(pts, smooth=True, splinesteps=16, **kwargs)


class BigButton(tk.Canvas):
    """
    Apple 风格小圆角按钮（Canvas 自绘圆角，敦煌藏红与咖色主题）。
    """

    THEMES = {
        "normal": {
            "bg": "#FBF8F3", "fg": "#3E2723", "border": "#D6C6B2",
            "hover_bg": "#EFE6D8", "hover_border": "#B89F82",
            "press_bg": "#E5D8C5", "disabled_bg": "#F2ECE3", "disabled_fg": "#A89485",
        },
        "primary": {
            "bg": "#9E2A2B", "fg": "#FFFBF5", "border": "#882223",
            "hover_bg": "#862122", "hover_border": "#6F1A1B",
            "press_bg": "#6E191A", "disabled_bg": "#D5B1AC", "disabled_fg": "#F7EEEB",
        },
        "accent": {
            "bg": "#F4E5E2", "fg": "#8B2425", "border": "#DEB8B2",
            "hover_bg": "#EBD4CF", "hover_border": "#9E2A2B",
            "press_bg": "#E0C1BA", "disabled_bg": "#F2ECE3", "disabled_fg": "#A89485",
        },
        "selected": {
            "bg": "#5C3D2E", "fg": "#FFFBF5", "border": "#482F23",
            "hover_bg": "#4D3225", "hover_border": "#3A241B",
            "press_bg": "#3E271C", "disabled_bg": "#C7B5AA", "disabled_fg": "#F5EFE9",
        },
        "danger": {
            "bg": "#F8ECEA", "fg": "#8E2020", "border": "#DFB8B4",
            "hover_bg": "#F0D8D4", "hover_border": "#9E2A2B",
            "press_bg": "#E4C2BC", "disabled_bg": "#F2ECE3", "disabled_fg": "#A89485",
        },
    }

    def __init__(self, parent, text, command=None, variant="normal", padx=14, pady=8, min_width=0, font=None, radius=8, bg=None):
        self._text = text
        self._command = command
        self._theme = self.THEMES[variant]
        self._padx = padx
        self._pady = pady
        self._min_width = min_width
        self._radius = radius
        self._font = font if font else (UI_FONT, 11)
        self._enabled = True
        self._hovering = False
        self._pressing = False
        self._last_draw_key = None
        self._last_cursor = None

        if bg is None:
            try:
                bg = parent.cget("bg")
            except Exception:
                bg = THEME["bg_card"]

        super().__init__(parent, bg=bg, highlightthickness=0, bd=0, cursor="pointinghand")

        # 测量文字尺寸
        tmp_id = self.create_text(0, 0, text=self._text, font=self._font)
        bbox = self.bbox(tmp_id)
        self.delete(tmp_id)
        tw = (bbox[2] - bbox[0]) if bbox else 40
        th = (bbox[3] - bbox[1]) if bbox else 16
        w = max(tw + self._padx * 2, self._min_width * 9 if self._min_width else 0)
        h = th + self._pady * 2
        super().configure(width=w, height=h)

        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def _draw(self):
        w = max(2, self.winfo_width() if self.winfo_width() > 2 else int(self["width"]))
        h = max(2, self.winfo_height() if self.winfo_height() > 2 else int(self["height"]))
        t = self._theme

        if not self._enabled:
            fill, outline, fg = t["disabled_bg"], t["border"], t["disabled_fg"]
            cursor = "arrow"
        elif self._pressing:
            fill, outline, fg = t["press_bg"], t["hover_border"], t["fg"]
            cursor = "pointinghand"
        elif self._hovering:
            fill, outline, fg = t["hover_bg"], t["hover_border"], t["fg"]
            cursor = "pointinghand"
        else:
            fill, outline, fg = t["bg"], t["border"], t["fg"]
            cursor = "pointinghand"

        draw_key = (w, h, fill, outline, fg, self._text, self._font, self._radius)
        if draw_key == self._last_draw_key and cursor == self._last_cursor:
            return
        self._last_draw_key = draw_key

        if cursor != self._last_cursor:
            self._last_cursor = cursor
            super().configure(cursor=cursor)

        self.delete("all")
        draw_rounded_rect(self, 1, 1, w - 1, h - 1, self._radius, fill=fill, outline=outline, width=1)
        self.create_text(w / 2, h / 2, text=self._text, fill=fg, font=self._font)

    def _on_enter(self, _e=None):
        if self._hovering:
            return
        self._hovering = True
        self._draw()

    def _on_leave(self, _e=None):
        if not self._hovering and not self._pressing:
            return
        self._hovering = False
        self._pressing = False
        self._draw()

    def _on_press(self, _e=None):
        if self._enabled:
            self._pressing = True
            self._hovering = True
            self._draw()

    def _on_release(self, event=None):
        if not self._enabled:
            return
        was_pressing = self._pressing
        self._pressing = False
        inside = self._hovering
        if event is not None:
            w = self.winfo_width()
            h = self.winfo_height()
            inside = (0 <= event.x <= w) and (0 <= event.y <= h)
            self._hovering = inside
        self._draw()
        if was_pressing and inside and self._command:
            self._command()

    def set_variant(self, variant):
        new_theme = self.THEMES[variant]
        if new_theme is self._theme:
            return
        self._theme = new_theme
        self._draw()

    def configure(self, cnf=None, **kw):
        if cnf:
            kw.update(cnf)
        if "text" in kw:
            self._text = kw.pop("text")
        if "state" in kw:
            self._enabled = kw.pop("state") != "disabled"
            self._hovering = False
            self._pressing = False
        if "variant" in kw:
            self._theme = self.THEMES[kw.pop("variant")]
        if kw:
            super().configure(**kw)
        self._draw()

    config = configure


class ThinSlider(tk.Canvas):
    """
    无背景敦煌藏红线条调节条：
    - 无灰底/方框，直接融合在卡片背景上
    - 极细底轨 + 藏红进度实线 + 精致圆点滑块
    """

    def __init__(self, parent, from_=0.0, to=100.0, variable=None, command=None, bg=None, height=26):
        if bg is None:
            try:
                bg = parent.cget("bg")
            except Exception:
                bg = THEME["bg_card"]
        super().__init__(parent, bg=bg, height=height, highlightthickness=0, bd=0, cursor="pointinghand")
        self._from = float(from_)
        self._to = float(to)
        self._var = variable
        self._command = command
        self._pad = 10
        self._hover = False
        self._dragging = False
        self._value = float(variable.get()) if variable is not None else self._from
        self._last_draw_key = None

        if self._var is not None:
            self._var.trace_add("write", self._on_var_write)

        self.bind("<Configure>", lambda _e: self._draw())
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

    def _on_var_write(self, *_):
        if self._dragging or self._var is None:
            return
        try:
            self._value = max(self._from, min(self._to, float(self._var.get())))
        except Exception:
            return
        self._draw()

    def _x_to_val(self, x):
        w = max(1, self.winfo_width())
        usable = max(1, w - 2 * self._pad)
        ratio = max(0.0, min(1.0, (x - self._pad) / usable))
        return self._from + ratio * (self._to - self._from)

    def _val_to_x(self, val):
        w = max(1, self.winfo_width())
        usable = max(1, w - 2 * self._pad)
        span = (self._to - self._from) or 1.0
        ratio = max(0.0, min(1.0, (val - self._from) / span))
        return self._pad + ratio * usable

    def _draw(self):
        w = self.winfo_width()
        h = self.winfo_height()
        if w <= 10 or h <= 4:
            return
        tx = self._val_to_x(self._value)
        draw_key = (w, h, round(tx, 1), self._hover, self._dragging)
        if draw_key == self._last_draw_key:
            return
        self._last_draw_key = draw_key

        self.delete("all")
        cy = h / 2.0
        x0 = self._pad
        x1 = w - self._pad

        # 未滑过极细底轨（浅咖）
        self.create_line(x0, cy, x1, cy, fill=THEME["crimson_track"], width=2, capstyle="round")
        # 已滑过进度线（敦煌藏红）
        if tx > x0:
            self.create_line(x0, cy, tx, cy, fill=THEME["crimson"], width=2.5, capstyle="round")

        # 圆点滑块（无多余背景，精致藏红描边）
        r = 7.0 if (self._hover or self._dragging) else 6.0
        fill_c = THEME["crimson"] if self._dragging else THEME["bg_card"]
        self.create_oval(tx - r, cy - r, tx + r, cy + r, fill=fill_c, outline=THEME["crimson"], width=2)

    def _update_from_event(self, event):
        val = self._x_to_val(event.x)
        if abs(val - self._value) < 1e-4:
            return
        self._value = val
        if self._var is not None:
            self._var.set(val)
        if self._command is not None:
            self._command(str(val))
        self._draw()

    def _on_enter(self, _e):
        if self._hover:
            return
        self._hover = True
        self._draw()

    def _on_leave(self, _e):
        if not self._hover:
            return
        self._hover = False
        if not self._dragging:
            self._draw()

    def _on_press(self, event):
        self._dragging = True
        self._update_from_event(event)

    def _on_drag(self, event):
        if self._dragging:
            self._update_from_event(event)

    def _on_release(self, _event):
        self._dragging = False
        self._draw()


class Card(tk.Frame):
    """Apple 风格敦煌暖白卡片容器。"""

    def __init__(self, parent, title=None, padx=16, pady=12):
        super().__init__(
            parent,
            bg=THEME["bg_card"],
            highlightbackground=THEME["border_soft"],
            highlightcolor=THEME["border_soft"],
            highlightthickness=1,
            bd=0,
        )
        self.inner = tk.Frame(self, bg=THEME["bg_card"], padx=padx, pady=pady)
        self.inner.pack(fill="both", expand=True)
        if title:
            title_row = tk.Frame(self.inner, bg=THEME["bg_card"])
            title_row.pack(fill="x", pady=(0, 8))
            # 藏红小竖条点缀
            tk.Frame(title_row, bg=THEME["crimson"], width=3, height=13).pack(side="left", padx=(0, 7))
            tk.Label(
                title_row,
                text=title,
                bg=THEME["bg_card"],
                fg=THEME["ink_primary"],
                font=(UI_FONT, 11, "bold"),
            ).pack(side="left")


def make_underline_entry(parent, textvariable, width=8, font=None, bg=None, line_color=None, justify="center"):
    """无背景边框输入框，仅底部一条极细敦煌藏红/浅咖线条。"""
    if bg is None:
        bg = THEME["bg_card"]
    if line_color is None:
        line_color = THEME["crimson_line"]
    if font is None:
        font = (NUM_FONT, 11, "bold")

    wrap = tk.Frame(parent, bg=bg)
    entry = tk.Entry(
        wrap,
        textvariable=textvariable,
        width=width,
        font=font,
        bg=bg,
        fg=THEME["ink_primary"],
        insertbackground=THEME["crimson"],
        relief="flat",
        bd=0,
        highlightthickness=0,
        justify=justify,
    )
    entry.pack(fill="x", ipady=2)
    line = tk.Frame(wrap, bg=line_color, height=1)
    line.pack(fill="x")

    entry.bind("<FocusIn>", lambda _e: line.configure(bg=THEME["crimson"], height=2))
    entry.bind("<FocusOut>", lambda _e: line.configure(bg=line_color, height=1))
    return wrap, entry


# ============================================================
# 通用工具函数
# ============================================================

def load_settings():
    settings = DEFAULTS.copy()
    try:
        if CONFIG_FILE.exists():
            with CONFIG_FILE.open("r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                for key in DEFAULTS:
                    if key in saved:
                        if isinstance(DEFAULTS[key], bool):
                            settings[key] = bool(saved[key])
                        else:
                            settings[key] = str(saved[key])
    except Exception:
        pass
    return settings


def save_settings(settings):
    try:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        temp_file = CONFIG_FILE.with_suffix(".tmp")
        with temp_file.open("w", encoding="utf-8") as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
        os.replace(temp_file, CONFIG_FILE)
    except Exception:
        pass


def open_folder(folder_path):
    path = Path(folder_path)
    if not path.exists():
        return False
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        elif os.name == "nt":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        return False


def unique_file_path(target_path):
    path = Path(target_path)
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    index = 2
    candidate = parent / f"{stem}_{index}{suffix}"
    while candidate.exists():
        index += 1
        candidate = parent / f"{stem}_{index}{suffix}"
    return candidate


def number(settings, key, label, allow_negative=False, default_if_empty=None):
    raw = str(settings.get(key, "")).strip()
    if raw == "" and default_if_empty is not None:
        return float(default_if_empty)
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"“{label}”必须填写数字。")
    if not allow_negative and value < 0:
        raise ValueError(f"“{label}”不能小于 0。")
    return value


def read_layout(settings):
    angle = number(settings, "rotate_angle", "旋转角度", allow_negative=True, default_if_empty=0.0)
    zoom_percent = number(settings, "zoom_percent", "等比缩放倍率", default_if_empty=100.0)
    fit_rotated = bool(settings.get("fit_rotated", True))

    grayscale = bool(settings.get("grayscale", False))
    grayscale_zoom = number(settings, "grayscale_zoom", "清晰度 zoom", default_if_empty=2.0)
    scan_enabled = bool(settings.get("scan_enabled", False))
    scan_mode = str(settings.get("scan_mode", "sharpen"))
    if scan_mode not in SCAN_PRESETS:
        scan_mode = "sharpen"
    scan_bleach = max(0.0, min(100.0, number(settings, "scan_bleach", "去底强度", default_if_empty=95.0)))
    scan_contrast = max(0.0, min(100.0, number(settings, "scan_contrast", "文字对比", default_if_empty=62.0)))
    scan_detail = max(0.0, min(100.0, number(settings, "scan_detail", "黑白粗细", default_if_empty=55.0)))

    if scan_enabled:
        grayscale = True

    if zoom_percent <= 0:
        raise ValueError("“等比缩放倍率”必须大于 0。")
    if not (0.5 <= grayscale_zoom <= 10.0):
        raise ValueError("“清晰度 zoom”请填写 0.5 到 10 之间的数字（默认 2，约 144 DPI）。")

    has_canvas_dims = all(str(settings.get(k, "")).strip() != "" for k in ("canvas_width", "canvas_height"))
    has_source_dims = all(str(settings.get(k, "")).strip() != "" for k in ("source_width", "source_height"))
    crop_enabled = bool(settings.get("crop_enabled", True)) and has_canvas_dims

    if not crop_enabled:
        return {
            "crop_enabled": False,
            "has_source_dims": False,
            "source_width": 0.0, "source_height": 0.0,
            "canvas_width": 0.0, "canvas_height": 0.0,
            "left": 0.0, "right": 0.0, "top": 0.0, "bottom": 0.0,
            "angle": angle, "zoom_percent": zoom_percent, "fit_rotated": fit_rotated,
            "grayscale": grayscale, "grayscale_zoom": grayscale_zoom, "grayscale_dpi": grayscale_zoom * 72.0,
            "scan_enabled": scan_enabled, "scan_mode": scan_mode,
            "scan_bleach": scan_bleach, "scan_contrast": scan_contrast, "scan_detail": scan_detail,
            "base_scale": 1.0, "scale": zoom_percent / 100.0,
            "content_width": 0.0, "content_height": 0.0,
            "bound_width": 0.0, "bound_height": 0.0,
            "x_cm": 0.0, "y_cm": 0.0,
            "center_x_cm": 0.0, "center_y_cm": 0.0,
            "overflows_canvas": False,
        }

    cw = number(settings, "canvas_width", "最终画布宽度")
    ch = number(settings, "canvas_height", "最终画布高度")
    left = number(settings, "left", "左留白", default_if_empty=0.0)
    right = number(settings, "right", "右留白", default_if_empty=0.0)
    top = number(settings, "top", "上留白", default_if_empty=0.0)
    bottom = number(settings, "bottom", "下留白", default_if_empty=0.0)

    if min(cw, ch) <= 0:
        raise ValueError("启用画布排版时，画布尺寸必须大于 0（若不排版可取消勾选或清空）。")

    available_w = cw - left - right
    available_h = ch - top - bottom
    if available_w <= 0 or available_h <= 0:
        raise ValueError("四边留白之和过大，没有剩余的内容放置区域。")

    center_x_cm = left + available_w / 2
    center_y_cm = top + available_h / 2

    if not has_source_dims:
        return {
            "crop_enabled": True,
            "has_source_dims": False,
            "source_width": 0.0, "source_height": 0.0,
            "canvas_width": cw, "canvas_height": ch,
            "left": left, "right": right, "top": top, "bottom": bottom,
            "angle": angle, "zoom_percent": zoom_percent, "fit_rotated": fit_rotated,
            "grayscale": grayscale, "grayscale_zoom": grayscale_zoom, "grayscale_dpi": grayscale_zoom * 72.0,
            "scan_enabled": scan_enabled, "scan_mode": scan_mode,
            "scan_bleach": scan_bleach, "scan_contrast": scan_contrast, "scan_detail": scan_detail,
            "base_scale": 1.0, "scale": zoom_percent / 100.0,
            "content_width": 0.0, "content_height": 0.0,
            "bound_width": 0.0, "bound_height": 0.0,
            "x_cm": center_x_cm, "y_cm": center_y_cm,
            "center_x_cm": center_x_cm, "center_y_cm": center_y_cm,
            "overflows_canvas": False,
        }

    sw = number(settings, "source_width", "中心裁剪宽度")
    sh = number(settings, "source_height", "中心裁剪高度")
    if min(sw, sh) <= 0:
        raise ValueError("中心裁剪宽度和高度必须大于 0（也可以留空以按整页适配）。")

    rad = math.radians(angle)
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    rotated_w = sw * cos_a + sh * sin_a
    rotated_h = sw * sin_a + sh * cos_a

    base_scale = min(available_w / rotated_w, available_h / rotated_h) if fit_rotated else min(available_w / sw, available_h / sh)
    scale = base_scale * (zoom_percent / 100.0)

    content_w = sw * scale
    content_h = sh * scale
    bound_w = rotated_w * scale
    bound_h = rotated_h * scale

    x_cm = center_x_cm - content_w / 2
    y_cm = center_y_cm - content_h / 2

    return {
        "crop_enabled": True,
        "has_source_dims": True,
        "source_width": sw, "source_height": sh,
        "canvas_width": cw, "canvas_height": ch,
        "left": left, "right": right, "top": top, "bottom": bottom,
        "angle": angle, "zoom_percent": zoom_percent, "fit_rotated": fit_rotated,
        "grayscale": grayscale, "grayscale_zoom": grayscale_zoom, "grayscale_dpi": grayscale_zoom * 72.0,
        "scan_enabled": scan_enabled, "scan_mode": scan_mode,
        "scan_bleach": scan_bleach, "scan_contrast": scan_contrast, "scan_detail": scan_detail,
        "base_scale": base_scale, "scale": scale,
        "content_width": content_w, "content_height": content_h,
        "bound_width": bound_w, "bound_height": bound_h,
        "x_cm": x_cm, "y_cm": y_cm,
        "center_x_cm": center_x_cm, "center_y_cm": center_y_cm,
        "overflows_canvas": (bound_w > cw + 1e-4) or (bound_h > ch + 1e-4),
    }


def compute_canvas_geometry(clip_rect, layout):
    sw = clip_rect.width / CM
    sh = clip_rect.height / CM
    cw = layout["canvas_width"]
    ch = layout["canvas_height"]
    left = layout["left"]
    right = layout["right"]
    top = layout["top"]
    bottom = layout["bottom"]
    available_w = cw - left - right
    available_h = ch - top - bottom

    angle = layout["angle"]
    rad = math.radians(angle)
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    rotated_w = sw * cos_a + sh * sin_a
    rotated_h = sw * sin_a + sh * cos_a

    base_scale = (
        min(available_w / rotated_w, available_h / rotated_h)
        if layout["fit_rotated"]
        else min(available_w / sw, available_h / sh)
    )
    scale = base_scale * (layout["zoom_percent"] / 100.0)
    content_w = sw * scale
    content_h = sh * scale
    center_x_cm = left + available_w / 2
    center_y_cm = top + available_h / 2
    x_cm = center_x_cm - content_w / 2
    y_cm = center_y_cm - content_h / 2

    dest_rect = fitz.Rect(
        x_cm * CM,
        y_cm * CM,
        (x_cm + content_w) * CM,
        (y_cm + content_h) * CM,
    )
    return cw * CM, ch * CM, dest_rect, center_x_cm * CM, center_y_cm * CM


def compute_uncropped_geometry(page_rect, layout):
    pw = page_rect.width
    ph = page_rect.height
    angle = layout["angle"]
    rad = math.radians(angle)
    cos_a = abs(math.cos(rad))
    sin_a = abs(math.sin(rad))
    rot_w = pw * cos_a + ph * sin_a
    rot_h = pw * sin_a + ph * cos_a
    base_scale = min(pw / rot_w, ph / rot_h) if layout["fit_rotated"] else 1.0
    scale = base_scale * (layout["zoom_percent"] / 100.0)
    cw_pt = pw * scale
    ch_pt = ph * scale
    cx_pt = pw / 2.0
    cy_pt = ph / 2.0
    dest_rect = fitz.Rect(cx_pt - cw_pt / 2.0, cy_pt - ch_pt / 2.0, cx_pt + cw_pt / 2.0, cy_pt + ch_pt / 2.0)
    return pw, ph, dest_rect, cx_pt, cy_pt


def pix_to_gray_array(pix):
    h, w = pix.height, pix.width
    if pix.stride != w:
        return np.frombuffer(pix.samples, dtype=np.uint8).reshape(h, pix.stride)[:, :w].copy()
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(h, w).copy()


def enhance_scan_array(gray, mode="sharpen", bleach=95.0, contrast=62.0, detail=55.0, zoom_factor=2.0):
    if mode == "original" or (bleach <= 0 and contrast <= 0):
        return gray

    h, w = gray.shape
    gray_f = gray.astype(np.float32)

    if bleach > 0:
        sw = max(32, w // 4)
        sh = max(32, h // 4)
        small = cv2.resize(gray, (sw, sh), interpolation=cv2.INTER_AREA)

        dk = max(5, min(25, int(round(7 * max(0.75, zoom_factor / 2.0)))))
        if dk % 2 == 0:
            dk += 1
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (dk, dk))
        dilated = cv2.dilate(small, kernel)
        bg_small = cv2.GaussianBlur(dilated, (dk * 2 + 1, dk * 2 + 1), 0)
        bg = cv2.resize(bg_small, (w, h), interpolation=cv2.INTER_LINEAR)

        bg_f = np.maximum(bg.astype(np.float32), 1.0)
        norm = np.clip((gray_f / bg_f) * 255.0, 0.0, 255.0)
        ratio = bleach / 100.0
        base = gray_f * (1.0 - ratio) + norm * ratio
    else:
        base = gray_f

    wp = 252.0 - (bleach / 100.0) * 44.0
    bp = 8.0 + (contrast / 100.0) * 92.0
    wp = max(bp + 12.0, wp)
    stretched = np.clip((base - bp) / (wp - bp) * 255.0, 0.0, 255.0)

    if mode == "brighten":
        out = stretched.astype(np.uint8)
    elif mode == "sharpen":
        blur = cv2.GaussianBlur(stretched, (0, 0), 1.0)
        amount = 0.25 + (contrast / 100.0) * 0.75
        out = np.clip(stretched + (stretched - blur) * amount, 0.0, 255.0).astype(np.uint8)
    elif mode == "bw":
        thresh = 105.0 + (detail / 100.0) * 115.0
        out = np.where(stretched < thresh, 0, 255).astype(np.uint8)
    else:
        out = stretched.astype(np.uint8)

    return out


def array_to_pgm_bytes(gray):
    h, w = gray.shape
    return f"P5\n{w} {h}\n255\n".encode("ascii") + gray.tobytes()


def resolve_output_folder(pdf_path, raw_output_folder):
    raw = raw_output_folder.strip()
    if not raw:
        return Path(pdf_path).parent
    p = Path(raw)
    return p if p.is_absolute() else Path(pdf_path).parent / p


def unique_output_path(folder, stem, suffix):
    candidate = folder / f"{stem}{suffix}.pdf"
    index = 2
    while candidate.exists():
        candidate = folder / f"{stem}{suffix}_{index}.pdf"
        index += 1
    return candidate


def page_center_clip(page, source_width_cm, source_height_cm, page_number):
    page_rect = page.rect
    target_w = source_width_cm * CM
    target_h = source_height_cm * CM
    tolerance = 0.05
    if page_rect.width + tolerance < target_w or page_rect.height + tolerance < target_h:
        actual_w = page_rect.width / CM
        actual_h = page_rect.height / CM
        raise PageSizeError(f"第 {page_number} 页尺寸不足（{actual_w:.4f} × {actual_h:.4f} cm）")
    cx = (page_rect.x0 + page_rect.x1) / 2
    cy = (page_rect.y0 + page_rect.y1) / 2
    clip = fitz.Rect(cx - target_w / 2, cy - target_h / 2, cx + target_w / 2, cy + target_h / 2)
    clip &= page_rect
    return clip


def apply_vector_rotation(output_doc, new_page, center_x_pt, center_y_pt, canvas_h_pt, angle_deg):
    norm_angle = angle_deg % 360.0
    if abs(norm_angle) < 1e-6 or abs(norm_angle - 360.0) < 1e-6:
        return
    pdf_cx = center_x_pt
    pdf_cy = canvas_h_pt - center_y_pt
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)
    tx = pdf_cx - pdf_cx * c - pdf_cy * s
    ty = pdf_cy + pdf_cx * s - pdf_cy * c

    new_page.clean_contents()
    contents = new_page.get_contents()
    if not contents:
        return
    xref = contents[0]
    old_stream = output_doc.xref_stream(xref)
    prefix = f"q {c:.8f} {-s:.8f} {s:.8f} {c:.8f} {tx:.6f} {ty:.6f} cm\n".encode("ascii")
    output_doc.update_stream(xref, prefix + old_stream + b"\nQ\n")


def process_pdf(pdf_path, settings, layout, progress_cb=None, stop_event=None):
    source_doc = None
    output_doc = None
    tmp_doc = None
    temp_path = None
    skipped_pages = []
    fallback_pages = []
    success_pages = 0

    pdf_path = Path(pdf_path)
    output_folder = resolve_output_folder(pdf_path, settings["output_folder"])
    output_folder.mkdir(parents=True, exist_ok=True)
    output_path = unique_output_path(output_folder, pdf_path.stem, settings["output_suffix"])
    temp_path = output_path.with_name(output_path.stem + ".__temporary__.pdf")

    try:
        source_doc = fitz.open(str(pdf_path))
        if source_doc.is_encrypted and not source_doc.authenticate(""):
            raise RuntimeError("PDF 已加密，需要先解除密码保护。")

        output_doc = fitz.open()
        crop_enabled = layout["crop_enabled"]
        has_source_dims = layout["has_source_dims"]
        angle_deg = layout["angle"]
        zoom_pct = layout["zoom_percent"]
        grayscale = layout["grayscale"]
        scan_enabled = layout["scan_enabled"]
        gs_zoom = layout["grayscale_zoom"]
        gs_matrix = fitz.Matrix(gs_zoom, gs_zoom) if grayscale else None

        if crop_enabled:
            fixed_canvas_w = layout["canvas_width"] * CM
            fixed_canvas_h = layout["canvas_height"] * CM
            if has_source_dims:
                fixed_dest_rect = fitz.Rect(
                    layout["x_cm"] * CM,
                    layout["y_cm"] * CM,
                    (layout["x_cm"] + layout["content_width"]) * CM,
                    (layout["y_cm"] + layout["content_height"]) * CM,
                )
                fixed_cx = layout["center_x_cm"] * CM
                fixed_cy = layout["center_y_cm"] * CM

        if grayscale:
            tmp_doc = fitz.open()

        total_pages = len(source_doc)

        for page_index in range(total_pages):
            if stop_event is not None and stop_event.is_set():
                raise UserStopped("已手动停止处理。")

            page_number = page_index + 1
            if progress_cb is not None:
                progress_cb(page_number, total_pages)

            source_page = source_doc.load_page(page_index)

            if crop_enabled:
                if has_source_dims:
                    try:
                        clip = page_center_clip(source_page, layout["source_width"], layout["source_height"], page_number)
                        canvas_w, canvas_h = fixed_canvas_w, fixed_canvas_h
                        dest_rect = fixed_dest_rect
                        cx_pt, cy_pt = fixed_cx, fixed_cy
                    except PageSizeError:
                        clip = source_page.rect
                        canvas_w, canvas_h, dest_rect, cx_pt, cy_pt = compute_canvas_geometry(clip, layout)
                        fallback_pages.append(page_number)
                else:
                    clip = source_page.rect
                    canvas_w, canvas_h, dest_rect, cx_pt, cy_pt = compute_canvas_geometry(clip, layout)
                    fallback_pages.append(page_number)
            else:
                clip = source_page.rect
                canvas_w, canvas_h, dest_rect, cx_pt, cy_pt = compute_uncropped_geometry(source_page.rect, layout)

            if grayscale:
                direct_gray = (not crop_enabled) and abs(angle_deg % 360.0) < 1e-6 and abs(zoom_pct - 100.0) < 1e-6
                if direct_gray:
                    pix = source_page.get_pixmap(matrix=gs_matrix, colorspace=fitz.csGRAY, alpha=False)
                else:
                    tmp_page = tmp_doc.new_page(width=canvas_w, height=canvas_h)
                    tmp_page.show_pdf_page(dest_rect, source_doc, page_index, clip=clip, keep_proportion=True, overlay=True)
                    apply_vector_rotation(tmp_doc, tmp_page, cx_pt, cy_pt, canvas_h, angle_deg)
                    pix = tmp_page.get_pixmap(matrix=gs_matrix, colorspace=fitz.csGRAY, alpha=False)
                    tmp_doc.delete_page(0)

                if scan_enabled:
                    gray = pix_to_gray_array(pix)
                    enhanced = enhance_scan_array(
                        gray,
                        mode=layout["scan_mode"],
                        bleach=layout["scan_bleach"],
                        contrast=layout["scan_contrast"],
                        detail=layout["scan_detail"],
                        zoom_factor=gs_zoom,
                    )
                    pix = fitz.Pixmap(fitz.csGRAY, pix.width, pix.height, enhanced.tobytes(), False)

                new_page = output_doc.new_page(width=canvas_w, height=canvas_h)
                new_page.insert_image(new_page.rect, pixmap=pix)
            else:
                new_page = output_doc.new_page(width=canvas_w, height=canvas_h)
                new_page.show_pdf_page(dest_rect, source_doc, page_index, clip=clip, keep_proportion=True, overlay=True)
                apply_vector_rotation(output_doc, new_page, cx_pt, cy_pt, canvas_h, angle_deg)

            success_pages += 1

        if success_pages == 0:
            raise RuntimeError("没有可导出的页面：所有页面都不符合尺寸要求，已全部跳过。")

        output_doc.save(str(temp_path), garbage=2, deflate=True)
        output_doc.close()
        output_doc = None

        if crop_enabled:
            check_doc = fitz.open(str(temp_path))
            try:
                for i, check_page in enumerate(check_doc):
                    rect = check_page.rect
                    if abs(rect.width - fixed_canvas_w) > 0.1 or abs(rect.height - fixed_canvas_h) > 0.1:
                        raise RuntimeError(
                            f"导出验证失败：第 {i + 1} 页尺寸为 {rect.width / CM:.4f} × {rect.height / CM:.4f} cm。"
                        )
            finally:
                check_doc.close()

        os.replace(temp_path, output_path)
        return output_path, success_pages, skipped_pages, fallback_pages

    except Exception:
        if temp_path and temp_path.exists():
            try:
                temp_path.unlink()
            except Exception:
                pass
        raise
    finally:
        for d in (tmp_doc, output_doc, source_doc):
            if d is not None:
                try:
                    d.close()
                except Exception:
                    pass


def generate_short_script_pages(total_pages, group_size):
    """生成短经拼版页码序列（3条/6页支持3的倍数，末尾余3页单面输出；4条/8页需8的倍数）。"""
    pattern = IMPOSITION_MODES[group_size]["pattern"]
    pages = []
    full_end = (total_pages // group_size) * group_size
    for base in range(0, full_end, group_size):
        pages.extend(str(base + p) for p in pattern)
    rem = total_pages - full_end
    if group_size == 6 and rem == 3:
        pages.extend(str(full_end + i) for i in (1, 2, 3))
    return ",".join(pages)


def impose_booklet_pdf(pdf_path, progress_cb=None):
    """将 PDF 拼版为骑马钉小册子（每张宽×2，高不变），要求总页数为 4 的倍数。"""
    src = Path(pdf_path)
    out_path = unique_file_path(src.parent / f"{src.stem}_booklet.pdf")
    doc = None
    new_doc = None
    try:
        doc = fitz.open(str(src))
        if doc.is_encrypted and not doc.authenticate(""):
            raise RuntimeError("PDF 已加密，需要先解除密码保护。")

        num_pages = len(doc)
        if num_pages == 0:
            raise RuntimeError("PDF 没有页面。")
        if num_pages % 4 != 0:
            need = 4 - (num_pages % 4)
            target = num_pages + need
            raise ValueError(
                f"ཤོག་གྲངས་ 4 ཡི་ལྡབ་གྲངས་མིན་འདུག། དགོས་པའི་ཤོག་སྟོང་། {need} ཤོག\n"
                f"总页数为 {num_pages} 页，不是 4 的倍数（还差 {need} 页空白页才能达到 {target} 页）。"
            )

        new_doc = fitz.open()
        total_sides = num_pages // 2
        for i in range(total_sides):
            if progress_cb is not None:
                progress_cb(i + 1, total_sides)

            if i % 2 == 0:
                left_idx = num_pages - 1 - i
                right_idx = i
            else:
                left_idx = i
                right_idx = num_pages - 1 - i

            left_rect = doc[left_idx].rect
            right_rect = doc[right_idx].rect
            half_w = max(left_rect.width, right_rect.width)
            page_h = max(left_rect.height, right_rect.height)

            new_page = new_doc.new_page(width=half_w * 2, height=page_h)
            new_page.show_pdf_page(fitz.Rect(0, 0, half_w, page_h), doc, left_idx, keep_proportion=True)
            new_page.show_pdf_page(fitz.Rect(half_w, 0, half_w * 2, page_h), doc, right_idx, keep_proportion=True)

        new_doc.save(str(out_path), garbage=2, deflate=True)
        return out_path, num_pages, total_sides
    finally:
        if new_doc is not None:
            try:
                new_doc.close()
            except Exception:
                pass
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass


def read_text_with_fallback(file_path):
    """按常见编码顺序读取 TXT 文件内容。"""
    last_error = None
    for enc in TXT_ENCODINGS:
        try:
            with open(file_path, "r", encoding=enc) as f:
                return f.read(), enc
        except UnicodeDecodeError as exc:
            last_error = exc
    raise RuntimeError(f"无法识别文件编码（已尝试 {', '.join(TXT_ENCODINGS)}）：{last_error}")


# ============================================================
# 扫描全能王式实时预览窗口
# ============================================================

class ScanPreviewWindow(tk.Toplevel):
    """扫描全能王式实时调图与对比预览窗口（Apple 风格敦煌藏红主题）。"""

    def __init__(self, parent_tool, pdf_path, layout):
        super().__init__(parent_tool.root)
        self.parent_tool = parent_tool
        self.pdf_path = pdf_path
        self.layout = layout
        self.title(f"实时对比预览调节 — {Path(pdf_path).name}")
        self.geometry("1060x720")
        self.minsize(820, 560)
        self.configure(bg=THEME["bg_app"])
        self.transient(parent_tool.root)

        self.doc = fitz.open(str(pdf_path))
        self.total_pages = len(self.doc)
        self.page_index = 0
        self.raw_gray = None
        self.display_zoom = 1.0
        self._render_job = None
        self._photo_orig = None
        self._photo_out = None

        self.view_zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self._drag_last = None
        self._cache_key = None
        self._cached_enhanced = None

        self.mode_var = tk.StringVar(value=layout["scan_mode"])
        self.bleach_var = tk.DoubleVar(value=layout["scan_bleach"])
        self.contrast_var = tk.DoubleVar(value=layout["scan_contrast"])
        self.detail_var = tk.DoubleVar(value=layout["scan_detail"])
        self.compare_var = tk.BooleanVar(value=True)

        self._build_ui()
        self._load_page(0)
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _build_ui(self):
        root_f = tk.Frame(self, bg=THEME["bg_app"], padx=18, pady=16)
        root_f.pack(fill="both", expand=True)

        # 顶部控制栏
        top = tk.Frame(root_f, bg=THEME["bg_app"])
        top.pack(fill="x", pady=(0, 12))
        BigButton(top, text="‹ སྔོན་མ། 上一页", padx=12, pady=6, bg=THEME["bg_app"], command=lambda: self._load_page(self.page_index - 1)).pack(side="left")
        self.page_label = tk.Label(top, text="", bg=THEME["bg_app"], fg=THEME["ink_primary"], font=(NUM_FONT, 11, "bold"))
        self.page_label.pack(side="left", padx=14)
        BigButton(top, text="རྗེས་མ། 下一页 ›", padx=12, pady=6, bg=THEME["bg_app"], command=lambda: self._load_page(self.page_index + 1)).pack(side="left")

        BigButton(top, text="－", padx=10, pady=6, bg=THEME["bg_app"], command=lambda: self._zoom_by(1 / 1.25)).pack(side="left", padx=(18, 4))
        self.zoom_label = tk.Label(top, text="100%", width=6, anchor="center", bg=THEME["bg_app"], fg=THEME["crimson"], font=(NUM_FONT, 11, "bold"))
        self.zoom_label.pack(side="left")
        BigButton(top, text="＋", padx=10, pady=6, bg=THEME["bg_app"], command=lambda: self._zoom_by(1.25)).pack(side="left", padx=(4, 6))
        BigButton(top, text="འཚམ་སྒྲིག 适应", padx=12, pady=6, bg=THEME["bg_app"], command=self._reset_view).pack(side="left")

        tk.Checkbutton(
            top, text="མཉམ་བསྡུར། 并排对比", variable=self.compare_var, command=self._render_preview,
            bg=THEME["bg_app"], fg=THEME["ink_primary"], selectcolor=THEME["bg_card"],
            activebackground=THEME["bg_app"], activeforeground=THEME["ink_primary"],
            font=(UI_FONT, 10), bd=0, highlightthickness=0,
        ).pack(side="right")

        # 图像预览区
        self.view_frame = tk.Frame(root_f, bg=THEME["bg_app"])
        self.view_frame.pack(fill="both", expand=True)

        self.orig_box = Card(self.view_frame, title="མ་དཔེ། 原图（灰度）", padx=8, pady=8)
        self.orig_canvas = tk.Canvas(self.orig_box.inner, bg=THEME["bg_subtle"], highlightthickness=0, cursor="fleur")
        self.orig_canvas.pack(fill="both", expand=True)

        self.out_box = Card(self.view_frame, title="བཅོས་རྗེས། 处理后（实时）", padx=8, pady=8)
        self.out_canvas = tk.Canvas(self.out_box.inner, bg=THEME["bg_subtle"], highlightthickness=0, cursor="fleur")
        self.out_canvas.pack(fill="both", expand=True)

        for cv in (self.orig_canvas, self.out_canvas):
            cv.bind("<Configure>", lambda _e: self._schedule_render(80))
            cv.bind("<MouseWheel>", self._on_wheel)
            cv.bind("<Button-4>", lambda _e: self._zoom_by(1.15))
            cv.bind("<Button-5>", lambda _e: self._zoom_by(1 / 1.15))
            cv.bind("<ButtonPress-1>", self._on_drag_start)
            cv.bind("<B1-Motion>", self._on_drag_move)
            cv.bind("<ButtonRelease-1>", self._on_drag_end)

        # 下方控制卡片
        ctrl_card = Card(root_f, padx=16, pady=12)
        ctrl_card.pack(fill="x", pady=(12, 0))

        preset_row = tk.Frame(ctrl_card.inner, bg=THEME["bg_card"])
        preset_row.pack(fill="x", pady=(0, 8))
        tk.Label(preset_row, text="ཚོན་མདོག 滤镜", bg=THEME["bg_card"], fg=THEME["ink_secondary"], font=(UI_FONT, 10)).pack(side="left", padx=(0, 10))
        self.preset_btns = {}
        for key, (label, _cfg) in SCAN_PRESETS.items():
            btn = BigButton(
                preset_row, text=label,
                variant="selected" if self.mode_var.get() == key else "normal",
                padx=16, pady=6, radius=7, bg=THEME["bg_card"],
                command=lambda k=key: self._apply_preset(k),
            )
            btn.pack(side="left", padx=(0, 8))
            self.preset_btns[key] = btn

        sliders = tk.Frame(ctrl_card.inner, bg=THEME["bg_card"])
        sliders.pack(fill="x")
        self.bleach_lbl = self._add_slider(sliders, "去底强度", self.bleach_var, "越右纸底越白净")
        self.contrast_lbl = self._add_slider(sliders, "文字对比", self.contrast_var, "越右墨字越浓黑")
        self.detail_lbl = self._add_slider(sliders, "黑白粗细", self.detail_var, "仅“纯黑白”生效")

        bottom = tk.Frame(root_f, bg=THEME["bg_app"])
        bottom.pack(fill="x", pady=(14, 0))
        BigButton(bottom, text="དོར་བ། 取消", padx=20, pady=8, bg=THEME["bg_app"], command=self._on_close).pack(side="right")
        BigButton(bottom, text="སྤྱོད་པ། 应用到批量导出 ✓", variant="primary", padx=24, pady=8, bg=THEME["bg_app"], command=self._apply_and_close).pack(side="right", padx=(0, 10))

    def _add_slider(self, parent, title, var, hint):
        row = tk.Frame(parent, bg=THEME["bg_card"])
        row.pack(fill="x", pady=4)
        tk.Label(row, text=title, width=9, anchor="w", bg=THEME["bg_card"], fg=THEME["ink_primary"], font=(UI_FONT, 10)).pack(side="left")

        num_wrap = tk.Frame(row, bg=THEME["bg_card"])
        num_wrap.pack(side="left", padx=(0, 10))
        val_lbl = tk.Label(num_wrap, text=f"{int(round(var.get()))}", width=4, bg=THEME["bg_card"], fg=THEME["crimson"], font=(NUM_FONT, 11, "bold"))
        val_lbl.pack()
        tk.Frame(num_wrap, bg=THEME["crimson_line"], height=1).pack(fill="x")

        slider = ThinSlider(row, from_=0, to=100, variable=var, bg=THEME["bg_card"], command=lambda raw, l=val_lbl: self._on_slider(l, raw))
        slider.pack(side="left", fill="x", expand=True, padx=(0, 14))
        tk.Label(row, text=hint, bg=THEME["bg_card"], fg=THEME["ink_secondary"], font=(UI_FONT, 9), width=16, anchor="e").pack(side="left")
        return val_lbl

    def _on_slider(self, val_lbl, raw):
        val_lbl.configure(text=f"{int(round(float(raw)))}")
        self._schedule_render(40)

    def _zoom_by(self, factor):
        new_zoom = max(1.0, min(8.0, self.view_zoom * factor))
        if abs(new_zoom - self.view_zoom) < 1e-4:
            return
        ratio = new_zoom / self.view_zoom
        self.view_zoom = new_zoom
        self.pan_x *= ratio
        self.pan_y *= ratio
        if self.view_zoom <= 1.001:
            self.pan_x = 0.0
            self.pan_y = 0.0
        self.zoom_label.configure(text=f"{int(round(self.view_zoom * 100))}%")
        self._draw_only()

    def _reset_view(self):
        self.view_zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.zoom_label.configure(text="100%")
        self._draw_only()

    def _on_wheel(self, event):
        if event.delta == 0:
            return
        factor = 1.15 if event.delta > 0 else (1 / 1.15)
        self._zoom_by(factor)

    def _on_drag_start(self, event):
        self._drag_last = (event.x, event.y)

    def _on_drag_move(self, event):
        if self._drag_last is None or self.view_zoom <= 1.001:
            return
        dx = event.x - self._drag_last[0]
        dy = event.y - self._drag_last[1]
        self._drag_last = (event.x, event.y)
        self.pan_x += dx
        self.pan_y += dy
        self._draw_only()

    def _on_drag_end(self, _event):
        self._drag_last = None

    def _apply_preset(self, mode_key):
        _label, cfg = SCAN_PRESETS[mode_key]
        self.mode_var.set(cfg["scan_mode"])
        self.bleach_var.set(cfg["scan_bleach"])
        self.contrast_var.set(cfg["scan_contrast"])
        self.detail_var.set(cfg["scan_detail"])
        self.bleach_lbl.configure(text=str(int(cfg["scan_bleach"])))
        self.contrast_lbl.configure(text=str(int(cfg["scan_contrast"])))
        self.detail_lbl.configure(text=str(int(cfg["scan_detail"])))
        for k, b in self.preset_btns.items():
            b.set_variant("selected" if k == mode_key else "normal")
        self._schedule_render(20)

    def _load_page(self, idx):
        if idx < 0 or idx >= self.total_pages:
            return
        self.page_index = idx
        self.page_label.configure(text=f"第 {idx + 1} / {self.total_pages} 页")
        self._cache_key = None
        self._cached_enhanced = None

        page = self.doc.load_page(idx)
        if self.layout["crop_enabled"]:
            if self.layout["has_source_dims"]:
                try:
                    clip = page_center_clip(page, self.layout["source_width"], self.layout["source_height"], idx + 1)
                    canvas_w = self.layout["canvas_width"] * CM
                    canvas_h = self.layout["canvas_height"] * CM
                    dest_rect = fitz.Rect(
                        self.layout["x_cm"] * CM,
                        self.layout["y_cm"] * CM,
                        (self.layout["x_cm"] + self.layout["content_width"]) * CM,
                        (self.layout["y_cm"] + self.layout["content_height"]) * CM,
                    )
                    cx_pt = self.layout["center_x_cm"] * CM
                    cy_pt = self.layout["center_y_cm"] * CM
                except PageSizeError:
                    clip = page.rect
                    canvas_w, canvas_h, dest_rect, cx_pt, cy_pt = compute_canvas_geometry(clip, self.layout)
            else:
                clip = page.rect
                canvas_w, canvas_h, dest_rect, cx_pt, cy_pt = compute_canvas_geometry(clip, self.layout)
        else:
            clip = page.rect
            canvas_w, canvas_h, dest_rect, cx_pt, cy_pt = compute_uncropped_geometry(page.rect, self.layout)

        self.display_zoom = max(1.0, min(2.5, 2200.0 / max(canvas_w, canvas_h)))

        tmp_doc = fitz.open()
        try:
            tmp_page = tmp_doc.new_page(width=canvas_w, height=canvas_h)
            tmp_page.show_pdf_page(dest_rect, self.doc, idx, clip=clip, keep_proportion=True, overlay=True)
            apply_vector_rotation(tmp_doc, tmp_page, cx_pt, cy_pt, canvas_h, self.layout["angle"])
            pix = tmp_page.get_pixmap(matrix=fitz.Matrix(self.display_zoom, self.display_zoom), colorspace=fitz.csGRAY, alpha=False)
            self.raw_gray = pix_to_gray_array(pix)
        finally:
            tmp_doc.close()

        self._render_preview()

    def _schedule_render(self, delay_ms=40):
        if self._render_job is not None:
            self.after_cancel(self._render_job)
        self._render_job = self.after(delay_ms, self._render_preview)

    def _draw_synced(self, arr, canvas):
        cw, ch = max(100, canvas.winfo_width()), max(80, canvas.winfo_height())
        h, w = arr.shape
        fit_k = min(cw / w, ch / h)
        k = fit_k * self.view_zoom
        disp_w, disp_h = w * k, h * k

        max_pan_x = max(0.0, (disp_w - cw) / 2.0)
        max_pan_y = max(0.0, (disp_h - ch) / 2.0)
        self.pan_x = max(-max_pan_x, min(max_pan_x, self.pan_x))
        self.pan_y = max(-max_pan_y, min(max_pan_y, self.pan_y))

        ix0 = cw / 2.0 + self.pan_x - disp_w / 2.0
        iy0 = ch / 2.0 + self.pan_y - disp_h / 2.0
        vx0, vy0 = max(0.0, ix0), max(0.0, iy0)
        vx1, vy1 = min(float(cw), ix0 + disp_w), min(float(ch), iy0 + disp_h)

        sx0 = max(0, int(math.floor((vx0 - ix0) / k)))
        sy0 = max(0, int(math.floor((vy0 - iy0) / k)))
        sx1 = min(w, int(math.ceil((vx1 - ix0) / k)))
        sy1 = min(h, int(math.ceil((vy1 - iy0) / k)))
        if sx1 <= sx0 or sy1 <= sy0:
            return None

        sub = arr[sy0:sy1, sx0:sx1]
        nw = max(1, int(round((sx1 - sx0) * k)))
        nh = max(1, int(round((sy1 - sy0) * k)))
        resized = cv2.resize(sub, (nw, nh), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_LINEAR)
        photo = tk.PhotoImage(data=array_to_pgm_bytes(resized))
        canvas.delete("all")
        canvas.create_image(ix0 + sx0 * k, iy0 + sy0 * k, image=photo, anchor="nw")
        return photo

    def _get_enhanced(self):
        key = (
            self.page_index,
            self.mode_var.get(),
            int(round(self.bleach_var.get())),
            int(round(self.contrast_var.get())),
            int(round(self.detail_var.get())),
        )
        if key != self._cache_key or self._cached_enhanced is None:
            self._cached_enhanced = enhance_scan_array(
                self.raw_gray,
                mode=key[1],
                bleach=float(key[2]),
                contrast=float(key[3]),
                detail=float(key[4]),
                zoom_factor=self.display_zoom,
            )
            self._cache_key = key
        return self._cached_enhanced

    def _draw_only(self):
        if self.raw_gray is None:
            return
        enhanced = self._get_enhanced()
        if self.compare_var.get():
            self._photo_orig = self._draw_synced(self.raw_gray, self.orig_canvas)
        self._photo_out = self._draw_synced(enhanced, self.out_canvas)

    def _render_preview(self):
        self._render_job = None
        if self.raw_gray is None:
            return
        if self.compare_var.get():
            self.orig_box.pack(side="left", fill="both", expand=True, padx=(0, 6))
            self.out_box.pack(side="left", fill="both", expand=True, padx=(6, 0))
        else:
            self.orig_box.pack_forget()
            self.out_box.pack(side="left", fill="both", expand=True)
        self.update_idletasks()
        self._draw_only()

    def _apply_and_close(self):
        self.parent_tool.apply_scan_settings(
            mode=self.mode_var.get(),
            bleach=int(round(self.bleach_var.get())),
            contrast=int(round(self.contrast_var.get())),
            detail=int(round(self.detail_var.get())),
        )
        self._on_close()

    def _on_close(self):
        if self._render_job is not None:
            self.after_cancel(self._render_job)
        try:
            self.doc.close()
        except Exception:
            pass
        self.destroy()


# ============================================================
# 主程序（多标签页整合工作台）
# ============================================================

class PDFTool:
    def __init__(self, root):
        self.root = root
        self.root.title("མཁན་བྷོ་ཊ་དཔེ་སྒྲིག་ཡོ་བྱད་གསེར་གྱི་རྡེའུ།")
        self.root.geometry("1020x980")
        self.root.minsize(860, 720)
        self.root.configure(bg=THEME["bg_app"])

        # 按当前系统自动匹配已安装字体（macOS / Windows / Linux）
        resolve_system_fonts(self.root)

        # 定制 ttk 进度条与滚动条为敦煌色系
        self._setup_ttk_styles()

        # Tab 1 状态
        self.settings = load_settings()
        self.vars = {}
        self.pdf_files = []
        self.is_processing = False
        self._stop_event = threading.Event()
        self._save_job = None
        self._preview_job = None
        self._last_canvas_width = None
        self._sync_flags = {}
        self._last_output_folders = []

        self.crop_enabled_var = tk.BooleanVar(value=bool(self.settings.get("crop_enabled", True)))
        self.fit_rotated_var = tk.BooleanVar(value=bool(self.settings.get("fit_rotated", True)))
        self.grayscale_var = tk.BooleanVar(value=bool(self.settings.get("grayscale", False)))
        self.scan_enabled_var = tk.BooleanVar(value=bool(self.settings.get("scan_enabled", False)))
        self.scan_mode_var = tk.StringVar(value=str(self.settings.get("scan_mode", "sharpen")))

        self.angle_slider_var = tk.DoubleVar(value=0.0)
        self.zoom_slider_var = tk.DoubleVar(value=100.0)
        self.gs_zoom_slider_var = tk.DoubleVar(value=2.0)
        self.bleach_slider_var = tk.DoubleVar(value=95.0)
        self.contrast_slider_var = tk.DoubleVar(value=62.0)
        self.detail_slider_var = tk.DoubleVar(value=55.0)

        # Tab 2 状态（短经拼版页码）
        self.pe_mode_var = tk.IntVar(value=6)
        self.pe_total_var = tk.StringVar(value="")
        self.pe_pdf_name_var = tk.StringVar(value="未选择 PDF（也可直接输入总页数）")

        # Tab 3 状态（小册子拼版）
        self.booklet_files = []
        self.booklet_processing = False
        self.booklet_last_folders = []

        # Tab 4 状态（TXT 合并）
        self.txt_files = []
        self.txt_processing = False
        self.txt_last_folder = ""

        # 多标签容器
        self.active_tab = "crop"
        self.tab_buttons = {}
        self.tab_frames = {}

        self._build_shell()
        self._build_tab_crop(self.tab_frames["crop"])
        self._build_tab_pe(self.tab_frames["pe"])
        self._build_tab_booklet(self.tab_frames["booklet"])
        self._build_tab_txt(self.tab_frames["txt"])

        self._sync_slider("rotate_angle", self.angle_slider_var, -180, 180)
        self._sync_slider("zoom_percent", self.zoom_slider_var, 10, 300)
        self._sync_slider("grayscale_zoom", self.gs_zoom_slider_var, 1.0, 8.5)
        self._sync_slider("scan_bleach", self.bleach_slider_var, 0, 100)
        self._sync_slider("scan_contrast", self.contrast_slider_var, 0, 100)
        self._sync_slider("scan_detail", self.detail_slider_var, 0, 100)

        self.switch_tab("crop")
        self.bind_shortcuts()
        self.update_preview()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)

    def _setup_ttk_styles(self):
        style = ttk.Style()
        if sys.platform == "darwin":
            try:
                style.theme_use("aqua")
            except Exception:
                pass
            # macOS aqua 使用原生样式，避免自定义未注册布局引发 TclError
            self._progressbar_style = "Horizontal.TProgressbar"
            self._scrollbar_style = "Vertical.TScrollbar"
            return

        for theme_name in ("vista", "clam"):
            try:
                style.theme_use(theme_name)
                break
            except Exception:
                continue
        self._progressbar_style = "Dunhuang.Horizontal.TProgressbar"
        self._scrollbar_style = "Dunhuang.Vertical.TScrollbar"
        style.configure(
            self._progressbar_style,
            troughcolor=THEME["crimson_track"],
            background=THEME["crimson"],
            bordercolor=THEME["border_soft"],
            lightcolor=THEME["crimson"],
            darkcolor=THEME["crimson"],
            thickness=6,
        )
        style.configure(
            self._scrollbar_style,
            troughcolor=THEME["bg_app"],
            background=THEME["border_mid"],
            bordercolor=THEME["bg_app"],
            arrowcolor=THEME["ink_secondary"],
            width=10,
        )

    def _build_shell(self):
        # 顶部固定圆角按钮标签切换栏
        tab_bar_outer = tk.Frame(
            self.root,
            bg=THEME["bg_card"],
            highlightbackground=THEME["border_soft"],
            highlightthickness=1,
            bd=0,
        )
        tab_bar_outer.pack(fill="x", padx=18, pady=(14, 6))

        tab_bar = tk.Frame(tab_bar_outer, bg=THEME["bg_card"], padx=10, pady=8)
        tab_bar.pack(fill="x")

        tabs = [
            ("crop",     "དཔེ་སྒྲིག · 裁剪与扫描"),
            ("pe",       "དཔེ་ཐུང་ · 短经拼版页码"),
            ("booklet",  "དེབ་ཚགས། · 小册子拼版"),
            ("txt",      "ཡིག་ཆ་སྒྲིལ། · TXT 合并"),
        ]
        for key, label in tabs:
            btn = BigButton(
                tab_bar,
                text=label,
                variant="selected" if key == self.active_tab else "normal",
                padx=12,
                pady=7,
                radius=8,
                font=(UI_FONT, 10, "bold"),
                bg=THEME["bg_card"],
                command=lambda k=key: self.switch_tab(k),
            )
            btn.pack(side="left", expand=True, fill="x", padx=3)
            self.tab_buttons[key] = btn

        self.tab_container = tk.Frame(self.root, bg=THEME["bg_app"])
        self.tab_container.pack(fill="both", expand=True)

        for key, _label in tabs:
            self.tab_frames[key] = tk.Frame(self.tab_container, bg=THEME["bg_app"])

    def switch_tab(self, tab_key):
        prev = self.active_tab
        if tab_key == prev and self.tab_frames[tab_key].winfo_manager() == "pack":
            return
        self.active_tab = tab_key
        if prev in self.tab_frames and prev != tab_key:
            self.tab_frames[prev].pack_forget()
            self.tab_buttons[prev].set_variant("normal")
        self.tab_frames[tab_key].pack(fill="both", expand=True)
        self.tab_buttons[tab_key].set_variant("selected")

    # ============================================================
    # Tab 1: དཔེ་སྒྲིག · 裁剪与扫描（完整保留 TB.py 全部功能）
    # ============================================================

    def _build_tab_crop(self, parent):
        outer = tk.Frame(parent, bg=THEME["bg_app"])
        outer.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(outer, bg=THEME["bg_app"], highlightthickness=0, bd=0)
        scrollbar = ttk.Scrollbar(outer, orient="vertical", command=self.canvas.yview, style=self._scrollbar_style)
        self.canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)

        self.main = tk.Frame(self.canvas, bg=THEME["bg_app"], padx=22, pady=18)
        self.window_id = self.canvas.create_window((0, 0), window=self.main, anchor="nw")
        self.main.bind("<Configure>", self.on_frame_configure)
        self.canvas.bind("<Configure>", self.on_canvas_configure)
        self.canvas.bind_all("<MouseWheel>", self.on_mousewheel)
        self.canvas.bind_all("<Button-4>", self._on_linux_scroll_up)
        self.canvas.bind_all("<Button-5>", self._on_linux_scroll_down)

        # 顶部标题区（Apple 简洁排版）
        header = tk.Frame(self.main, bg=THEME["bg_app"])
        header.pack(fill="x", pady=(0, 12))
        title_col = tk.Frame(header, bg=THEME["bg_app"])
        title_col.pack(side="left", fill="x", expand=True)
        tk.Label(
            title_col,
            text="མཁན་བྷོ་ཊ་དཔེ་སྒྲིག་ཡོ་བྱད་གསེར་གྱི་རྡེའུ།\nPDF 裁剪 · 旋转 · 缩放 · 古籍去底",
            bg=THEME["bg_app"],
            fg=THEME["ink_primary"],
            font=(UI_FONT, 17, "bold"),
            justify="left",
        ).pack(anchor="w")
        tk.Label(
            title_col,
            text="འགྲོ་ལ་ཕན་ཕྱིར་སངས་རྒྱས་འགྲུབ་པར་ཤོག ། ·  ⌘/Ctrl+O 添加，⌘/Ctrl+Enter 开始",
            bg=THEME["bg_app"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 10),
        ).pack(anchor="w", pady=(3, 0))
        BigButton(header, text="སོར་འཇོག 恢复默认", padx=14, pady=7, radius=8, bg=THEME["bg_app"], command=self.reset_defaults).pack(side="right", anchor="center")

        # 一、文件队列
        file_card = Card(self.main, title="༡ ཡིག་ཆ་ལྟར་སྒྲིག · 一、PDF 文件队列")
        file_card.pack(fill="x", pady=6)
        file_btn_row = tk.Frame(file_card.inner, bg=THEME["bg_card"])
        file_btn_row.pack(fill="x")
        BigButton(file_btn_row, text="＋ ཁ་སྣོན། 添加 PDF", variant="accent", padx=14, pady=7, radius=7, bg=THEME["bg_card"], command=self.choose_files).pack(side="left")
        BigButton(file_btn_row, text="སུབ་པ། 移除选中", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=self.remove_selected_files).pack(side="left", padx=(8, 0))
        BigButton(file_btn_row, text="↑ ཡར་འདྲེན། 上移", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=lambda: self.move_selected(-1)).pack(side="left", padx=(8, 0))
        BigButton(file_btn_row, text="↓ མར་འདྲེན། 下移", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=lambda: self.move_selected(1)).pack(side="left", padx=(8, 0))
        BigButton(file_btn_row, text="གཙང་སེལ། 清空", variant="danger", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=self.clear_files).pack(side="left", padx=(8, 0))
        self.file_label = tk.Label(file_btn_row, text="ཡིག་ཆ་བདམས་མེད། 尚未选择文件", bg=THEME["bg_card"], fg=THEME["ink_secondary"], font=(UI_FONT, 10))
        self.file_label.pack(side="right")

        list_wrap = tk.Frame(file_card.inner, bg=THEME["bg_card"])
        list_wrap.pack(fill="x", pady=(10, 0))
        self.file_listbox = tk.Listbox(
            list_wrap, height=4, selectmode="extended", activestyle="none",
            bg=THEME["bg_subtle"], fg=THEME["ink_primary"],
            selectbackground=THEME["crimson_soft"], selectforeground=THEME["crimson"],
            highlightthickness=1, highlightbackground=THEME["border_soft"],
            relief="flat", bd=0, font=(UI_FONT, 10),
        )
        lb_scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.file_listbox.yview, style=self._scrollbar_style)
        self.file_listbox.configure(yscrollcommand=lb_scroll.set)
        self.file_listbox.pack(side="left", fill="x", expand=True)
        lb_scroll.pack(side="right", fill="y")
        self.file_listbox.bind("<Delete>", lambda _e: self.remove_selected_files())
        self.file_listbox.bind("<BackSpace>", lambda _e: self.remove_selected_files())

        # 裁剪开关
        crop_toggle_frame = tk.Frame(self.main, bg=THEME["bg_app"])
        crop_toggle_frame.pack(fill="x", pady=(10, 2))
        tk.Checkbutton(
            crop_toggle_frame,
            text="དཔེ་ཆའི་ཆེ་ཆུང་ངེས་ཅན་བཟོ་བ། 启用中心裁剪与统一画布排版（留空/不勾选 = 保持原页）",
            variable=self.crop_enabled_var,
            command=self.on_setting_change,
            bg=THEME["bg_app"], fg=THEME["ink_primary"],
            selectcolor=THEME["bg_card"],
            activebackground=THEME["bg_app"], activeforeground=THEME["ink_primary"],
            font=(UI_FONT, 10), bd=0, highlightthickness=0,
        ).pack(side="left")

        # 二、三 尺寸
        dims_row = tk.Frame(self.main, bg=THEME["bg_app"])
        dims_row.pack(fill="x", pady=5)

        source_card = Card(dims_row, title="༢ དཔེ་ཆའི་ཞིང་ཁམས་གང་ཡིན་པ། · 二、裁剪尺寸（cm）")
        source_card.pack(side="left", fill="both", expand=True, padx=(0, 7))
        self.add_entry_row(source_card.inner, [("source_width", "དཀྱུས། 裁剪宽度"), ("source_height", "དཔང་། 裁剪高度")])
        s_btns = tk.Frame(source_card.inner, bg=THEME["bg_card"])
        s_btns.pack(fill="x", pady=(12, 0))
        BigButton(s_btns, text="གཡས་གཡོན་བརྗེ། ⇄", padx=12, pady=6, radius=7, bg=THEME["bg_card"], command=self.swap_source).pack(side="left", fill="x", expand=True, padx=(0, 5))
        BigButton(s_btns, text="དོར་བ། 清空", padx=12, pady=6, radius=7, bg=THEME["bg_card"], command=self.clear_crop_dims).pack(side="left", fill="x", expand=True, padx=(5, 0))

        canvas_card = Card(dims_row, title="༣ དཔེ་ཆའི་ཞིང་ཁམས་གང་དགོས་པ། · 三、最终画布尺寸（cm）")
        canvas_card.pack(side="left", fill="both", expand=True, padx=(7, 0))
        self.add_entry_row(canvas_card.inner, [("canvas_width", "ཤོག་བུའི་དཀྱུས། 画布宽度"), ("canvas_height", "ཤོག་བུའི་དཔང་། 画布高度")])
        c_btns = tk.Frame(canvas_card.inner, bg=THEME["bg_card"])
        c_btns.pack(fill="x", pady=(12, 0))
        BigButton(c_btns, text="གཡས་གཡོན་བརྗེ། ⇄", padx=12, pady=6, radius=7, bg=THEME["bg_card"], command=self.swap_canvas).pack(side="left", fill="x", expand=True, padx=(0, 5))
        BigButton(c_btns, text="གོང་དང་གཅིག་མཚུངས། 同步", variant="accent", padx=12, pady=6, radius=7, bg=THEME["bg_card"], command=self.sync_canvas_to_source).pack(side="left", fill="x", expand=True, padx=(5, 0))

        # 四、旋转
        rot_card = Card(self.main, title="༤ དཀྲོང་སློང་བ། · 四、任意角度旋转（正=顺时针，负=逆时针）")
        rot_card.pack(fill="x", pady=6)
        self._add_slider_row(rot_card.inner, "ཟུར། 角度°", "rotate_angle", self.angle_slider_var, -180, 180, 1, "སོར་འཇོག 归零", lambda: self.set_var_num("rotate_angle", 0))
        rot_btns = tk.Frame(rot_card.inner, bg=THEME["bg_card"])
        rot_btns.pack(fill="x", pady=(10, 0))
        for label, delta, is_abs in [
            ("-90°", -90, True), ("-1°", -1, False), ("-0.5°", -0.5, False),
            ("+0.5°", 0.5, False), ("+1°", 1, False), ("+90°", 90, True), ("180°", 180, True),
        ]:
            cmd = (lambda v=delta: self.set_var_num("rotate_angle", v)) if is_abs else (lambda d=delta: self.nudge_var("rotate_angle", d))
            BigButton(rot_btns, text=label, padx=8, pady=6, radius=7, bg=THEME["bg_card"], command=cmd).pack(side="left", expand=True, fill="x", padx=3)
        tk.Checkbutton(
            rot_card.inner, text="སྐོར་རྗེས་རང་འགུལ་སྦྱོར་བ། 按旋转后外接框自动贴合",
            variable=self.fit_rotated_var, command=self.on_setting_change,
            bg=THEME["bg_card"], fg=THEME["ink_secondary"],
            selectcolor=THEME["bg_card"], activebackground=THEME["bg_card"],
            font=(UI_FONT, 10), bd=0, highlightthickness=0,
        ).pack(anchor="w", pady=(8, 0))

        # 五、等比缩放
        zoom_card = Card(self.main, title="༥ ཆ་སྙོམས་ཆེ་ཆུང་། · 五、等比缩小 / 放大（100% = 自动贴合）")
        zoom_card.pack(fill="x", pady=6)
        self._add_slider_row(zoom_card.inner, "ཚད། 倍率%", "zoom_percent", self.zoom_slider_var, 10, 300, 1, "100%", lambda: self.set_var_num("zoom_percent", 100))
        zoom_btns = tk.Frame(zoom_card.inner, bg=THEME["bg_card"])
        zoom_btns.pack(fill="x", pady=(10, 0))
        for label, val, is_abs in [
            ("50%", 50, True), ("-10%", -10, False), ("-5%", -5, False), ("-1%", -1, False),
            ("+1%", 1, False), ("+5%", 5, False), ("+10%", 10, False), ("150%", 150, True), ("200%", 200, True),
        ]:
            cmd = (lambda v=val: self.set_var_num("zoom_percent", max(1, v))) if is_abs else (lambda d=val: self.nudge_var("zoom_percent", d, min_val=1))
            BigButton(zoom_btns, text=label, padx=6, pady=6, radius=7, bg=THEME["bg_card"], command=cmd).pack(side="left", expand=True, fill="x", padx=3)

        # 六、留白
        margin_card = Card(self.main, title="༦ མཐའ་བཞི། · 六、四边最小留白（cm）")
        margin_card.pack(fill="x", pady=6)
        self.add_entry_row(margin_card.inner, [("left", "གཡོན། 左留白"), ("right", "གཡས། 右留白"), ("top", "སྟེང་། 上留白"), ("bottom", "འོག ། 下留白")])
        m_btns = tk.Frame(margin_card.inner, bg=THEME["bg_card"])
        m_btns.pack(fill="x", pady=(12, 0))
        BigButton(m_btns, text="དོར་བ། 归零", padx=14, pady=6, radius=7, bg=THEME["bg_card"], command=self.clear_margins).pack(side="left", padx=(0, 8))
        BigButton(m_btns, text="ཆ་སྙོམས། 对称留白", padx=14, pady=6, radius=7, bg=THEME["bg_card"], command=self.mirror_margins).pack(side="left")

        # 七、扫描去底增强
        scan_card = Card(self.main, title="༧ དཀར་ནག་དཔེ་ཆ། · 七、去底增强")
        scan_card.pack(fill="x", pady=6)

        scan_top = tk.Frame(scan_card.inner, bg=THEME["bg_card"])
        scan_top.pack(fill="x")
        tk.Checkbutton(
            scan_top, text="དཀར་ནག 启用去底", variable=self.scan_enabled_var, command=self.on_scan_toggle,
            bg=THEME["bg_card"], fg=THEME["ink_primary"], selectcolor=THEME["bg_card"],
            activebackground=THEME["bg_card"], font=(UI_FONT, 10, "bold"), bd=0, highlightthickness=0,
        ).pack(side="left")
        tk.Checkbutton(
            scan_top, text="ཐལ་མདོག 普通灰度", variable=self.grayscale_var, command=self.on_setting_change,
            bg=THEME["bg_card"], fg=THEME["ink_secondary"], selectcolor=THEME["bg_card"],
            activebackground=THEME["bg_card"], font=(UI_FONT, 10), bd=0, highlightthickness=0,
        ).pack(side="left", padx=(16, 0))
        BigButton(scan_top, text="ལེགས་པར་ལྟ་བ། 实时对比预览…", variant="primary", padx=16, pady=7, radius=8, bg=THEME["bg_card"], command=self.open_scan_preview).pack(side="right")

        preset_row = tk.Frame(scan_card.inner, bg=THEME["bg_card"])
        preset_row.pack(fill="x", pady=(10, 6))
        self.main_preset_btns = {}
        for key, (label, _cfg) in SCAN_PRESETS.items():
            btn = BigButton(
                preset_row, text=label,
                variant="selected" if self.scan_mode_var.get() == key else "normal",
                padx=14, pady=6, radius=7, bg=THEME["bg_card"],
                command=lambda k=key: self.apply_main_preset(k),
            )
            btn.pack(side="left", expand=True, fill="x", padx=3)
            self.main_preset_btns[key] = btn

        self._add_slider_row(scan_card.inner, "ཤོག་དཀར། 去底", "scan_bleach", self.bleach_slider_var, 0, 100, 0, "སོར་ 95", lambda: self.set_var_num("scan_bleach", 95), pady_top=6)
        self._add_slider_row(scan_card.inner, "ཁམས། 对比", "scan_contrast", self.contrast_slider_var, 0, 100, 0, "སོར་ 62", lambda: self.set_var_num("scan_contrast", 62), pady_top=6)
        self._add_slider_row(scan_card.inner, "ཡིག་ནག 粗细", "scan_detail", self.detail_slider_var, 0, 100, 0, "སོར་ 55", lambda: self.set_var_num("scan_detail", 55), pady_top=6)

        dep_status = "OpenCV གྲ་སྒྲིག ✓ 已就绪" if (cv2 is not None and np is not None) else "未安装 OpenCV（pip install opencv-python numpy）"
        dep_color = THEME["success"] if (cv2 is not None and np is not None) else THEME["warning"]
        tk.Label(
            scan_card.inner,
            text=f"དྲན་སྐུལ། 实时预览调图可对比原图   {dep_status}",
            bg=THEME["bg_card"], fg=dep_color, font=(UI_FONT, 9),
        ).pack(anchor="w", pady=(8, 0))

        # 八、实时计算与版面预览
        preview_card = Card(self.main, title="༨ ཤོག་ངོས་སྔོན་ལྟ། · 八、版面尺寸实时预览")
        preview_card.pack(fill="x", pady=6)
        preview_inner = tk.Frame(preview_card.inner, bg=THEME["bg_card"])
        preview_inner.pack(fill="x")
        self.preview_label = tk.Label(
            preview_inner, text="", justify="left", anchor="nw",
            bg=THEME["bg_card"], fg=THEME["ink_primary"], font=(UI_FONT, 10),
        )
        self.preview_label.pack(side="left", anchor="nw", fill="x", expand=True)
        self.preview_canvas = tk.Canvas(
            preview_inner, width=290, height=148,
            bg=THEME["bg_subtle"], highlightthickness=1, highlightbackground=THEME["border_soft"],
        )
        self.preview_canvas.pack(side="right", padx=(14, 0))

        # 九、输出与清晰度 zoom
        output_card = Card(self.main, title="༩ ཉར་ཚགས། · 九、输出设置与清晰度 zoom")
        output_card.pack(fill="x", pady=6)
        self.add_entry_row(output_card.inner, [("output_folder", "ཉར་ཡུལ། 输出文件夹"), ("output_suffix", "མིང་། 文件名后缀")])
        self._add_slider_row(output_card.inner, "གསལ་ཚད། zoom", "grayscale_zoom", self.gs_zoom_slider_var, 1.0, 8.5, 2, "སོར་ 2x", lambda: self.set_var_num("grayscale_zoom", 2), pady_top=12)
        gs_btns = tk.Frame(output_card.inner, bg=THEME["bg_card"])
        gs_btns.pack(fill="x", pady=(8, 0))
        for label, val in [
            ("1.5x (108 DPI)", 1.5), ("2x (144 DPI)", 2.0), ("3x (216 DPI)", 3.0),
            ("300 DPI", round(300.0 / 72.0, 2)), ("600 DPI", round(600.0 / 72.0, 2)),
        ]:
            BigButton(gs_btns, text=label, padx=8, pady=6, radius=7, bg=THEME["bg_card"], command=lambda v=val: self.set_var_num("grayscale_zoom", v)).pack(side="left", expand=True, fill="x", padx=3)

        out_btns = tk.Frame(output_card.inner, bg=THEME["bg_card"])
        out_btns.pack(fill="x", pady=(10, 0))
        BigButton(out_btns, text="ཡིག་ཁུག 选择文件夹…", variant="accent", padx=14, pady=6, radius=7, bg=THEME["bg_card"], command=self.choose_output_folder).pack(side="left", padx=(0, 8))
        BigButton(out_btns, text="སོར་འཇོག 恢复子文件夹", padx=14, pady=6, radius=7, bg=THEME["bg_card"], command=self.reset_output_folder).pack(side="left", padx=(0, 8))
        BigButton(out_btns, text="ཁ་འབྱེད། 打开文件夹", padx=14, pady=6, radius=7, bg=THEME["bg_card"], command=self.open_current_output_folder).pack(side="left")

        # 进度 & 主按钮
        self.progress = ttk.Progressbar(self.main, mode="determinate", style=self._progressbar_style)
        self.progress.pack(fill="x", pady=(16, 6))
        status_row = tk.Frame(self.main, bg=THEME["bg_app"])
        status_row.pack(fill="x")
        self.status_label = tk.Label(status_row, text="ཡིག་ཆ་སྣོན་རོགས། 等待选择 PDF", bg=THEME["bg_app"], fg=THEME["ink_secondary"], font=(UI_FONT, 10))
        self.status_label.pack(side="left")
        tk.Label(status_row, text="རང་འགུལ་ཉར་ཚགས། 自动保存", bg=THEME["bg_app"], fg=THEME["success"], font=(UI_FONT, 9)).pack(side="right")

        action_row = tk.Frame(self.main, bg=THEME["bg_app"])
        action_row.pack(fill="x", pady=(14, 12))
        self.start_button = BigButton(
            action_row, text="ལས་འགོ་འཛུགས། 开始批量处理", variant="primary",
            padx=20, pady=12, radius=9, font=(UI_FONT, 13, "bold"),
            bg=THEME["bg_app"], command=self.start_processing,
        )
        self.start_button.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.stop_button = BigButton(
            action_row, text="མཚམས་འཇོག 停止", variant="danger",
            padx=24, pady=12, radius=9, font=(UI_FONT, 12, "bold"),
            bg=THEME["bg_app"], command=self.request_stop,
        )
        self.stop_button.configure(state="disabled")
        self.stop_button.pack(side="right")

    # ============================================================
    # Tab 2: དཔེ་ཐུང་ · 短经拼版页码（3条/6页 & 4条/8页）
    # ============================================================

    def _build_tab_pe(self, parent):
        wrap = tk.Frame(parent, bg=THEME["bg_app"], padx=24, pady=18)
        wrap.pack(fill="both", expand=True)

        header = tk.Frame(wrap, bg=THEME["bg_app"])
        header.pack(fill="x", pady=(0, 14))
        tk.Label(
            header,
            text="དཔེ་ཐུང་ · 短经拼版页码",
            bg=THEME["bg_app"],
            fg=THEME["ink_primary"],
            font=(UI_FONT, 17, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="生成无空格逗号分隔拼版页码，用于藏文短经双面打印裁切（支持 3 条 / 6 页 与 4 条 / 8 页）",
            bg=THEME["bg_app"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 10),
        ).pack(anchor="w", pady=(3, 0))

        # 拼版模式选择卡片
        mode_card = Card(wrap, title="༡ དཔེ་ཚད། · 选择拼版模式")
        mode_card.pack(fill="x", pady=6)
        mode_row = tk.Frame(mode_card.inner, bg=THEME["bg_card"])
        mode_row.pack(fill="x")
        self.pe_mode_btns = {}
        for size in (6, 8):
            btn = BigButton(
                mode_row,
                text=IMPOSITION_MODES[size]["label"],
                variant="selected" if self.pe_mode_var.get() == size else "normal",
                padx=16,
                pady=10,
                radius=8,
                font=(UI_FONT, 11, "bold"),
                bg=THEME["bg_card"],
                command=lambda s=size: self._pe_set_mode(s),
            )
            btn.pack(side="left", fill="x", expand=True, padx=(0, 8) if size == 6 else (8, 0))
            self.pe_mode_btns[size] = btn

        # 页数输入卡片
        input_card = Card(wrap, title="༢ ཤོག་གྲངས། · 输入总页数或读取 PDF")
        input_card.pack(fill="x", pady=6)

        row = tk.Frame(input_card.inner, bg=THEME["bg_card"])
        row.pack(fill="x")
        tk.Label(row, text="总页数：", bg=THEME["bg_card"], fg=THEME["ink_primary"], font=(UI_FONT, 11, "bold")).pack(side="left")

        entry_wrap, pe_entry = make_underline_entry(
            row, self.pe_total_var, width=10, font=(NUM_FONT, 14, "bold"),
            bg=THEME["bg_card"], line_color=THEME["crimson_line"], justify="center",
        )
        entry_wrap.pack(side="left", padx=(6, 16))
        pe_entry.bind("<Return>", lambda _e: self._pe_generate())

        BigButton(
            row,
            text="＋ ཡིག་ཆ། 读取 PDF 页数",
            variant="accent",
            padx=14,
            pady=7,
            radius=7,
            bg=THEME["bg_card"],
            command=self._pe_pick_pdf,
        ).pack(side="left")
        BigButton(
            row,
            text="གསལ་བ། 生成页码",
            variant="primary",
            padx=18,
            pady=7,
            radius=7,
            bg=THEME["bg_card"],
            command=self._pe_generate,
        ).pack(side="left", padx=(10, 0))

        tk.Label(
            input_card.inner,
            textvariable=self.pe_pdf_name_var,
            bg=THEME["bg_card"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 9),
        ).pack(anchor="w", pady=(8, 0))

        # 校验提示横幅
        self.pe_notice_label = tk.Label(
            wrap,
            text="请输入总页数（或点击“读取 PDF 页数”自动获取）。",
            bg=THEME["bg_app"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 10, "bold"),
            justify="left",
            anchor="w",
        )
        self.pe_notice_label.pack(fill="x", pady=(10, 4))

        # 结果输出卡片
        out_card = Card(wrap, title="༣ འབྲས་བུ། · 拼版页码输出（无空格逗号分隔）")
        out_card.pack(fill="both", expand=True, pady=6)

        text_frame = tk.Frame(out_card.inner, bg=THEME["bg_card"])
        text_frame.pack(fill="both", expand=True)
        self.pe_output_text = tk.Text(
            text_frame,
            wrap="char",
            height=10,
            font=(NUM_FONT, 12),
            bg=THEME["bg_subtle"],
            fg=THEME["ink_primary"],
            insertbackground=THEME["crimson"],
            relief="flat",
            bd=0,
            highlightthickness=1,
            highlightbackground=THEME["border_soft"],
            padx=12,
            pady=12,
        )
        pe_scroll = ttk.Scrollbar(text_frame, orient="vertical", command=self.pe_output_text.yview, style=self._scrollbar_style)
        self.pe_output_text.configure(yscrollcommand=pe_scroll.set)
        self.pe_output_text.pack(side="left", fill="both", expand=True)
        pe_scroll.pack(side="right", fill="y")

        btn_row = tk.Frame(out_card.inner, bg=THEME["bg_card"])
        btn_row.pack(fill="x", pady=(12, 0))
        self.pe_copy_btn = BigButton(
            btn_row,
            text="འདྲ་བཤུས། 复制页码",
            variant="primary",
            padx=20,
            pady=8,
            radius=8,
            bg=THEME["bg_card"],
            command=self._pe_copy_output,
        )
        self.pe_copy_btn.pack(side="left")
        BigButton(
            btn_row,
            text="གཙང་སེལ། 清空",
            padx=14,
            pady=8,
            radius=8,
            bg=THEME["bg_card"],
            command=self._pe_clear,
        ).pack(side="left", padx=(10, 0))
        self.pe_count_label = tk.Label(btn_row, text="", bg=THEME["bg_card"], fg=THEME["ink_secondary"], font=(UI_FONT, 10))
        self.pe_count_label.pack(side="right")

        self.pe_total_var.trace_add("write", lambda *_: self._pe_on_input_change())

    def _pe_set_mode(self, size):
        self.pe_mode_var.set(size)
        for s, btn in self.pe_mode_btns.items():
            btn.set_variant("selected" if s == size else "normal")
        self._pe_on_input_change()

    def _pe_pick_pdf(self):
        if fitz is None:
            messagebox.showerror("缺少 PyMuPDF", "请先安装 PyMuPDF：\npython3 -m pip install --upgrade pymupdf", parent=self.root)
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title="选择要读取页数的 PDF 文件",
            filetypes=[("PDF 文件", "*.pdf *.PDF"), ("所有文件", "*.*")],
        )
        if not path:
            return
        doc = None
        try:
            doc = fitz.open(path)
            if doc.is_encrypted and not doc.authenticate(""):
                messagebox.showerror("无法读取", "该 PDF 已加密，请先解除密码保护。", parent=self.root)
                return
            count = len(doc)
            self.pe_pdf_name_var.set(f"已读取：{Path(path).name}（共 {count} 页）")
            self.pe_total_var.set(str(count))
        except Exception as exc:
            messagebox.showerror("读取失败", f"无法打开 PDF：{exc}", parent=self.root)
        finally:
            if doc is not None:
                try:
                    doc.close()
                except Exception:
                    pass

    def _pe_on_input_change(self):
        raw = self.pe_total_var.get().strip()
        if not raw:
            self.pe_notice_label.configure(text="请输入总页数（或点击“读取 PDF 页数”自动获取）。", fg=THEME["ink_secondary"])
            self._pe_set_text("")
            self.pe_count_label.configure(text="")
            return
        if not raw.isdigit() or int(raw) <= 0:
            self.pe_notice_label.configure(text="⚠ 总页数请输入大于 0 的整数。", fg=THEME["danger_fg"])
            self._pe_set_text("")
            self.pe_count_label.configure(text="")
            return

        total = int(raw)
        size = self.pe_mode_var.get()
        req_mult = 3 if size == 6 else size
        if total % req_mult != 0:
            need_cur = req_mult - (total % req_mult)
            target_cur = total + need_cur
            other_size = 8 if size == 6 else 6
            other_mult = 3 if other_size == 6 else other_size
            other_label = "3 条/6 页" if other_size == 6 else "4 条/8 页"
            if total % other_mult == 0:
                alt_tip = f"（若切换到 {other_label} 模式则刚好符合 {other_mult} 的倍数，无需加空白页）"
            else:
                need_alt = other_mult - (total % other_mult)
                alt_tip = f"（若用 {other_label} 模式，则需加 {need_alt} 页空白页至 {total + need_alt} 页）"
            self.pe_notice_label.configure(
                text=(
                    f"⚠ 提醒：当前 {total} 页不是 {req_mult} 的倍数！\n"
                    f"   请先在末尾添加 {need_cur} 页空白页，凑齐 {target_cur} 页后再拼版 {alt_tip}"
                ),
                fg=THEME["warning"],
            )
            self._pe_set_text("")
            self.pe_count_label.configure(text="")
            return

        seq = generate_short_script_pages(total, size)
        groups = total // size
        rem = total - groups * size
        self._pe_set_text(seq)
        if size == 6 and rem == 3:
            self.pe_notice_label.configure(
                text=f"✓ འགྲིག་འདུག 有效：{total} 页 = {groups} 组双面（6 页/组）+ 末尾 3 页单面输出。",
                fg=THEME["success"],
            )
            self.pe_count_label.configure(text=f"共 {total} 个页码 · {groups} 组 + 3 页单面")
        else:
            self.pe_notice_label.configure(
                text=f"✓ འགྲིག་འདུག 有效：{total} 页 = {groups} 组（每组 {size} 页），已自动生成拼版页码。",
                fg=THEME["success"],
            )
            self.pe_count_label.configure(text=f"共 {total} 个页码 · {groups} 组")

    def _pe_generate(self):
        raw = self.pe_total_var.get().strip()
        if not raw or not raw.isdigit() or int(raw) <= 0:
            messagebox.showwarning("参数有误", "请输入大于 0 的整数总页数。", parent=self.root)
            return
        total = int(raw)
        size = self.pe_mode_var.get()
        req_mult = 3 if size == 6 else size
        if total % req_mult != 0:
            need = req_mult - (total % req_mult)
            messagebox.showwarning(
                "页数不是倍数",
                f"当前 {total} 页不是 {req_mult} 的倍数。\n请在 PDF 末尾添加 {need} 页空白页（达到 {total + need} 页）后再生成。",
                parent=self.root,
            )
            return
        self._pe_on_input_change()

    def _pe_set_text(self, text):
        self.pe_output_text.configure(state="normal")
        self.pe_output_text.delete("1.0", tk.END)
        if text:
            self.pe_output_text.insert("1.0", text)
        self.pe_output_text.configure(state="normal")

    def _pe_copy_output(self):
        content = self.pe_output_text.get("1.0", tk.END).strip()
        if not content:
            messagebox.showinfo("提示", "当前没有可复制的页码。", parent=self.root)
            return
        self.root.clipboard_clear()
        self.root.clipboard_append(content)
        self.pe_copy_btn.configure(text="བཤུས་ཟིན། 已复制 ✓")
        self.root.after(1600, lambda: self.pe_copy_btn.configure(text="འདྲ་བཤུས། 复制页码"))

    def _pe_clear(self):
        self.pe_total_var.set("")
        self.pe_pdf_name_var.set("未选择 PDF（也可直接输入总页数）")
        self._pe_set_text("")
        self.pe_count_label.configure(text="")

    # ============================================================
    # Tab 3: དེབ་ཚགས། · 小册子拼版（骑马钉，宽×2 × 高，严格 %4 校验）
    # ============================================================

    def _build_tab_booklet(self, parent):
        wrap = tk.Frame(parent, bg=THEME["bg_app"], padx=24, pady=18)
        wrap.pack(fill="both", expand=True)

        header = tk.Frame(wrap, bg=THEME["bg_app"])
        header.pack(fill="x", pady=(0, 14))
        tk.Label(
            header,
            text="དེབ་ཚགས། · 小册子拼版",
            bg=THEME["bg_app"],
            fg=THEME["ink_primary"],
            font=(UI_FONT, 17, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="骑马钉双页并排拼版（页面宽度 × 2，高度保持不变），输出至原目录 *_booklet.pdf（总页数必须为 4 的倍数）",
            bg=THEME["bg_app"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 10),
        ).pack(anchor="w", pady=(3, 0))

        file_card = Card(wrap, title="༡ ཡིག་ཆ་ལྟར་སྒྲིག · 选择 PDF 文件（支持单选 / 多选）")
        file_card.pack(fill="x", pady=6)

        btn_row = tk.Frame(file_card.inner, bg=THEME["bg_card"])
        btn_row.pack(fill="x")
        BigButton(btn_row, text="＋ ཁ་སྣོན། 添加 PDF", variant="accent", padx=14, pady=7, radius=7, bg=THEME["bg_card"], command=self._booklet_choose_files).pack(side="left")
        BigButton(btn_row, text="སུབ་པ། 移除选中", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=self._booklet_remove_selected).pack(side="left", padx=(8, 0))
        BigButton(btn_row, text="གཙང་སེལ། 清空", variant="danger", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=self._booklet_clear_files).pack(side="left", padx=(8, 0))
        self.booklet_count_label = tk.Label(btn_row, text="尚未选择文件", bg=THEME["bg_card"], fg=THEME["ink_secondary"], font=(UI_FONT, 10))
        self.booklet_count_label.pack(side="right")

        list_wrap = tk.Frame(file_card.inner, bg=THEME["bg_card"])
        list_wrap.pack(fill="x", pady=(10, 0))
        self.booklet_listbox = tk.Listbox(
            list_wrap, height=7, selectmode="extended", activestyle="none",
            bg=THEME["bg_subtle"], fg=THEME["ink_primary"],
            selectbackground=THEME["crimson_soft"], selectforeground=THEME["crimson"],
            highlightthickness=1, highlightbackground=THEME["border_soft"],
            relief="flat", bd=0, font=(UI_FONT, 10),
        )
        b_scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.booklet_listbox.yview, style=self._scrollbar_style)
        self.booklet_listbox.configure(yscrollcommand=b_scroll.set)
        self.booklet_listbox.pack(side="left", fill="x", expand=True)
        b_scroll.pack(side="right", fill="y")

        info_card = Card(wrap, title="༢ སྙན་ཐོ། · 拼版说明与状态")
        info_card.pack(fill="both", expand=True, pady=6)
        tk.Label(
            info_card.inner,
            text=(
                "• 骑马钉顺序示例（8 页）：第 1 面 [8 | 1]、第 2 面 [2 | 7]、第 3 面 [6 | 3]、第 4 面 [4 | 5]\n"
                "• 严格校验总页数 % 4 == 0；若不足 4 的倍数，会以藏汉双语明确提示需要补充几页空白页\n"
                "• 同名文件自动追加序号（如 _booklet_2.pdf），不会覆盖原文件或已有结果"
            ),
            bg=THEME["bg_card"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 10),
            justify="left",
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        self.booklet_log = tk.Text(
            info_card.inner, height=8, wrap="word", font=(UI_FONT, 10),
            bg=THEME["bg_subtle"], fg=THEME["ink_primary"],
            relief="flat", bd=0, highlightthickness=1, highlightbackground=THEME["border_soft"],
            padx=10, pady=10, state="disabled",
        )
        self.booklet_log.pack(fill="both", expand=True)

        self.booklet_progress = ttk.Progressbar(wrap, mode="determinate", style=self._progressbar_style)
        self.booklet_progress.pack(fill="x", pady=(14, 6))

        status_row = tk.Frame(wrap, bg=THEME["bg_app"])
        status_row.pack(fill="x")
        self.booklet_status = tk.Label(status_row, text="ཡིག་ཆ་སྣོན་རོགས། 等待选择 PDF", bg=THEME["bg_app"], fg=THEME["ink_secondary"], font=(UI_FONT, 10))
        self.booklet_status.pack(side="left")

        action_row = tk.Frame(wrap, bg=THEME["bg_app"])
        action_row.pack(fill="x", pady=(12, 0))
        self.booklet_start_btn = BigButton(
            action_row,
            text="ལས་འགོ་འཛུགས། 开始生成小册子",
            variant="primary",
            padx=20,
            pady=12,
            radius=9,
            font=(UI_FONT, 13, "bold"),
            bg=THEME["bg_app"],
            command=self._booklet_start,
        )
        self.booklet_start_btn.pack(side="left", fill="x", expand=True, padx=(0, 10))
        BigButton(
            action_row,
            text="ཁ་འབྱེད། 打开目录",
            padx=18,
            pady=12,
            radius=9,
            font=(UI_FONT, 11),
            bg=THEME["bg_app"],
            command=self._booklet_open_folder,
        ).pack(side="right")

    def _booklet_refresh_list(self):
        self.booklet_listbox.delete(0, tk.END)
        for p in self.booklet_files:
            path = Path(p)
            self.booklet_listbox.insert(tk.END, f"  {path.name}   ({path.parent})")
        c = len(self.booklet_files)
        self.booklet_count_label.configure(text=f"བདམས་ཟིན། 已选择 {c} 个 PDF" if c else "尚未选择文件")

    def _booklet_choose_files(self):
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="添加一个或多个 PDF 文件（小册子拼版）",
            filetypes=[("PDF 文件", "*.pdf *.PDF"), ("所有文件", "*.*")],
        )
        if not paths:
            return
        existing = set(self.booklet_files)
        for p in paths:
            if p not in existing:
                self.booklet_files.append(p)
                existing.add(p)
        self._booklet_refresh_list()

    def _booklet_remove_selected(self):
        for idx in reversed(list(self.booklet_listbox.curselection())):
            del self.booklet_files[idx]
        self._booklet_refresh_list()

    def _booklet_clear_files(self):
        self.booklet_files = []
        self._booklet_refresh_list()

    def _booklet_set_log(self, text):
        self.booklet_log.configure(state="normal")
        self.booklet_log.delete("1.0", tk.END)
        self.booklet_log.insert("1.0", text)
        self.booklet_log.configure(state="disabled")

    def _booklet_open_folder(self):
        if self.booklet_last_folders and Path(self.booklet_last_folders[0]).exists():
            open_folder(self.booklet_last_folders[0])
        elif self.booklet_files:
            open_folder(Path(self.booklet_files[0]).parent)
        else:
            messagebox.showinfo("提示", "请先选择 PDF 文件。", parent=self.root)

    def _booklet_start(self):
        if self.booklet_processing:
            return
        if fitz is None:
            messagebox.showerror("缺少 PyMuPDF", "请运行：python3 -m pip install --upgrade pymupdf", parent=self.root)
            return
        if not self.booklet_files:
            messagebox.showwarning("提示", "请先添加需要拼版的 PDF 文件。", parent=self.root)
            return

        self.booklet_processing = True
        self.booklet_start_btn.configure(state="disabled")
        self.booklet_progress.configure(maximum=100, value=0)
        self.booklet_status.configure(text="正在拼版处理中……", fg=THEME["ink_secondary"])
        self._booklet_set_log("正在开始骑马钉小册子拼版……\n")

        threading.Thread(target=self._booklet_worker, args=(list(self.booklet_files),), daemon=True).start()

    def _booklet_worker(self, files):
        total = len(files)
        success, failed, folders = [], [], []
        for idx, pdf_path in enumerate(files, start=1):
            name = Path(pdf_path).name

            def on_side(cur, side_total, fidx=idx, fname=name):
                pct = ((fidx - 1) + cur / max(1, side_total)) / total * 100
                self.root.after(0, lambda p=pct, msg=f"正在拼版 {fidx}/{total}（第 {cur}/{side_total} 面）：{fname}": self._booklet_update(p, msg))

            try:
                out_path, num_pages, total_sides = impose_booklet_pdf(pdf_path, progress_cb=on_side)
                f_str = str(out_path.parent)
                if f_str not in folders:
                    folders.append(f_str)
                success.append(f"✓ {name} → {out_path.name}（原 {num_pages} 页 → {total_sides} 面）")
            except Exception as exc:
                failed.append(f"✗ {name}：{exc}")

            self.root.after(0, lambda p=idx / total * 100: self.booklet_progress.configure(value=p))

        self.root.after(0, self._booklet_finish, success, failed, folders)

    def _booklet_update(self, pct, msg):
        self.booklet_progress.configure(value=pct)
        self.booklet_status.configure(text=msg, fg=THEME["ink_secondary"])

    def _booklet_finish(self, success, failed, folders):
        self.booklet_processing = False
        self.booklet_start_btn.configure(state="normal")
        self.booklet_last_folders = folders

        lines = []
        if success:
            lines.append("【拼版成功 / ལེགས་གྲུབ་བྱུང་།】")
            lines.extend(success)
        if failed:
            if lines:
                lines.append("")
            lines.append("【拼版失败 / ནོར་འཁྲུལ་བྱུང་།】")
            lines.extend(failed)
        self._booklet_set_log("\n".join(lines))

        if success and not failed:
            self.booklet_status.configure(text="བཀྲ་ཤིས་བདེ་ལེགས། 全部拼版完成", fg=THEME["success"])
            self._show_success_toast(folders)
        else:
            self.booklet_status.configure(text=f"完成：成功 {len(success)}，失败 {len(failed)}", fg=THEME["danger_fg"] if failed else THEME["success"])
            if failed:
                messagebox.showerror("拼版未全部完成", "\n".join(failed), parent=self.root)

    # ============================================================
    # Tab 4: ཡིག་ཆ་སྒྲིལ། · TXT 合并（纯 Tkinter，免 PyQt5）
    # ============================================================

    def _build_tab_txt(self, parent):
        wrap = tk.Frame(parent, bg=THEME["bg_app"], padx=24, pady=18)
        wrap.pack(fill="both", expand=True)

        header = tk.Frame(wrap, bg=THEME["bg_app"])
        header.pack(fill="x", pady=(0, 14))
        tk.Label(
            header,
            text="ཡིག་ཆ་སྒྲིལ། · TXT 合并",
            bg=THEME["bg_app"],
            fg=THEME["ink_primary"],
            font=(UI_FONT, 17, "bold"),
        ).pack(anchor="w")
        tk.Label(
            header,
            text="按队列顺序合并多个 TXT 文本文件（自动兼容 utf-8-sig / utf-8 / gb18030 / gbk，文件间以换行分隔）",
            bg=THEME["bg_app"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 10),
        ).pack(anchor="w", pady=(3, 0))

        file_card = Card(wrap, title="༡ ཡིག་ཆ་ལྟར་སྒྲིག · TXT 文件队列（可调整顺序）")
        file_card.pack(fill="both", expand=True, pady=6)

        btn_row = tk.Frame(file_card.inner, bg=THEME["bg_card"])
        btn_row.pack(fill="x")
        BigButton(btn_row, text="＋ ཁ་སྣོན། 添加 TXT", variant="accent", padx=14, pady=7, radius=7, bg=THEME["bg_card"], command=self._txt_choose_files).pack(side="left")
        BigButton(btn_row, text="སུབ་པ། 移除选中", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=self._txt_remove_selected).pack(side="left", padx=(8, 0))
        BigButton(btn_row, text="↑ ཡར་འདྲེན། 上移", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=lambda: self._txt_move(-1)).pack(side="left", padx=(8, 0))
        BigButton(btn_row, text="↓ མར་འདྲེན། 下移", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=lambda: self._txt_move(1)).pack(side="left", padx=(8, 0))
        BigButton(btn_row, text="གཙང་སེལ། 清空", variant="danger", padx=12, pady=7, radius=7, bg=THEME["bg_card"], command=self._txt_clear_files).pack(side="left", padx=(8, 0))
        self.txt_count_label = tk.Label(btn_row, text="尚未选择文件", bg=THEME["bg_card"], fg=THEME["ink_secondary"], font=(UI_FONT, 10))
        self.txt_count_label.pack(side="right")

        list_wrap = tk.Frame(file_card.inner, bg=THEME["bg_card"])
        list_wrap.pack(fill="both", expand=True, pady=(10, 0))
        self.txt_listbox = tk.Listbox(
            list_wrap, height=12, selectmode="extended", activestyle="none",
            bg=THEME["bg_subtle"], fg=THEME["ink_primary"],
            selectbackground=THEME["crimson_soft"], selectforeground=THEME["crimson"],
            highlightthickness=1, highlightbackground=THEME["border_soft"],
            relief="flat", bd=0, font=(UI_FONT, 10),
        )
        t_scroll = ttk.Scrollbar(list_wrap, orient="vertical", command=self.txt_listbox.yview, style=self._scrollbar_style)
        self.txt_listbox.configure(yscrollcommand=t_scroll.set)
        self.txt_listbox.pack(side="left", fill="both", expand=True)
        t_scroll.pack(side="right", fill="y")
        self.txt_listbox.bind("<Delete>", lambda _e: self._txt_remove_selected())
        self.txt_listbox.bind("<BackSpace>", lambda _e: self._txt_remove_selected())

        status_card = Card(wrap, title="༢ སྙན་ཐོ། · 合并状态")
        status_card.pack(fill="x", pady=6)
        self.txt_status = tk.Label(
            status_card.inner,
            text="ཡིག་ཆ་སྣོན་རོགས། 添加 TXT 文件后点击“合并并保存…”（默认文件名 merged.txt）",
            bg=THEME["bg_card"],
            fg=THEME["ink_secondary"],
            font=(UI_FONT, 10),
            anchor="w",
            justify="left",
        )
        self.txt_status.pack(fill="x")

        action_row = tk.Frame(wrap, bg=THEME["bg_app"])
        action_row.pack(fill="x", pady=(12, 0))
        self.txt_merge_btn = BigButton(
            action_row,
            text="སྒྲིལ་བ། 合并并保存…",
            variant="primary",
            padx=20,
            pady=12,
            radius=9,
            font=(UI_FONT, 13, "bold"),
            bg=THEME["bg_app"],
            command=self._txt_merge_save,
        )
        self.txt_merge_btn.pack(side="left", fill="x", expand=True, padx=(0, 10))
        BigButton(
            action_row,
            text="ཁ་འབྱེད། 打开目录",
            padx=18,
            pady=12,
            radius=9,
            font=(UI_FONT, 11),
            bg=THEME["bg_app"],
            command=self._txt_open_folder,
        ).pack(side="right")

    def _txt_refresh_list(self):
        self.txt_listbox.delete(0, tk.END)
        for p in self.txt_files:
            path = Path(p)
            self.txt_listbox.insert(tk.END, f"  {path.name}   ({path.parent})")
        c = len(self.txt_files)
        self.txt_count_label.configure(text=f"བདམས་ཟིན། 已选择 {c} 个 TXT" if c else "尚未选择文件")

    def _txt_choose_files(self):
        paths = filedialog.askopenfilenames(
            parent=self.root,
            title="添加一个或多个 TXT 文本文件",
            filetypes=[("文本文件", "*.txt *.TXT"), ("所有文件", "*.*")],
        )
        if not paths:
            return
        existing = set(self.txt_files)
        for p in paths:
            if p not in existing:
                self.txt_files.append(p)
                existing.add(p)
        self._txt_refresh_list()

    def _txt_remove_selected(self):
        for idx in reversed(list(self.txt_listbox.curselection())):
            del self.txt_files[idx]
        self._txt_refresh_list()

    def _txt_move(self, direction):
        selected = list(self.txt_listbox.curselection())
        if not selected:
            return
        if (direction < 0 and selected[0] == 0) or (direction > 0 and selected[-1] == len(self.txt_files) - 1):
            return
        indices = selected if direction < 0 else list(reversed(selected))
        new_sel = []
        for idx in indices:
            t = idx + direction
            self.txt_files[idx], self.txt_files[t] = self.txt_files[t], self.txt_files[idx]
            new_sel.append(t)
        self._txt_refresh_list()
        for idx in new_sel:
            self.txt_listbox.selection_set(idx)

    def _txt_clear_files(self):
        self.txt_files = []
        self._txt_refresh_list()

    def _txt_open_folder(self):
        if self.txt_last_folder and Path(self.txt_last_folder).exists():
            open_folder(self.txt_last_folder)
        elif self.txt_files:
            open_folder(Path(self.txt_files[0]).parent)
        else:
            messagebox.showinfo("提示", "请先选择 TXT 文件。", parent=self.root)

    def _txt_merge_save(self):
        if self.txt_processing:
            return
        if not self.txt_files:
            messagebox.showwarning("提示", "请先添加至少一个 TXT 文件。", parent=self.root)
            return

        initial_dir = str(Path(self.txt_files[0]).parent)
        save_path = filedialog.asksaveasfilename(
            parent=self.root,
            title="保存合并后的 TXT 文件",
            initialdir=initial_dir,
            initialfile="merged.txt",
            defaultextension=".txt",
            filetypes=[("文本文件", "*.txt"), ("所有文件", "*.*")],
        )
        if not save_path:
            return

        self.txt_processing = True
        self.txt_merge_btn.configure(state="disabled")
        self.txt_status.configure(text="正在合并 TXT 文件……", fg=THEME["ink_secondary"])
        threading.Thread(target=self._txt_worker, args=(list(self.txt_files), save_path), daemon=True).start()

    def _txt_worker(self, files, save_path):
        try:
            chunks = []
            used_encs = []
            for p in files:
                content, enc = read_text_with_fallback(p)
                chunks.append(content)
                used_encs.append(f"{Path(p).name} ({enc})")
            merged = "\n".join(chunks)
            with open(save_path, "w", encoding="utf-8") as f:
                f.write(merged)
            self.root.after(0, self._txt_finish_ok, save_path, len(files), len(merged), used_encs)
        except Exception as exc:
            self.root.after(0, self._txt_finish_err, str(exc))

    def _txt_finish_ok(self, save_path, count, chars, _used_encs):
        self.txt_processing = False
        self.txt_merge_btn.configure(state="normal")
        self.txt_last_folder = str(Path(save_path).parent)
        self.txt_status.configure(
            text=f"✓ ལེགས་གྲུབ་བྱུང་། 已合并 {count} 个文件（共 {chars:,} 字符）→ {Path(save_path).name}",
            fg=THEME["success"],
        )
        self._show_success_toast([self.txt_last_folder])

    def _txt_finish_err(self, err_msg):
        self.txt_processing = False
        self.txt_merge_btn.configure(state="normal")
        self.txt_status.configure(text=f"✗ 合并失败：{err_msg}", fg=THEME["danger_fg"])
        messagebox.showerror("合并失败", err_msg, parent=self.root)

    # ============================================================
    # 快捷键与 Tab 1 逻辑（保持 TB.py 完全一致）
    # ============================================================

    def _add_slider_row(self, parent, label, key, slider_var, lo, hi, decimals, btn_text, btn_cmd, pady_top=0):
        row = tk.Frame(parent, bg=THEME["bg_card"])
        row.pack(fill="x", pady=(pady_top, 0))
        tk.Label(row, text=label, width=10, anchor="w", bg=THEME["bg_card"], fg=THEME["ink_primary"], font=(UI_FONT, 10)).pack(side="left")

        var = tk.StringVar(value=self.settings.get(key, DEFAULTS[key]))
        self.vars[key] = var
        wrap, _entry = make_underline_entry(row, var, width=7, bg=THEME["bg_card"], line_color=THEME["crimson_line"])
        wrap.pack(side="left", padx=(0, 14))
        var.trace_add("write", lambda *_: self._on_linked_entry(key, slider_var, lo, hi))

        slider = ThinSlider(
            row, from_=lo, to=hi, variable=slider_var, bg=THEME["bg_card"],
            command=lambda raw: self._on_linked_slider(key, raw, decimals),
        )
        slider.pack(side="left", fill="x", expand=True, padx=(0, 14))

        BigButton(row, text=btn_text, variant="accent", padx=12, pady=5, radius=7, bg=THEME["bg_card"], command=btn_cmd).pack(side="left")

    def add_entry_row(self, parent, fields):
        row = tk.Frame(parent, bg=THEME["bg_card"])
        row.pack(fill="x", pady=2)
        for idx, (key, label) in enumerate(fields):
            pad_r = 0 if idx == len(fields) - 1 else 14
            cell = tk.Frame(row, bg=THEME["bg_card"])
            cell.pack(side="left", fill="x", expand=True, padx=(0, pad_r))
            tk.Label(cell, text=label, bg=THEME["bg_card"], fg=THEME["ink_secondary"], font=(UI_FONT, 9)).pack(anchor="w")
            var = tk.StringVar(value=self.settings.get(key, DEFAULTS[key]))
            self.vars[key] = var
            wrap, _entry = make_underline_entry(
                cell, var, width=12, font=(NUM_FONT, 11),
                bg=THEME["bg_card"], line_color=THEME["border_mid"], justify="left",
            )
            wrap.pack(fill="x", pady=(2, 0))
            var.trace_add("write", self.on_setting_change)

    def bind_shortcuts(self):
        mod = "Command" if sys.platform == "darwin" else "Control"
        self.root.bind_all(f"<{mod}-o>", self._shortcut_open)
        self.root.bind_all(f"<{mod}-Return>", self._shortcut_run)

    def _shortcut_open(self, _e=None):
        if self.active_tab == "crop":
            self.choose_files()
        elif self.active_tab == "pe":
            self._pe_pick_pdf()
        elif self.active_tab == "booklet":
            self._booklet_choose_files()
        elif self.active_tab == "txt":
            self._txt_choose_files()

    def _shortcut_run(self, _e=None):
        if self.active_tab == "crop":
            self.start_processing()
        elif self.active_tab == "pe":
            self._pe_generate()
        elif self.active_tab == "booklet":
            self._booklet_start()
        elif self.active_tab == "txt":
            self._txt_merge_save()

    # ---------- 滑块与预设联动 ----------

    def _sync_slider(self, key, slider_var, lo, hi):
        try:
            val = float(self.vars[key].get().strip())
        except Exception:
            return
        self._sync_flags[key] = True
        slider_var.set(max(lo, min(hi, val)))
        self._sync_flags[key] = False

    def _on_linked_entry(self, key, slider_var, lo, hi):
        if not self._sync_flags.get(key):
            self._sync_slider(key, slider_var, lo, hi)
        self.on_setting_change()

    def _on_linked_slider(self, key, raw_value, decimals):
        if self._sync_flags.get(key):
            return
        self._sync_flags[key] = True
        self.vars[key].set(self._fmt_num(round(float(raw_value), decimals)))
        self._sync_flags[key] = False

    def set_var_num(self, key, value):
        self.vars[key].set(self._fmt_num(float(value)))

    def nudge_var(self, key, delta, min_val=None):
        try:
            current = float(self.vars[key].get().strip())
        except Exception:
            current = 0.0
        target = current + delta
        if min_val is not None:
            target = max(min_val, target)
        self.set_var_num(key, target)

    def on_scan_toggle(self):
        if self.scan_enabled_var.get():
            self.grayscale_var.set(True)
        self.on_setting_change()

    def apply_main_preset(self, mode_key):
        _label, cfg = SCAN_PRESETS[mode_key]
        self.scan_enabled_var.set(mode_key != "original")
        if mode_key != "original":
            self.grayscale_var.set(True)
        self.scan_mode_var.set(cfg["scan_mode"])
        self.set_var_num("scan_bleach", cfg["scan_bleach"])
        self.set_var_num("scan_contrast", cfg["scan_contrast"])
        self.set_var_num("scan_detail", cfg["scan_detail"])
        for k, b in self.main_preset_btns.items():
            b.set_variant("selected" if k == mode_key else "normal")
        self.on_setting_change()

    def apply_scan_settings(self, mode, bleach, contrast, detail):
        self.scan_enabled_var.set(mode != "original")
        if mode != "original":
            self.grayscale_var.set(True)
        self.scan_mode_var.set(mode)
        self.set_var_num("scan_bleach", bleach)
        self.set_var_num("scan_contrast", contrast)
        self.set_var_num("scan_detail", detail)
        for k, b in self.main_preset_btns.items():
            b.set_variant("selected" if k == mode else "normal")
        self.on_setting_change()

    def open_scan_preview(self):
        if fitz is None:
            messagebox.showerror("缺少 PyMuPDF", "请先安装 PyMuPDF。", parent=self.root)
            return
        if cv2 is None or np is None:
            messagebox.showerror("缺少组件", "请先在终端运行：\npython3 -m pip install opencv-python numpy", parent=self.root)
            return
        if not self.pdf_files:
            messagebox.showinfo("提示", "请先在「一、PDF 文件队列」里添加一个 PDF 文件，即可实时预览调图。", parent=self.root)
            return
        try:
            layout = read_layout(self.get_settings())
        except Exception as exc:
            messagebox.showerror("参数错误", str(exc), parent=self.root)
            return
        ScanPreviewWindow(self, self.pdf_files[0], layout)

    @staticmethod
    def _fmt_num(value):
        text = f"{value:.4f}".rstrip("0").rstrip(".")
        return "0" if text in ("", "-0") else text

    # ---------- 参数读写 ----------

    def get_settings(self):
        data = {key: var.get().strip() for key, var in self.vars.items()}
        data["crop_enabled"] = bool(self.crop_enabled_var.get())
        data["fit_rotated"] = bool(self.fit_rotated_var.get())
        data["grayscale"] = bool(self.grayscale_var.get())
        data["scan_enabled"] = bool(self.scan_enabled_var.get())
        data["scan_mode"] = self.scan_mode_var.get()
        return data

    def schedule_save(self):
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        self._save_job = self.root.after(250, self._flush_save)

    def _flush_save(self):
        self._save_job = None
        save_settings(self.get_settings())

    def schedule_preview(self):
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(60, self._flush_preview)

    def _flush_preview(self):
        self._preview_job = None
        self.update_preview()

    def on_setting_change(self, *_):
        self.settings = self.get_settings()
        self.schedule_save()
        self.schedule_preview()

    # ---------- 快捷操作 ----------

    def clear_crop_dims(self):
        self.crop_enabled_var.set(False)
        for k in ("source_width", "source_height", "canvas_width", "canvas_height"):
            self.vars[k].set("")
        self.on_setting_change()

    def swap_source(self):
        w, h = self.vars["source_width"].get(), self.vars["source_height"].get()
        self.vars["source_width"].set(h)
        self.vars["source_height"].set(w)

    def swap_canvas(self):
        w, h = self.vars["canvas_width"].get(), self.vars["canvas_height"].get()
        self.vars["canvas_width"].set(h)
        self.vars["canvas_height"].set(w)

    def sync_canvas_to_source(self):
        self.vars["canvas_width"].set(self.vars["source_width"].get())
        self.vars["canvas_height"].set(self.vars["source_height"].get())
        if self.vars["source_width"].get().strip() and self.vars["source_height"].get().strip():
            self.crop_enabled_var.set(True)

    def clear_margins(self):
        for key in ("left", "right", "top", "bottom"):
            self.vars[key].set("0")

    def mirror_margins(self):
        self.vars["right"].set(self.vars["left"].get())
        self.vars["bottom"].set(self.vars["top"].get())

    def choose_output_folder(self):
        folder = filedialog.askdirectory(parent=self.root, title="选择输出文件夹")
        if folder:
            self.vars["output_folder"].set(folder)

    def reset_output_folder(self):
        self.vars["output_folder"].set(DEFAULTS["output_folder"])

    def open_current_output_folder(self):
        if self._last_output_folders and Path(self._last_output_folders[0]).exists():
            open_folder(self._last_output_folders[0])
            return
        raw = self.vars["output_folder"].get().strip()
        if raw and Path(raw).is_absolute():
            if not open_folder(raw):
                messagebox.showinfo("提示", "该输出文件夹尚不存在。", parent=self.root)
            return
        if self.pdf_files:
            folder = resolve_output_folder(self.pdf_files[0], raw)
            if not open_folder(folder):
                open_folder(Path(self.pdf_files[0]).parent)
            return
        messagebox.showinfo("提示", "请先选择 PDF 文件或指定完整输出文件夹路径。", parent=self.root)

    def reset_defaults(self):
        if not messagebox.askyesno("恢复默认", "确定把所有参数恢复为默认值吗？", parent=self.root):
            return
        for key, value in DEFAULTS.items():
            if key == "crop_enabled":
                self.crop_enabled_var.set(bool(value))
            elif key == "fit_rotated":
                self.fit_rotated_var.set(bool(value))
            elif key == "grayscale":
                self.grayscale_var.set(bool(value))
            elif key == "scan_enabled":
                self.scan_enabled_var.set(bool(value))
            elif key == "scan_mode":
                self.scan_mode_var.set(str(value))
            else:
                self.vars[key].set(str(value))
        for k, b in self.main_preset_btns.items():
            b.set_variant("selected" if k == DEFAULTS["scan_mode"] else "normal")
        self.on_setting_change()

    # ---------- 实时版面预览 ----------

    def update_preview(self):
        if not hasattr(self, "preview_label"):
            return
        try:
            layout = read_layout(self.get_settings())
            dpi = int(round(layout["grayscale_dpi"]))
            if layout["scan_enabled"]:
                mode_name = SCAN_PRESETS[layout["scan_mode"]][0]
                mode_text = f"扫描增强·{mode_name}（去底{int(layout['scan_bleach'])}/对比{int(layout['scan_contrast'])} | ≈{dpi} DPI）"
            elif layout["grayscale"]:
                mode_text = f"普通灰度 zoom={self._fmt_num(layout['grayscale_zoom'])}（≈{dpi} DPI）"
            else:
                mode_text = "纯矢量原色无损"

            if not layout["crop_enabled"]:
                self.preview_label.configure(
                    text=(
                        f"版面模式：保持原页面尺寸（不裁剪，不跳过任何页）\n"
                        f"输出模式：{mode_text}\n"
                        f"旋转角度：{self._fmt_num(layout['angle'])}°  |  等比缩放：{self._fmt_num(layout['zoom_percent'])}%"
                    ),
                    fg=THEME["ink_primary"],
                )
                cv = self.preview_canvas
                cv.delete("all")
                cv.create_rectangle(45, 22, 245, 126, fill=THEME["bg_card"], outline=THEME["crimson"], width=1.5)
                cv.create_text(145, 74, text="保持原页尺寸\n直接转换", fill=THEME["ink_primary"], font=(UI_FONT, 11, "bold"), justify="center")
                return

            if not layout["has_source_dims"]:
                self.preview_label.configure(
                    text=(
                        f"版面模式：整页适配最终画布（裁剪留空，不跳过任何页）\n"
                        f"输出模式：{mode_text}\n"
                        f"等比倍率：{self._fmt_num(layout['zoom_percent'])}%  |  旋转：{self._fmt_num(layout['angle'])}°（{'防裁切外接框' if layout['fit_rotated'] else '原比例旋转'}）\n"
                        f"最终画布：{layout['canvas_width']:.3f} × {layout['canvas_height']:.3f} cm"
                    ),
                    fg=THEME["ink_primary"],
                )
                cv = self.preview_canvas
                cv.delete("all")
                box_w, box_h, pad = int(cv["width"]), int(cv["height"]), 16
                cw, ch = layout["canvas_width"], layout["canvas_height"]
                k = min((box_w - 2 * pad) / cw, (box_h - 2 * pad) / ch)
                ox, oy = (box_w - cw * k) / 2, (box_h - ch * k) / 2
                cv.create_rectangle(ox, oy, ox + cw * k, oy + ch * k, fill="#FFFDF9", outline=THEME["ink_secondary"], width=1.5)
                if any(layout[m] > 0 for m in ("left", "right", "top", "bottom")):
                    cv.create_rectangle(
                        ox + layout["left"] * k, oy + layout["top"] * k,
                        ox + (cw - layout["right"]) * k, oy + (ch - layout["bottom"]) * k,
                        outline=THEME["border_mid"], dash=(3, 3), width=1,
                    )
                cv.create_text(box_w // 2, box_h // 2, text="整页按画布\n与倍率适配", fill=THEME["crimson"], font=(UI_FONT, 10, "bold"), justify="center")
                return

            overflow_note = "\n注意：当前放大后超出画布，导出时边缘会被裁切。" if layout["overflows_canvas"] else ""
            color = THEME["warning"] if layout["overflows_canvas"] else THEME["success"]
            self.preview_label.configure(
                text=(
                    f"版面模式：中心裁剪 + 统一画布（源页更小时自动整页适配）\n"
                    f"输出模式：{mode_text}\n"
                    f"最终缩放比例：{layout['scale'] * 100:.2f}%（倍率 {self._fmt_num(layout['zoom_percent'])}%）\n"
                    f"旋转角度：{self._fmt_num(layout['angle'])}°（{'防裁切外接框' if layout['fit_rotated'] else '原比例旋转'}）\n"
                    f"最终画布：{layout['canvas_width']:.3f} × {layout['canvas_height']:.3f} cm"
                    f"{overflow_note}"
                ),
                fg=color,
            )
            self.draw_preview_diagram(layout)
        except Exception as exc:
            self.preview_label.configure(text=f"参数需要检查：{exc}", fg=THEME["danger_fg"])
            self.preview_canvas.delete("all")

    def draw_preview_diagram(self, layout):
        cv = self.preview_canvas
        cv.delete("all")
        box_w, box_h, pad = int(cv["width"]), int(cv["height"]), 16
        display_w = max(layout["canvas_width"], layout["bound_width"] * 0.99)
        display_h = max(layout["canvas_height"], layout["bound_height"] * 0.99)
        cw, ch = layout["canvas_width"], layout["canvas_height"]
        k = min((box_w - 2 * pad) / display_w, (box_h - 2 * pad) / display_h)
        ox, oy = (box_w - cw * k) / 2, (box_h - ch * k) / 2
        cv.create_rectangle(ox, oy, ox + cw * k, oy + ch * k, fill="#FFFDF9", outline=THEME["ink_secondary"], width=1.5)
        if any(layout[m] > 0 for m in ("left", "right", "top", "bottom")):
            cv.create_rectangle(
                ox + layout["left"] * k, oy + layout["top"] * k,
                ox + (cw - layout["right"]) * k, oy + (ch - layout["bottom"]) * k,
                outline=THEME["border_mid"], dash=(3, 3), width=1,
            )
        cx, cy = ox + layout["center_x_cm"] * k, oy + layout["center_y_cm"] * k
        hw, hh = (layout["content_width"] * k) / 2, (layout["content_height"] * k) / 2
        rad = math.radians(layout["angle"])
        cos_a, sin_a = math.cos(rad), math.sin(rad)
        pts = []
        for dx, dy in [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]:
            pts.extend([cx + dx * cos_a - dy * sin_a, cy + dx * sin_a + dy * cos_a])
        if layout["overflows_canvas"]:
            fill_c, out_c = "#F7E1D3", THEME["warning"]
        elif layout["scan_enabled"]:
            fill_c, out_c = "#FBF8F3", THEME["ink_primary"]
        elif layout["grayscale"]:
            fill_c, out_c = "#E6DFD5", "#5C4738"
        else:
            fill_c, out_c = THEME["crimson_soft"], THEME["crimson"]
        cv.create_polygon(pts, fill=fill_c, outline=out_c, width=1.5)
        tx, ty = cx - (-hh) * sin_a, cy + (-hh) * cos_a
        cv.create_oval(tx - 2.5, ty - 2.5, tx + 2.5, ty + 2.5, fill=THEME["crimson"], outline="")
        cv.create_line(cx - 4, cy, cx + 4, cy, fill=out_c)
        cv.create_line(cx, cy - 4, cx, cy + 4, fill=out_c)

    # ---------- 滚动 & 文件队列 ----------

    def on_frame_configure(self, _e=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def on_canvas_configure(self, event):
        if event.width != self._last_canvas_width:
            self._last_canvas_width = event.width
            self.canvas.itemconfigure(self.window_id, width=event.width)

    def _on_linux_scroll_up(self, _e=None):
        if self.active_tab == "crop":
            self.canvas.yview_scroll(-1, "units")

    def _on_linux_scroll_down(self, _e=None):
        if self.active_tab == "crop":
            self.canvas.yview_scroll(1, "units")

    def on_mousewheel(self, event):
        if self.active_tab != "crop" or not getattr(event, "delta", 0):
            return
        delta = int(-1 * event.delta) if sys.platform == "darwin" else int(-1 * (event.delta / 120))
        if delta == 0:
            delta = -1 if event.delta > 0 else 1
        self.canvas.yview_scroll(delta, "units")

    def refresh_file_list(self):
        self.file_listbox.delete(0, tk.END)
        for p in self.pdf_files:
            path = Path(p)
            self.file_listbox.insert(tk.END, f"  {path.name}   ({path.parent})")
        count = len(self.pdf_files)
        self.file_label.configure(text=f"བདམས་ཟིན། 已选择 {count} 个 PDF 文件" if count else "尚未选择文件")

    def choose_files(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="添加一个或多个 PDF 文件", filetypes=[("PDF 文件", "*.pdf *.PDF")])
        if not paths:
            return
        existing = set(self.pdf_files)
        for p in paths:
            if p not in existing:
                self.pdf_files.append(p)
                existing.add(p)
        self.refresh_file_list()

    def remove_selected_files(self):
        for idx in reversed(list(self.file_listbox.curselection())):
            del self.pdf_files[idx]
        self.refresh_file_list()

    def move_selected(self, direction):
        selected = list(self.file_listbox.curselection())
        if not selected:
            return
        if (direction < 0 and selected[0] == 0) or (direction > 0 and selected[-1] == len(self.pdf_files) - 1):
            return
        indices = selected if direction < 0 else list(reversed(selected))
        new_sel = []
        for idx in indices:
            t = idx + direction
            self.pdf_files[idx], self.pdf_files[t] = self.pdf_files[t], self.pdf_files[idx]
            new_sel.append(t)
        self.refresh_file_list()
        for idx in new_sel:
            self.file_listbox.selection_set(idx)

    def clear_files(self):
        self.pdf_files = []
        self.refresh_file_list()

    # ---------- 后台线程批处理 ----------

    def request_stop(self):
        if self.is_processing:
            self._stop_event.set()
            self.status_label.configure(text="正在停止，等待当前页结束……")
            self.stop_button.configure(state="disabled")

    def start_processing(self):
        if self.is_processing:
            return
        if fitz is None:
            messagebox.showerror("缺少组件", "请运行：python3 -m pip install --upgrade pymupdf", parent=self.root)
            return
        if not self.pdf_files:
            messagebox.showwarning("提示", "请先添加 PDF 文件。", parent=self.root)
            return
        settings = self.get_settings()
        try:
            layout = read_layout(settings)
        except Exception as exc:
            messagebox.showerror("参数错误", str(exc), parent=self.root)
            return
        if layout["scan_enabled"] and (cv2 is None or np is None):
            messagebox.showerror("缺少去底组件", "请先运行：\npython3 -m pip install opencv-python numpy", parent=self.root)
            return
        if not settings["output_folder"]:
            settings["output_folder"] = DEFAULTS["output_folder"]
            self.vars["output_folder"].set(settings["output_folder"])
        save_settings(settings)

        self._stop_event.clear()
        self.is_processing = True
        self.start_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.progress.configure(maximum=100, value=0)
        self.status_label.configure(text="正在启动后台处理……")

        threading.Thread(
            target=self._run_batch_worker,
            args=(list(self.pdf_files), settings, layout),
            daemon=True,
        ).start()

    def _run_batch_worker(self, files, settings, layout):
        success_records, stopped_records, failed_records, output_folders = [], [], [], []
        total_files = len(files)
        for index, pdf_path in enumerate(files, start=1):
            name = Path(pdf_path).name
            if self._stop_event.is_set():
                stopped_records.append(f"{name}：未开始（已停止）")
                continue

            def on_page(page_num, total_pages, idx=index, fname=name):
                pct = ((idx - 1) + (page_num / max(1, total_pages))) / total_files * 100
                self.root.after(0, lambda p=pct, msg=f"文件 {idx}/{total_files}（第 {page_num}/{total_pages} 页）：{fname}": self._update_progress(p, msg))

            try:
                out_path, page_count, skipped, fallback = process_pdf(pdf_path, settings, layout, progress_cb=on_page, stop_event=self._stop_event)
                f_str = str(out_path.parent)
                if f_str not in output_folders:
                    output_folders.append(f_str)
                line = f"{name} → {out_path.name}（成功 {page_count} 页）"
                if fallback:
                    line += f"；整页适配页码：{', '.join(map(str, fallback))}"
                if skipped:
                    line += f"；已自动跳过页码：{', '.join(map(str, skipped))}"
                success_records.append(line)
            except UserStopped as exc:
                stopped_records.append(f"{name}：{exc}")
            except Exception as exc:
                failed_records.append(f"{name}：{exc}")

            self.root.after(0, lambda p=index / total_files * 100: self.progress.configure(value=p))

        self.root.after(0, self._finish_batch, layout, success_records, stopped_records, failed_records, output_folders)

    def _update_progress(self, percent, text):
        self.progress.configure(value=percent)
        self.status_label.configure(text=text)

    def _finish_batch(self, layout, success_records, stopped_records, failed_records, output_folders):
        self._last_output_folders = output_folders
        self.is_processing = False
        self.start_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.status_label.configure(text=f"完成：成功 {len(success_records)}，停止 {len(stopped_records)}，失败/全跳过 {len(failed_records)}")

        dpi = int(round(layout["grayscale_dpi"]))
        if not layout["crop_enabled"]:
            crop_str = "保持原页尺寸"
        elif layout["has_source_dims"]:
            crop_str = "裁剪排版（不足自动整页适配）"
        else:
            crop_str = "整页适配画布"
        if layout["scan_enabled"]:
            mode_str = f"扫描增强·{SCAN_PRESETS[layout['scan_mode']][0]}（≈{dpi} DPI）"
        elif layout["grayscale"]:
            mode_str = f"普通灰度（≈{dpi} DPI）"
        else:
            mode_str = "纯矢量"
        has_error_or_stop = bool(stopped_records or failed_records)
        if not has_error_or_stop and success_records:
            self.status_label.configure(text="Ta Shi De Lek")
            self._show_success_toast(output_folders)
            return

        report = [
            f"处理完成！（{crop_str} | {mode_str} | 旋转：{self._fmt_num(layout['angle'])}° | 缩放：{self._fmt_num(layout['zoom_percent'])}%）",
            "", "【成功导出的文件】", *(success_records or ["无"]),
            "", "【已停止的文件】", *(stopped_records or ["无"]),
            "", "【失败或全部跳过的文件】", *(failed_records or ["无"]),
        ]
        self.show_report("\n".join(report), output_folders)

    def _show_success_toast(self, output_folders):
        win = tk.Toplevel(self.root)
        win.title("完成")
        win.geometry("360x170")
        win.resizable(False, False)
        win.configure(bg=THEME["bg_card"])
        win.transient(self.root)

        wrap = tk.Frame(win, bg=THEME["bg_card"], padx=24, pady=22)
        wrap.pack(fill="both", expand=True)

        tk.Label(
            wrap,
            text="བཀྲ་ཤིས་བདེ་ལེགས། འཕྲིན་ལས་རྒྱས།",
            bg=THEME["bg_card"],
            fg=THEME["crimson"],
            font=(UI_FONT, 20, "bold"),
        ).pack(pady=(6, 18))

        btn_row = tk.Frame(wrap, bg=THEME["bg_card"])
        btn_row.pack(fill="x")
        if output_folders:
            BigButton(
                btn_row,
                text="ཁ་འབྱེད། 打开文件夹",
                variant="accent",
                padx=14,
                pady=7,
                bg=THEME["bg_card"],
                command=lambda: open_folder(output_folders[0]),
            ).pack(side="left")
        BigButton(
            btn_row,
            text="ཆོག 确定",
            variant="primary",
            padx=20,
            pady=7,
            bg=THEME["bg_card"],
            command=win.destroy,
        ).pack(side="right")

    def show_report(self, report, output_folders):
        win = tk.Toplevel(self.root)
        win.title("批量处理结果")
        win.geometry("760x540")
        win.configure(bg=THEME["bg_app"])
        win.transient(self.root)
        frame = tk.Frame(win, bg=THEME["bg_app"], padx=18, pady=16)
        frame.pack(fill="both", expand=True)

        card = Card(frame, title="སྙན་ཐོ། 处理报告", padx=12, pady=12)
        card.pack(fill="both", expand=True)
        text_frame = tk.Frame(card.inner, bg=THEME["bg_card"])
        text_frame.pack(fill="both", expand=True)
        tw = tk.Text(
            text_frame, wrap="word", font=(UI_FONT, 10),
            bg=THEME["bg_subtle"], fg=THEME["ink_primary"],
            relief="flat", bd=0, highlightthickness=0, padx=10, pady=10,
        )
        sc = ttk.Scrollbar(text_frame, orient="vertical", command=tw.yview, style=self._scrollbar_style)
        tw.configure(yscrollcommand=sc.set)
        tw.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")
        tw.insert("1.0", report)
        tw.configure(state="disabled")

        btn_row = tk.Frame(frame, bg=THEME["bg_app"])
        btn_row.pack(fill="x", pady=(14, 0))

        def copy_report():
            win.clipboard_clear()
            win.clipboard_append(report)
            copy_btn.configure(text="བཤུས་ཟིན། 已复制 ✓")

        copy_btn = BigButton(btn_row, text="འདྲ་བཤུས། 复制结果", variant="accent", padx=18, pady=8, bg=THEME["bg_app"], command=copy_report)
        copy_btn.pack(side="left")
        if output_folders:
            BigButton(btn_row, text="ཁ་འབྱེད། 打开文件夹", padx=18, pady=8, bg=THEME["bg_app"], command=lambda: open_folder(output_folders[0])).pack(side="left", padx=(10, 0))
        BigButton(btn_row, text="སྒོ་བརྒྱབ། 关闭", variant="primary", padx=20, pady=8, bg=THEME["bg_app"], command=win.destroy).pack(side="right")

    def on_close(self):
        if self.is_processing or self.booklet_processing or self.txt_processing:
            messagebox.showwarning("请稍候", "当前有后台任务正在处理，请先停止或等待完成。", parent=self.root)
            return
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        if self._save_job is not None:
            self.root.after_cancel(self._save_job)
        save_settings(self.get_settings())
        self.root.destroy()


def main():
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                import ctypes
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    if fitz is None:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("缺少 PyMuPDF", "请打开终端运行：\npython3 -m pip install --upgrade pymupdf")
        root.destroy()
        return
    root = tk.Tk()
    PDFTool(root)
    root.mainloop()


if __name__ == "__main__":
    main()
