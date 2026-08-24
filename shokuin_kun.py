#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
職印くん — macOS / Windows 対応の職印・日付印ジェネレーター。

Akihiro Hashi 氏の Windows 向けフリーソフト「職印くん32」の再現版
(Copyright (C) 1994, 2008, Akihiro Hashi, http://www.bossa-hashi.com/).
本プログラムは原作者・原著作権者とは無関係の独自実装であり、
機能・見栄えを「忠実に再現すること」を目指したクローンです。

実行 (Python 3, Tk 8.6+, Pillow 必須):
    python3 shokuin_kun.py
"""

import math
import os
import json
import datetime
import sys

from PIL import Image, ImageDraw

try:
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox, colorchooser
except Exception as e:  # pragma: no cover
    raise SystemExit(
        "tkinter が使えません。python.org 版 Python または `brew install python-tk` が必要です。\n"
        f"({e})"
    )

from seal_common import (
    app_config_path,
    app_temp_path,
    bundled_font_path,
    copy_image_to_clipboard,
    enable_windows_dpi_awareness,
    font_supports_text,
    list_cjk_fonts,
    load_cjk_font,
    resource_path,
)


APP_TITLE = "職印くん"
APP_VERSION = "2.0.0"
DEFAULT_COLOR = (192, 0, 0)        # 朱色 (hanko vermilion)
BLACK = (0, 0, 0)

MM_PER_INCH = 25.4

CONFIG_PATH = app_config_path("ShokuinKun")


# --------------------------------------------------------------------------- #
#  Text layer helpers (bold = stroke, italic = shear)
# --------------------------------------------------------------------------- #
def _text_layer(text, font, fill, bold=False, italic=False, padding=8):
    bbox = font.getbbox(text)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    if w <= 0 or h <= 0:
        return None
    layer = Image.new("RGBA", (w + padding * 2, h + padding * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    kw = dict(font=font, fill=fill)
    if bold:
        kw.update(stroke_width=max(1, int(font.size * 0.04)), stroke_fill=fill)
    d.text((padding - bbox[0], padding - bbox[1]), text, **kw)
    if italic:
        shear = 0.30
        w2 = layer.width
        h2 = layer.height
        # horizontal shear
        mtx = (1, shear, -shear * h2 * 0.5, 0, 1, 0)
        layer = layer.transform((w2 + int(h2 * shear), h2), Image.AFFINE, mtx, resample=Image.BICUBIC)
    return layer


def draw_centered_text(img, text, center, font, fill, max_w, bold=False, italic=False):
    """Draw `text` horizontally and upright, centered on `center`.

    Matches the original 職印くん32 layout, where every label is upright
    (font escapement = 0°) — none of the text follows the circle. If the
    rendered text is wider than `max_w` it is scaled down to fit the band.
    """
    if not text:
        return
    layer = _text_layer(text, font, fill, bold=bold, italic=italic, padding=10)
    if layer is None:
        return
    if layer.width > max_w:
        scale = max_w / layer.width
        layer = layer.resize(
            (max(1, int(layer.width * scale)), max(1, int(layer.height * scale))),
            Image.LANCZOS)
    cx, cy = center
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


def draw_centered_text_vertical(img, text, center, font, fill, max_h, bold=False, italic=False):
    """Draw `text` stacked vertically (each char upright, top→bottom), centered on
    `center`. Used for simple recognition seals (surname only). Scales down if the
    stack is taller than `max_h`."""
    if not text:
        return
    chars = [_text_layer(c, font, fill, bold=bold, italic=italic, padding=6) for c in text]
    chars = [c for c in chars if c is not None]
    if not chars:
        return
    total_h = sum(c.height for c in chars)
    max_w = max(c.width for c in chars)
    layer = Image.new("RGBA", (max_w, total_h), (0, 0, 0, 0))
    y = 0
    for c in chars:
        layer.alpha_composite(c, ((max_w - c.width) // 2, y))
        y += c.height
    if layer.height > max_h:
        scale = max_h / layer.height
        layer = layer.resize((max(1, int(layer.width * scale)), max(1, int(layer.height * scale))),
                             Image.LANCZOS)
    cx, cy = center
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


# --------------------------------------------------------------------------- #
#  Date formatting
# --------------------------------------------------------------------------- #
_WAREKI = [
    (datetime.date(2019, 5, 1), "令和"),
    (datetime.date(1989, 1, 8), "平成"),
    (datetime.date(1926, 12, 25), "昭和"),
    (datetime.date(1912, 7, 30), "大正"),
    (datetime.date(1868, 1, 25), "明治"),
]


def to_wareki(year, month, day):
    value = datetime.date(year, month, day)
    for boundary, name in _WAREKI:
        if value >= boundary:
            era_year = year - boundary.year + 1
            year_text = "元" if era_year == 1 else str(era_year)
            return f"{name}{year_text}.{month}.{day}"
    return f"{year}.{month}.{day}"


def format_date(cfg):
    y, m, dd = cfg["year"], cfg["month"], cfg["day"]
    if cfg.get("era") == "和暦":
        return to_wareki(y, m, dd)
    return f"{y}.{m:02d}.{dd:02d}"


# --------------------------------------------------------------------------- #
#  Seal rendering
# --------------------------------------------------------------------------- #
SS = 4  # supersample factor for anti-aliasing


def render_seal(cfg, dpi=600, max_out=None):
    """Render the seal matching the original 職印くん32: an outer frame (circle or
    square), divider lines between rows, and upright (un-rotated) text.

    Active rows are collected top→bottom (department, date, name) and laid out
    dynamically — one row centred, two rows split top/bottom, three rows at the
    original EMF proportions. ``cfg["shape"]`` selects circle vs square frame;
    the text layout is shared. Geometry ratios come from the original EMF
    (15 mm reference): frame half-size 7.36 mm, three-row offsets ±4.15 mm,
    label font height 2.6 mm (date 2.7 mm)."""
    diam_mm = float(cfg["diameter_mm"])
    diam_px = diam_mm / MM_PER_INCH * dpi * SS
    lw_mm = float(cfg.get("line_width_mm", 2)) / 10.0  # stored in 0.1mm units
    lw_px = max(1.0, lw_mm / MM_PER_INCH * dpi * SS)
    shape = cfg.get("shape", "circle")

    size = int(diam_px * 1.02)                  # ~0.14 mm margin, as in the original
    img = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    cx = cy = size / 2
    fill = tuple(int(value) for value in cfg["color"]) + (255,)
    draw = ImageDraw.Draw(img)
    w = int(round(lw_px))
    fpath = cfg.get("font_path")
    bold = cfg.get("bold", False)
    italic = cfg.get("italic", False)

    # outer frame + optional inner frame
    half = diam_px * (7.36 / 15.0)              # frame half-size (circle radius / square half-side)
    if shape == "square":
        draw.rectangle([cx - half, cy - half, cx + half, cy + half], outline=fill, width=w)
    else:
        draw.ellipse([cx - half, cy - half, cx + half, cy + half], outline=fill, width=w)

    content_half = half
    if cfg.get("double_circle", False):
        inset = max(w * 2.4, diam_px * 0.018)
        content_half = max(half * 0.85, half - inset)
        bounds = [
            cx - content_half,
            cy - content_half,
            cx + content_half,
            cy + content_half,
        ]
        if shape == "square":
            draw.rectangle(bounds, outline=fill, width=w)
        else:
            draw.ellipse(bounds, outline=fill, width=w)

    if shape == "square":

        def x_extent(yoff):
            return cx - content_half, cx + content_half
    else:

        def x_extent(yoff):
            chord = math.sqrt(max(content_half * content_half - yoff * yoff, 0))
            return cx - chord, cx + chord

    # active rows, top→bottom: (text, font-height-mm)
    rows = []
    dept = cfg.get("department", "")
    if dept and cfg.get("show_dept", True):
        rows.append((dept, 2.6))
    if cfg.get("show_date", True):
        try:
            dstr = format_date(cfg)
        except Exception:
            dstr = f"{cfg.get('year')}.{cfg.get('month'):02d}.{cfg.get('day'):02d}"
        rows.append((dstr, 2.7))
    name = cfg.get("name", "")
    if name:
        rows.append((name, 2.6))

    n = len(rows)
    if n == 1:
        ys = [0.0]
    elif n == 2:
        ys = [-0.22, 0.22]
    elif n >= 3:
        ys = [-0.277, 0.0, 0.277]
    else:
        ys = []

    # divider lines between consecutive rows
    for i in range(n - 1):
        yoff = (ys[i] + ys[i + 1]) / 2 * diam_px
        x0, x1 = x_extent(yoff)
        draw.line([x0, cy + yoff, x1, cy + yoff], fill=fill, width=w)

    # text rows
    band_w = 2 * content_half * 0.88
    for (text, fs_mm), yoff in zip(rows, ys):
        font = load_cjk_font(fpath, int(diam_px * (fs_mm / 15.0)), text)
        draw_centered_text(img, text, (cx, cy + yoff * diam_px), font, fill, band_w, bold, italic)

    # downscale (anti-alias)
    out = img.resize((max(1, size // SS), max(1, size // SS)), Image.LANCZOS)
    if max_out:
        scale = min(1.0, max_out / max(out.width, out.height))
        if scale < 1.0:
            out = out.resize((max(1, int(out.width * scale)), max(1, int(out.height * scale))),
                             Image.LANCZOS)
    return out


def render_seal_on_white(cfg, dpi=600, max_out=None):
    """Composite seal onto an opaque white background — used only for formats
    without alpha (JPEG/BMP). Clipboard copy and PNG export keep the seal
    transparent via :func:`render_seal`."""
    seal = render_seal(cfg, dpi=dpi, max_out=max_out)
    bg = Image.new("RGBA", seal.size, (255, 255, 255, 255))
    return Image.alpha_composite(bg, seal)


def _checkerboard(size, cell=10, light=(255, 255, 255), dark=(214, 214, 214)):
    """Checkerboard background used by the preview to visualise transparency."""
    bg = Image.new("RGB", (size, size), light)
    d = ImageDraw.Draw(bg)
    for y in range(0, size, cell):
        for x in range(0, size, cell):
            if ((x // cell) + (y // cell)) % 2:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=dark)
    return bg


def render_name_seal(cfg, dpi=600, max_out=None):
    """Simple recognition seal: one frame (circle or square) + the surname stacked
    vertically and centred (楷書 認印 style). ``cfg["shape"]`` selects the frame;
    ``cfg["rotation"]`` tilts the whole seal in degrees (+ = clockwise, "お辞儀").
    Font size scales with the number of characters so 1–3 character surnames all
    fill the frame nicely."""
    diam_mm = float(cfg["diameter_mm"])
    diam_px = diam_mm / MM_PER_INCH * dpi * SS
    lw_mm = float(cfg.get("line_width_mm", 2)) / 10.0  # stored in 0.1mm units
    lw_px = max(1.0, lw_mm / MM_PER_INCH * dpi * SS)
    shape = cfg.get("shape", "circle")

    size = int(diam_px * (1.02 if shape == "circle" else 1.45))
    img = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    cx = cy = size / 2
    fill = tuple(cfg["color"]) + (255,)
    half = diam_px * (7.36 / 15.0)
    w = int(round(lw_px))
    draw = ImageDraw.Draw(img)
    if shape == "square":
        draw.rectangle([cx - half, cy - half, cx + half, cy + half], outline=fill, width=w)
    else:
        draw.ellipse([cx - half, cy - half, cx + half, cy + half], outline=fill, width=w)

    name = cfg.get("name", "")
    if name:
        fs = int(diam_px * 0.70 / max(len(name), 1))
        font = load_cjk_font(cfg.get("font_path"), fs, name)
        draw_centered_text_vertical(img, name, (cx, cy), font, fill, diam_px * 0.80,
                                    bold=cfg.get("bold", False), italic=cfg.get("italic", False))

    try:
        rot = float(cfg.get("rotation", 0) or 0)
    except (TypeError, ValueError):
        rot = 0.0
    if rot:
        # rotate about the seal centre with a FIXED canvas (expand=False): the
        # output stays the same size regardless of angle, so the preview frame
        # never grows/shrinks. Rotated corners that leave the canvas are clipped.
        img = img.rotate(rot, resample=Image.BICUBIC)

    out = img.resize((max(1, img.width // SS), max(1, img.height // SS)), Image.LANCZOS)
    if max_out:
        scale = min(1.0, max_out / max(out.width, out.height))
        if scale < 1.0:
            out = out.resize((max(1, int(out.width * scale)), max(1, int(out.height * scale))),
                             Image.LANCZOS)
    return out


# --------------------------------------------------------------------------- #
#  GUI
# --------------------------------------------------------------------------- #

class ShokuinApp:
    PREVIEW_PX = 320
    DEFAULTS = dict(
        department="総務部",
        name="山田",
        year=datetime.date.today().year,
        month=datetime.date.today().month,
        day=datetime.date.today().day,
        lock_date=False,
        show_dept=True,
        show_date=True,
        double_circle=True,
        diameter_mm=15,
        shape="circle",         # circle | square
        line_width_mm=2,        # 0.2mm
        era="西暦",
        bold=False,
        italic=False,
        color=DEFAULT_COLOR,
    )
    PRESETS = {
        "日付認印": ("丸型", "15", True,  True),   # 部署 + 日付 + 氏名
        "所属認印": ("丸型", "12", True,  False),  # 部署 + 氏名
        "銀行印":   ("丸型", "12", False, False),  # 氏名のみ
        "訂正印":   ("角型", "6",  False, False),  # 氏名のみ (小)
        "実印":     ("丸型", "15", False, False),  # 氏名のみ
    }

    def __init__(self, root):
        self.root = root
        self.root.title(APP_TITLE)
        self.root.minsize(780, 500)
        self.root.geometry("820x520")
        try:
            self._window_icon = tk.PhotoImage(
                file=str(resource_path("assets", "icons", "ShokuinKun.png"))
            )
            self.root.iconphoto(True, self._window_icon)
        except tk.TclError:
            self._window_icon = None

        self.fonts = list_cjk_fonts()
        self.cfg = dict(self.DEFAULTS)
        self.cfg["font_path"] = self.fonts[0][1] if self.fonts else None
        self._restoring = True
        self._save_after = None

        self._build_ui()
        self._restore_config()
        if not self.v_lock.get():
            self._set_today_values()
        self.cfg = self._collect()
        self._restoring = False
        self._refresh_preview()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        modifier = "Command" if sys.platform == "darwin" else "Control"
        self.root.bind(f"<{modifier}-Return>", self.on_copy)
        self.root.bind(f"<{modifier}-s>", self.on_save)
        self.root.after_idle(self.name_entry.focus_set)

    # ----- persisted settings -----
    def _on_close(self):
        self._persist_config()
        self.root.destroy()

    def _persist_config(self):
        data = dict(self.cfg)
        data.pop("font_path", None)
        data["font"] = self.v_font.get()
        data["dpi"] = self.v_dpi.get()
        data["color"] = list(self.cfg["color"])
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            temporary = CONFIG_PATH.with_suffix(".tmp")
            with open(temporary, "w", encoding="utf-8") as config_file:
                json.dump(data, config_file, ensure_ascii=False, indent=2)
            os.replace(temporary, CONFIG_PATH)
        except OSError:
            pass

    def _restore_config(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as config_file:
                d = json.load(config_file)
        except (OSError, ValueError, TypeError):
            return
        if not isinstance(d, dict):
            return
        def set_value(variable, value):
            try:
                variable.set(value)
            except (TypeError, ValueError, tk.TclError):
                pass

        set_value(self.v_year, str(d.get("year", self.v_year.get())))
        set_value(self.v_month, str(d.get("month", self.v_month.get())))
        set_value(self.v_day, str(d.get("day", self.v_day.get())))
        set_value(self.v_dept, d.get("department", self.v_dept.get()))
        set_value(self.v_name, d.get("name", self.v_name.get()))
        _dm = d.get("diameter_mm")
        if _dm is not None:
            try:
                _dm = float(_dm)
                set_value(self.v_diam, str(int(_dm)) if _dm == int(_dm) else str(_dm))
            except (TypeError, ValueError):
                pass
        try:
            set_value(self.v_lw, float(d.get("line_width_mm", self.v_lw.get())))
        except (TypeError, ValueError, tk.TclError):
            pass
        if d.get("era") in ("西暦", "和暦"):
            set_value(self.v_era, d["era"])
        if "shape" in d:
            set_value(self.v_shape, "角型" if d["shape"] == "square" else "丸型")
        for key, var in (("double_circle", self.v_double), ("show_dept", self.v_show_dept),
                         ("show_date", self.v_show_date), ("lock_date", self.v_lock),
                         ("bold", self.v_bold), ("italic", self.v_italic)):
            if key in d:
                set_value(var, bool(d[key]))
        c = d.get("color")
        if isinstance(c, list) and len(c) == 3:
            try:
                self.v_color = [max(0, min(255, int(x))) for x in c]
                self.color_swatch.config(background=self._rgb_hex(self.v_color))
            except (TypeError, ValueError):
                pass
        fname = d.get("font")
        if fname and fname in [n for n, _ in self.fonts]:
            set_value(self.v_font, fname)
        if "dpi" in d:
            try:
                dpi = int(d["dpi"])
                if dpi in (150, 300, 600, 1200):
                    set_value(self.v_dpi, dpi)
            except (TypeError, ValueError):
                pass

    # ----- layout -----
    def _build_ui(self):
        main = ttk.Frame(self.root, padding=16)
        main.pack(fill="both", expand=True)

        # preview (left)
        left = ttk.Frame(main)
        left.pack(side="left", fill="both")
        ttk.Label(left, text="プレビュー", font=("", 12, "bold")).pack(anchor="w", pady=(0, 8))
        self.preview_lbl = tk.Label(
            left,
            anchor="center",
            relief="solid",
            borderwidth=1,
            background="#f0f0f0",
            width=self.PREVIEW_PX,
            height=self.PREVIEW_PX,
        )
        self.preview_lbl.pack()
        self.status = tk.Label(
            left,
            text="",
            width=44,
            height=2,
            wraplength=self.PREVIEW_PX,
            anchor="nw",
            justify="left",
            borderwidth=0,
            background=self.root.cget("background"),
        )
        self.status.pack(anchor="w", pady=(8, 0))

        # controls (right)
        right = ttk.Frame(main)
        right.pack(side="left", fill="both", expand=True, padx=(18, 0))
        ttk.Label(right, text="部署・日付入りの電子職印", font=("", 15, "bold")).pack(anchor="w")
        ttk.Label(right, text="用途に合わせて印面を調整し、透明 PNG としてコピーできます。").pack(
            anchor="w", pady=(2, 10)
        )
        nb = ttk.Notebook(right)
        nb.pack(fill="both", expand=True)

        self._tab_basic(nb)
        self._tab_shape(nb)
        self._tab_font(nb)
        self._tab_other(nb)

        # action buttons
        bar = ttk.Frame(right, padding=(0, 8, 0, 0))
        bar.pack(fill="x")
        bar.columnconfigure(0, weight=1)
        self.copy_button = ttk.Button(
            bar,
            text="印影をコピー",
            command=self.on_copy,
            default="active",
        )
        self.copy_button.grid(row=0, column=0, sticky="ew", padx=(0, 6), ipady=4)
        ttk.Button(bar, text="画像を保存…", command=self.on_save).grid(
            row=0, column=1, sticky="ew", padx=(0, 6), ipady=4
        )
        ttk.Button(bar, text="今日の日付", command=self.set_today).grid(
            row=0, column=2, sticky="ew", ipady=4
        )

        shortcut = "⌘↵ でコピー / ⌘S で保存" if sys.platform == "darwin" else "Ctrl+Enter でコピー / Ctrl+S で保存"
        ttk.Label(right, text=shortcut).pack(anchor="e", pady=(5, 0))

        menubar = tk.Menu(self.root)
        file_menu = tk.Menu(menubar, tearoff=False)
        file_menu.add_command(
            label="画像を保存…",
            command=self.on_save,
            accelerator="⌘S" if sys.platform == "darwin" else "Ctrl+S",
        )
        file_menu.add_separator()
        file_menu.add_command(label="終了", command=self._on_close)
        menubar.add_cascade(label="ファイル", menu=file_menu)
        action_menu = tk.Menu(menubar, tearoff=False)
        action_menu.add_command(
            label="クリップボードにコピー",
            command=self.on_copy,
            accelerator="⌘↵" if sys.platform == "darwin" else "Ctrl+Enter",
        )
        action_menu.add_command(label="今日の日付", command=self.set_today)
        menubar.add_cascade(label="操作", menu=action_menu)
        self.root.config(menu=menubar)

    def _tab_basic(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="基本設定")

        ttk.Label(f, text="日付:").grid(row=0, column=0, sticky="w", pady=4)
        df = ttk.Frame(f); df.grid(row=0, column=1, sticky="w", pady=4)
        self.v_year = tk.StringVar(value=str(self.cfg["year"]))
        self.v_month = tk.StringVar(value=str(self.cfg["month"]))
        self.v_day = tk.StringVar(value=str(self.cfg["day"]))
        ttk.Entry(df, textvariable=self.v_year, width=6).pack(side="left")
        ttk.Label(df, text="年").pack(side="left")
        ttk.Entry(df, textvariable=self.v_month, width=3).pack(side="left")
        ttk.Label(df, text="月").pack(side="left")
        ttk.Entry(df, textvariable=self.v_day, width=3).pack(side="left")
        ttk.Label(df, text="日").pack(side="left")

        self.v_lock = tk.BooleanVar(value=self.cfg["lock_date"])
        ttk.Checkbutton(f, text="常にこの日付を使用する",
                        variable=self.v_lock, command=self._on_change).grid(
            row=1, column=1, sticky="w")

        ttk.Label(f, text="部署:").grid(row=2, column=0, sticky="w", pady=4)
        self.v_dept = tk.StringVar(value=self.cfg["department"])
        ttk.Entry(f, textvariable=self.v_dept, width=24).grid(row=2, column=1, sticky="w", pady=4)

        ttk.Label(f, text="氏名:").grid(row=3, column=0, sticky="w", pady=4)
        self.v_name = tk.StringVar(value=self.cfg["name"])
        self.name_entry = ttk.Entry(f, textvariable=self.v_name, width=24)
        self.name_entry.grid(row=3, column=1, sticky="w", pady=4)

        for ent in (self.v_year, self.v_month, self.v_day, self.v_dept, self.v_name):
            ent.trace_add("write", lambda *_: self._on_change())

    def _tab_shape(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="形状")

        ttk.Label(f, text="用途:").grid(row=0, column=0, sticky="w", pady=4)
        self.v_preset = tk.StringVar(value="日付認印")
        pc = ttk.Combobox(f, textvariable=self.v_preset, state="readonly",
                          values=list(self.PRESETS.keys()) + ["（自由設定）"], width=12)
        pc.grid(row=0, column=1, sticky="w", pady=4)
        pc.bind("<<ComboboxSelected>>", self._on_preset)

        ttk.Label(f, text="形状:").grid(row=1, column=0, sticky="w", pady=4)
        self.v_shape = tk.StringVar(value=self._shape_label(self.cfg.get("shape", "circle")))
        sc = ttk.Combobox(f, textvariable=self.v_shape, state="readonly",
                          values=["丸型", "角型"], width=6)
        sc.grid(row=1, column=1, sticky="w", pady=4)
        sc.bind("<<ComboboxSelected>>", lambda e: self._on_change())

        ttk.Label(f, text="寸法:").grid(row=2, column=0, sticky="w", pady=4)
        self.v_diam = tk.StringVar(value=str(self.cfg["diameter_mm"]))
        sizes = ["6", "9", "10.5", "12", "15", "17", "21", "25", "30"]
        cb = ttk.Combobox(f, textvariable=self.v_diam, values=sizes, width=6)
        cb.grid(row=2, column=1, sticky="w", pady=4)
        ttk.Label(f, text="mm").grid(row=2, column=2, sticky="w", pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_change())
        self.v_diam.trace_add("write", lambda *_: self._on_change())

        self.v_double = tk.BooleanVar(value=self.cfg["double_circle"])
        ttk.Checkbutton(f, text="重円 (二重円)", variable=self.v_double,
                        command=self._on_change).grid(row=3, column=1, sticky="w", pady=4)

        self.v_show_dept = tk.BooleanVar(value=self.cfg["show_dept"])
        ttk.Checkbutton(f, text="部署を表示", variable=self.v_show_dept,
                        command=self._on_change).grid(row=4, column=1, sticky="w", pady=4)

        self.v_show_date = tk.BooleanVar(value=self.cfg["show_date"])
        ttk.Checkbutton(f, text="日付を表示", variable=self.v_show_date,
                        command=self._on_change).grid(row=5, column=1, sticky="w", pady=4)

        ttk.Label(f, text="線の太さ:").grid(row=6, column=0, sticky="w", pady=4)
        lf = ttk.Frame(f); lf.grid(row=6, column=1, sticky="w", pady=4)
        self.v_lw = tk.DoubleVar(value=self.cfg["line_width_mm"])
        sp = ttk.Spinbox(lf, from_=1, to=20, increment=1, textvariable=self.v_lw, width=5)
        sp.pack(side="left")
        ttk.Label(lf, text="(0.1mm 単位)").pack(side="left")
        sp.bind("<<Increment>>", lambda e: self._on_change())
        sp.bind("<<Decrement>>", lambda e: self._on_change())
        self.v_lw.trace_add("write", lambda *_: self._on_change())

    def _on_preset(self, evt=None):
        name = self.v_preset.get()
        if name in self.PRESETS:
            shape_label, diam, show_dept, show_date = self.PRESETS[name]
            self._restoring = True
            try:
                self.v_shape.set(shape_label)
                self.v_diam.set(diam)
                self.v_show_dept.set(show_dept)
                self.v_show_date.set(show_date)
            finally:
                self._restoring = False
        self._on_change()

    @staticmethod
    def _shape_label(shape):
        return "角型" if shape == "square" else "丸型"

    def _tab_font(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="フォント")

        ttk.Label(f, text="フォント:").grid(row=0, column=0, sticky="w", pady=4)
        names = [n for n, _ in self.fonts]
        self.v_font = tk.StringVar(value=self.fonts[0][0] if self.fonts else "")
        cb = ttk.Combobox(f, textvariable=self.v_font, values=names, width=34, state="readonly")
        cb.grid(row=0, column=1, columnspan=2, sticky="w", pady=4)
        cb.bind("<<ComboboxSelected>>", lambda e: self._on_change())

        self.v_bold = tk.BooleanVar(value=self.cfg["bold"])
        self.v_italic = tk.BooleanVar(value=self.cfg["italic"])
        ttk.Checkbutton(f, text="太字", variable=self.v_bold,
                        command=self._on_change).grid(row=1, column=1, sticky="w", pady=4)
        ttk.Checkbutton(f, text="斜体", variable=self.v_italic,
                        command=self._on_change).grid(row=1, column=2, sticky="w", pady=4)

        ttk.Label(f, text="文字色:").grid(row=2, column=0, sticky="w", pady=4)
        cf = ttk.Frame(f); cf.grid(row=2, column=1, columnspan=2, sticky="w", pady=4)
        self.v_color = list(self.cfg["color"])
        self.color_swatch = tk.Label(
            cf,
            width=3,
            relief="solid",
            borderwidth=1,
            background=self._rgb_hex(self.v_color),
        )
        self.color_swatch.pack(side="left", ipady=4)
        ttk.Button(cf, text="色を選択…", command=self.pick_color).pack(side="left", padx=(6, 10))
        ttk.Button(cf, text="朱", width=3,
                   command=lambda: self._set_color(DEFAULT_COLOR)).pack(side="left", padx=3)
        ttk.Button(cf, text="黒", width=3,
                   command=lambda: self._set_color(BLACK)).pack(side="left")

    def _tab_other(self, nb):
        f = ttk.Frame(nb, padding=10)
        nb.add(f, text="その他")

        ttk.Label(f, text="年号:").grid(row=0, column=0, sticky="w", pady=4)
        self.v_era = tk.StringVar(value=self.cfg["era"])
        ec = ttk.Combobox(f, textvariable=self.v_era, values=["西暦", "和暦"], width=6, state="readonly")
        ec.grid(row=0, column=1, sticky="w", pady=4)
        ec.bind("<<ComboboxSelected>>", lambda e: self._on_change())

        ttk.Label(f, text="出力解像度:").grid(row=1, column=0, sticky="w", pady=4)
        self.v_dpi = tk.IntVar(value=600)
        dc = ttk.Combobox(
            f,
            textvariable=self.v_dpi,
            values=[150, 300, 600, 1200],
            width=8,
            state="readonly",
        )
        dc.grid(row=1, column=1, sticky="w", pady=4)
        ttk.Label(f, text="dpi").grid(row=1, column=2, sticky="w", pady=4)
        dc.bind("<<ComboboxSelected>>", lambda e: self._on_change())

        info = (f"職印くん {APP_VERSION} — macOS / Windows 対応。\n"
                "Akihiro Hashi 氏「職印くん32」(C)1994,2008 のクローン。\n"
                "本プログラムは原作者様とは無関係の独自実装です。\n"
                "内蔵フォント: Noto Serif CJK SC (SIL Open Font License 1.1)")
        ttk.Label(f, text=info, foreground="#666", justify="left").grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(16, 0))

    # ----- helpers -----
    @staticmethod
    def _rgb_hex(rgb):
        return "#%02x%02x%02x" % tuple(int(x) for x in rgb)

    def _set_color(self, c):
        self.v_color = [int(value) for value in c]
        self.color_swatch.config(background=self._rgb_hex(self.v_color))
        self._on_change()

    def pick_color(self):
        rgb, _ = colorchooser.askcolor(
            color=self._rgb_hex(self.v_color), parent=self.root, title="文字色"
        )
        if rgb:
            self._set_color(rgb)

    def _set_today_values(self):
        t = datetime.date.today()
        self.v_year.set(str(t.year))
        self.v_month.set(str(t.month))
        self.v_day.set(str(t.day))

    def set_today(self):
        was_restoring = self._restoring
        self._restoring = True
        try:
            self._set_today_values()
        finally:
            self._restoring = was_restoring
        self._on_change()

    def _collect(self):
        try:
            y = int(self.v_year.get()); m = int(self.v_month.get()); d = int(self.v_day.get())
        except (TypeError, ValueError, tk.TclError):
            y, m, d = datetime.date.today().year, 1, 1
        try:
            diam = float(self.v_diam.get())
        except (TypeError, ValueError, tk.TclError):
            diam = 15
        try:
            lw = float(self.v_lw.get())
        except (TypeError, ValueError, tk.TclError):
            lw = 2
        font_path = None
        for n, p in self.fonts:
            if n == self.v_font.get():
                font_path = p
                break
        if font_path is None and self.fonts:
            font_path = self.fonts[0][1]
        return dict(
            department=self.v_dept.get(),
            name=self.v_name.get(),
            year=y, month=m, day=d,
            lock_date=self.v_lock.get(),
            show_dept=self.v_show_dept.get(),
            show_date=self.v_show_date.get(),
            double_circle=self.v_double.get(),
            shape="square" if self.v_shape.get() == "角型" else "circle",
            diameter_mm=max(5, min(60, diam)),
            line_width_mm=max(1, min(20, lw)),
            era=self.v_era.get(),
            bold=self.v_bold.get(),
            italic=self.v_italic.get(),
            color=tuple(self.v_color),
            font_path=font_path,
        )

    def _on_change(self):
        if self._restoring:
            return
        self.cfg = self._collect()
        self._refresh_preview()
        if self._save_after is not None:
            try:
                self.root.after_cancel(self._save_after)
            except ValueError:
                pass
        self._save_after = self.root.after(800, self._persist_config)

    _photo = None  # keep reference

    def _refresh_preview(self):
        cfg = dict(self.cfg)
        # choose dpi so the seal renders close to PREVIEW_PX (crisp, consistent size)
        diam_in = cfg["diameter_mm"] / MM_PER_INCH
        dpi = max(150, min(900, self.PREVIEW_PX / max(diam_in, 0.1) / 1.12))
        seal = render_seal(cfg, dpi=dpi, max_out=self.PREVIEW_PX)
        bg = _checkerboard(self.PREVIEW_PX).convert("RGBA")
        bg.alpha_composite(
            seal,
            ((self.PREVIEW_PX - seal.width) // 2, (self.PREVIEW_PX - seal.height) // 2),
        )
        img = bg.convert("RGB")
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(img)
        self.preview_lbl.config(image=self._photo)
        self._set_status(
            f"{cfg['diameter_mm']:g} mm · {cfg['era']} · {self.v_dpi.get()} dpi 出力"
        )

    def _set_status(self, text):
        self.status.config(text=text)

    def _validate_inputs(self):
        if not self.v_name.get().strip():
            messagebox.showwarning(APP_TITLE, "氏名を入力してください。", parent=self.root)
            self.name_entry.focus_set()
            return False
        if self.v_show_date.get():
            try:
                datetime.date(
                    int(self.v_year.get()), int(self.v_month.get()), int(self.v_day.get())
                )
            except (TypeError, ValueError):
                messagebox.showwarning(
                    APP_TITLE,
                    "日付を正しく入力してください。",
                    parent=self.root,
                )
                return False
        return True

    # ----- actions -----
    def on_copy(self, event=None):
        if not self._validate_inputs():
            return "break"
        cfg = dict(self.cfg)
        dpi = self.v_dpi.get()
        img = render_seal(cfg, dpi=dpi)               # transparent background
        tmp = app_temp_path("ShokuinKun", "shokuin_clip.png")
        img.save(tmp, "PNG")
        try:
            copy_image_to_clipboard(tmp)
            paste_key = "⌘V" if sys.platform == "darwin" else "Ctrl+V"
            self._set_status(
                f"コピーしました。Word / Excel などで {paste_key} を押して貼り付けられます。"
            )
        except Exception as e:
            messagebox.showerror(
                APP_TITLE,
                f"クリップボードへのコピーに失敗しました:\n{e}",
                parent=self.root,
            )
        return "break"

    def on_save(self, event=None):
        if not self._validate_inputs():
            return "break"
        cfg = dict(self.cfg)
        dpi = self.v_dpi.get()
        path = filedialog.asksaveasfilename(
            title="画像を保存",
            defaultextension=".png",
            initialfile="shokuin.png",
            filetypes=[("PNG", "*.png"), ("BMP", "*.bmp"), ("JPEG", "*.jpg")],
            parent=self.root,
        )
        if not path:
            return "break"
        extension = os.path.splitext(path)[1].lower()
        fmt = {".bmp": "BMP", ".jpg": "JPEG", ".jpeg": "JPEG"}.get(extension, "PNG")
        if fmt in ("BMP", "JPEG"):
            img = render_seal_on_white(cfg, dpi=dpi).convert("RGB")   # opaque formats
        else:
            img = render_seal(cfg, dpi=dpi)                            # PNG: transparent
        img.save(path, fmt)
        self._set_status(f"保存しました: {path}")
        return "break"


def self_test():
    today = datetime.date.today()
    test_text = "张伟"
    image = render_seal(
        {
            "department": "人事部",
            "name": test_text,
            "year": today.year,
            "month": today.month,
            "day": today.day,
            "show_dept": True,
            "show_date": True,
            "double_circle": True,
            "diameter_mm": 15,
            "shape": "circle",
            "line_width_mm": 2,
            "era": "和暦",
            "bold": False,
            "italic": False,
            "color": DEFAULT_COLOR,
            "font_path": "/missing/font.ttf",
        },
        dpi=150,
    )
    center = image.crop(
        (image.width // 4, image.height // 4, image.width * 3 // 4, image.height * 3 // 4)
    )
    font = load_cjk_font("/missing/font.ttf", 64, test_text)
    if (
        not os.path.isfile(bundled_font_path())
        or not font_supports_text(font, test_text)
        or center.getchannel("A").getbbox() is None
    ):
        raise RuntimeError("ShokuinKun self-test failed")
    return 0


def main():
    if "--self-test" in sys.argv:
        return self_test()
    enable_windows_dpi_awareness()
    root = tk.Tk()
    try:
        ttk.Style().theme_use("aqua" if sys.platform == "darwin" else "vista")
    except Exception:
        pass
    ShokuinApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
