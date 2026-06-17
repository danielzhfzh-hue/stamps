#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
シンプル印 — 始名のみの認印 / 電子印鑑ジェネレーター（単体アプリ）

丸型 / 角型の枠 + 縦書き氏名のシンプルな電子印鑑を作ります。
フォント・枠の太さ・寸法・文字色を選べ、お辞儀ハンコ（全体を回転）も可能。
背景透過 PNG としてクリップボードへ複写 / 保存できます。

依存: Python 3 + Tkinter (標準) + Pillow
実行:
    python3 simple_seal.py
"""

import os
import sys
import glob
import tempfile
import subprocess

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser
from PIL import Image, ImageDraw, ImageFont

APP_TITLE = "シンプル印 (姓名のみ)"
DEFAULT_COLOR = (192, 0, 0)        # 朱色 (hanko vermilion)
MM_PER_INCH = 25.4
SS = 4  # supersample factor for anti-aliasing


# --------------------------------------------------------------------------- #
#  Fonts
# --------------------------------------------------------------------------- #
def _fc_list_fonts():
    """Enumerate Japanese-capable fonts via fontconfig (mac with brew / linux)."""
    try:
        out = subprocess.run(
            ["fc-list", ":lang=ja", "family", "file"],
            capture_output=True, text=True, check=True
        ).stdout
    except Exception:
        return []
    seen = {}
    for line in out.splitlines():
        if ": " not in line:
            continue
        path, rest = line.split(": ", 1)
        fams = [f.strip() for f in rest.split(",") if f.strip()]
        name = next((f for f in fams if not f.startswith(".")), fams[0] if fams else None)
        if name and path not in seen:
            seen[path] = name
    return [(n, p) for p, n in seen.items()]


def _dir_fonts():
    """Fallback: scan system font directories (Windows has no fc-list)."""
    if sys.platform == "darwin":
        dirs = ["/System/Library/Fonts", "/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
    elif sys.platform.startswith("win"):
        win = os.environ.get("WINDIR", r"C:\Windows")
        dirs = [os.path.join(win, "Fonts"),
                os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts")]
    else:
        dirs = ["/usr/share/fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")]
    out = {}
    for d in dirs:
        if not os.path.isdir(d):
            continue
        for ext in ("ttf", "ttc", "otf"):
            for p in glob.glob(os.path.join(d, "**", "*." + ext), recursive=True):
                nm = os.path.splitext(os.path.basename(p))[0]
                out.setdefault(nm, p)
    return list(out.items())


def list_japanese_fonts():
    """Return ordered list of (display_name, path). Cross-platform."""
    fonts = _fc_list_fonts() or _dir_fonts()
    prefs = ["明朝", "Mincho", "丸", "Maru", "Gothic", "Sans", "Klee",
             "Bunkyu", "Yu", "Osaka", "楷", "Kai"]
    def key(name):
        low = name.lower()
        for i, p in enumerate(prefs):
            if p.lower() in low:
                return (i, name)
        return (len(prefs), name)
    fonts = sorted(fonts, key=lambda np: key(np[0]))
    return fonts


def load_font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()


# --------------------------------------------------------------------------- #
#  Text layer helpers
# --------------------------------------------------------------------------- #
def _text_layer(text, font, fill, bold=False, italic=False, padding=8):
    """Render `text` onto a transparent RGBA layer (bold = stroke, italic = shear)."""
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
        w2, h2 = layer.width, layer.height
        mtx = (1, shear, -shear * h2 * 0.5, 0, 1, 0)
        layer = layer.transform((w2 + int(h2 * shear), h2), Image.AFFINE,
                                mtx, resample=Image.BICUBIC)
    return layer


def draw_centered_text_vertical(img, text, center, font, fill, max_h,
                                bold=False, italic=False):
    """Stack `text` vertically (each char upright, top→bottom), centred on `center`.
    Scales down if taller than `max_h`."""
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
        layer = layer.resize((max(1, int(layer.width * scale)),
                              max(1, int(layer.height * scale))), Image.LANCZOS)
    cx, cy = center
    img.alpha_composite(layer, (int(cx - layer.width / 2), int(cy - layer.height / 2)))


# --------------------------------------------------------------------------- #
#  Rendering
# --------------------------------------------------------------------------- #
def _checkerboard(size, cell=10, light=(255, 255, 255), dark=(214, 214, 214)):
    """Checkerboard background to visualise transparency in the preview."""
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
    Font size scales with the number of characters."""
    diam_mm = float(cfg["diameter_mm"])
    diam_px = diam_mm / MM_PER_INCH * dpi * SS
    lw_mm = float(cfg.get("line_width_mm", 2)) / 10.0  # stored in 0.1mm units
    lw_px = max(1.0, lw_mm / MM_PER_INCH * dpi * SS)
    shape = cfg.get("shape", "circle")

    # square canvas is larger so rotated corners are never clipped; circle stays tight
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
        font = load_font(cfg["font_path"], fs)
        draw_centered_text_vertical(img, name, (cx, cy), font, fill, diam_px * 0.80,
                                    bold=cfg.get("bold", False), italic=cfg.get("italic", False))

    try:
        rot = float(cfg.get("rotation", 0) or 0)
    except (TypeError, ValueError):
        rot = 0.0
    if rot:
        # rotate about the centre with a FIXED canvas (expand=False): output size
        # never changes with angle, so the preview frame does not grow/shrink.
        img = img.rotate(rot, resample=Image.BICUBIC)

    out = img.resize((max(1, img.width // SS), max(1, img.height // SS)), Image.LANCZOS)
    if max_out:
        scale = min(1.0, max_out / max(out.width, out.height))
        if scale < 1.0:
            out = out.resize((max(1, int(out.width * scale)), max(1, int(out.height * scale))),
                             Image.LANCZOS)
    return out


# --------------------------------------------------------------------------- #
#  Clipboard
# --------------------------------------------------------------------------- #
def copy_png_to_clipboard_mac(path):
    """Copy a PNG file to the macOS clipboard as image data."""
    path = os.path.abspath(path)
    script = 'set the clipboard to (read (POSIX file "%s") as «class PNGf»)' % path
    subprocess.run(["osascript", "-e", script], check=True)


def _copy_png_to_clipboard_win(path):
    """Copy a PNG to the Windows clipboard via PowerShell (no pywin32 needed)."""
    p = path.replace("'", "''")
    script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "Add-Type -AssemblyName System.Drawing;"
        f"$i=[System.Drawing.Image]::FromFile('{p}');"
        "[System.Windows.Forms.Clipboard]::SetImage($i);"
        "$i.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script],
                   check=True, capture_output=True)


# --------------------------------------------------------------------------- #
#  GUI
# --------------------------------------------------------------------------- #
class SimpleSealApp:
    """Standalone simple recognition-seal generator: circle/square frame + vertical surname."""

    PREVIEW_PX = 320

    def __init__(self):
        self.fonts = list_japanese_fonts()
        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.minsize(380, 540)
        self.v_name = tk.StringVar(value="佐藤")
        self.v_font = tk.StringVar(value=self.fonts[0][0] if self.fonts else "")
        self.v_lw = tk.DoubleVar(value=6)            # 0.6mm frame
        self.v_diam = tk.StringVar(value="15")
        self.v_shape = tk.StringVar(value="丸型")
        self.v_rot = tk.DoubleVar(value=0)
        self.v_color = list(DEFAULT_COLOR)
        self._photo = None
        self._build()
        self._refresh()
        for v in (self.v_name, self.v_font, self.v_lw, self.v_diam, self.v_shape, self.v_rot):
            v.trace_add("write", lambda *_: self._refresh())
        self.root.mainloop()

    def _build(self):
        top = ttk.Frame(self.root, padding=10)
        top.pack(fill="both", expand=True)
        self.preview_lbl = tk.Label(top, anchor="center", relief="groove", background="#f0f0f0")
        self.preview_lbl.pack(pady=6)
        self.status = ttk.Label(top, text="", foreground="#555")
        self.status.pack(anchor="w")

        form = ttk.Frame(top)
        form.pack(fill="x", pady=6)
        ttk.Label(form, text="姓:").grid(row=0, column=0, sticky="w", pady=4)
        ttk.Entry(form, textvariable=self.v_name, width=10).grid(row=0, column=1, sticky="w", pady=4)
        ttk.Label(form, text="フォント:").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Combobox(form, textvariable=self.v_font, values=[n for n, _ in self.fonts], width=26).grid(
            row=1, column=1, sticky="w", pady=4)
        ttk.Label(form, text="形状:").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Combobox(form, textvariable=self.v_shape, values=["丸型", "角型"], state="readonly", width=6).grid(
            row=2, column=1, sticky="w", pady=4)
        ttk.Label(form, text="枠の太さ:").grid(row=3, column=0, sticky="w", pady=4)
        lf = ttk.Frame(form); lf.grid(row=3, column=1, sticky="w", pady=4)
        ttk.Spinbox(lf, from_=1, to=20, increment=1, textvariable=self.v_lw, width=5).pack(side="left")
        ttk.Label(lf, text="(0.1mm)").pack(side="left")
        ttk.Label(form, text="寸法:").grid(row=4, column=0, sticky="w", pady=4)
        ttk.Combobox(form, textvariable=self.v_diam, values=["9", "10.5", "12", "15", "18"], width=6).grid(
            row=4, column=1, sticky="w", pady=4)
        ttk.Label(form, text="お辞儀ハンコ:").grid(row=5, column=0, sticky="w", pady=4)
        rf = ttk.Frame(form); rf.grid(row=5, column=1, sticky="w", pady=4)
        ttk.Scale(rf, from_=-30, to=30, orient="horizontal", variable=self.v_rot, length=120).pack(side="left")
        self.v_rot_lbl = ttk.Label(rf, text="0°", width=5)
        self.v_rot_lbl.pack(side="left")
        ttk.Label(form, text="文字色:").grid(row=6, column=0, sticky="w", pady=4)
        self.color_btn = tk.Button(form, text="■", bg=self._rgb_hex(self.v_color),
                                   command=self.pick_color, width=4)
        self.color_btn.grid(row=6, column=1, sticky="w", pady=4)

        bar = ttk.Frame(top)
        bar.pack(fill="x", pady=6)
        ttk.Button(bar, text="クリップボードへ複写", command=self.on_copy).pack(side="left")
        ttk.Button(bar, text="画像を保存…", command=self.on_save).pack(side="left", padx=4)

    def _cfg(self):
        try:
            diam = float(self.v_diam.get())
        except ValueError:
            diam = 15
        fpath = None
        for n, p in self.fonts:
            if n == self.v_font.get():
                fpath = p
                break
        if fpath is None and self.fonts:
            fpath = self.fonts[0][1]
        try:
            lw = float(self.v_lw.get())
        except ValueError:
            lw = 6
        try:
            rot = float(self.v_rot.get())
        except ValueError:
            rot = 0
        return dict(name=self.v_name.get(), font_path=fpath,
                    line_width_mm=max(1, min(20, lw)),
                    diameter_mm=max(5, min(60, diam)),
                    shape="square" if self.v_shape.get() == "角型" else "circle",
                    rotation=rot,
                    color=tuple(self.v_color))

    def _refresh(self):
        cfg = self._cfg()
        seal = render_name_seal(cfg, dpi=600, max_out=self.PREVIEW_PX)
        bg = _checkerboard(seal.width).convert("RGBA")
        img = Image.alpha_composite(bg, seal).convert("RGB")
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(img)
        self.preview_lbl.config(image=self._photo)
        self.v_rot_lbl.config(text=f"{cfg['rotation']:.0f}°")
        self.status.config(text=f"{cfg['diameter_mm']:g}mm · {self.v_shape.get()} · "
                                f"枠 {cfg['line_width_mm'] / 10:g}mm · お辞儀 {cfg['rotation']:.0f}°")

    def pick_color(self):
        rgb, _ = colorchooser.askcolor(color=self._rgb_hex(self.v_color), parent=self.root, title="文字色")
        if rgb:
            self.v_color = [int(rgb[0]), int(rgb[1]), int(rgb[2])]
            self.color_btn.config(bg=self._rgb_hex(self.v_color))
            self._refresh()

    @staticmethod
    def _rgb_hex(rgb):
        return "#%02x%02x%02x" % tuple(int(x) for x in rgb)

    def on_copy(self):
        img = render_name_seal(self._cfg(), dpi=600)
        tmp = os.path.join(tempfile.gettempdir(), "simple_seal_clip.png")
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        img.save(tmp, "PNG")
        try:
            if sys.platform == "darwin":
                copy_png_to_clipboard_mac(tmp)
            else:
                _copy_png_to_clipboard_win(tmp)
            self.status.config(text="クリップボードへ複写しました — 貼付可 (Cmd+V / Ctrl+V)")
        except Exception as e:
            messagebox.showerror(APP_TITLE, f"クリップボードへの複写に失敗しました:\n{e}")

    def on_save(self):
        path = filedialog.asksaveasfilename(
            title="画像を保存", defaultextension=".png", initialfile="name_seal.png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")])
        if not path:
            return
        fmt = os.path.splitext(path)[1][1:].upper().replace("jpg", "JPEG") or "PNG"
        seal = render_name_seal(self._cfg(), dpi=600)
        if fmt == "JPEG":
            bg = Image.new("RGBA", seal.size, (255, 255, 255, 255))
            Image.alpha_composite(bg, seal).convert("RGB").save(path, fmt)
        else:
            seal.save(path, "PNG")
        self.status.config(text=f"保存しました: {path}")


if __name__ == "__main__":
    SimpleSealApp()
