#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
シンプル印 — 氏名のみの認印 / 電子印鑑ジェネレーター（単体アプリ）

丸型 / 角型の枠 + 縦書き氏名のシンプルな電子印鑑を作ります。
フォント・枠の太さ・寸法・文字色を選べ、お辞儀ハンコ（全体を回転）も可能。
背景透過 PNG としてクリップボードへ複写 / 保存できます。

依存: Python 3 + Tkinter (標準) + Pillow
実行:
    python3 simple_seal.py
"""

import json
import os
import sys

import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser
from PIL import Image, ImageDraw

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

APP_TITLE = "シンプル印"
APP_VERSION = "2.0.0"
DEFAULT_COLOR = (192, 0, 0)        # 朱色 (hanko vermilion)
BLACK = (0, 0, 0)
MM_PER_INCH = 25.4
SS = 4  # supersample factor for anti-aliasing
CONFIG_PATH = app_config_path("SimpleSeal")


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
    fill = tuple(int(value) for value in cfg["color"]) + (255,)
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
#  GUI
# --------------------------------------------------------------------------- #
class SimpleSealApp:
    """Standalone simple recognition-seal generator: circle/square frame + vertical surname."""

    PREVIEW_PX = 320

    def __init__(self, root):
        self.root = root
        self.fonts = list_cjk_fonts()
        self.root.title(APP_TITLE)
        self.root.minsize(800, 480)
        self.root.geometry("840x500")
        try:
            self._window_icon = tk.PhotoImage(
                file=str(resource_path("assets", "icons", "SimpleSeal.png"))
            )
            self.root.iconphoto(True, self._window_icon)
        except tk.TclError:
            self._window_icon = None
        self.v_name = tk.StringVar(value="佐藤")
        self.v_font = tk.StringVar(value=self.fonts[0][0] if self.fonts else "")
        self.v_lw = tk.DoubleVar(value=6)            # 0.6mm frame
        self.v_diam = tk.StringVar(value="15")
        self.v_shape = tk.StringVar(value="丸型")
        self.v_rot = tk.DoubleVar(value=0)
        self.v_color = list(DEFAULT_COLOR)
        self._photo = None
        self._save_after = None
        self._build()
        self._restore_config()
        self._refresh()
        for v in (self.v_name, self.v_font, self.v_lw, self.v_diam, self.v_shape, self.v_rot):
            v.trace_add("write", lambda *_: self._on_change())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        modifier = "Command" if sys.platform == "darwin" else "Control"
        self.root.bind(f"<{modifier}-Return>", self.on_copy)
        self.root.bind(f"<{modifier}-s>", self.on_save)
        self.root.after_idle(self.name_entry.focus_set)

    def _build(self):
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main = ttk.Frame(self.root, padding=16)
        main.grid(row=0, column=0, sticky="nsew")
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        left = ttk.Frame(main)
        left.grid(row=0, column=0, sticky="nw", padx=(0, 18))
        ttk.Label(left, text="プレビュー", font=("", 12, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 8)
        )
        self.preview_lbl = tk.Label(
            left,
            anchor="center",
            relief="solid",
            borderwidth=1,
            background="#f0f0f0",
            width=self.PREVIEW_PX,
            height=self.PREVIEW_PX,
        )
        self.preview_lbl.grid(row=1, column=0)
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
        self.status.grid(row=2, column=0, sticky="w", pady=(8, 0))

        right = ttk.Frame(main)
        right.grid(row=0, column=1, sticky="nsew")
        right.columnconfigure(0, weight=1)
        ttk.Label(right, text="姓名だけの電子印鑑", font=("", 15, "bold")).grid(
            row=0, column=0, sticky="w"
        )
        ttk.Label(right, text="背景が透明な印影を作成します。").grid(
            row=1, column=0, sticky="w", pady=(2, 12)
        )

        form = ttk.LabelFrame(right, text="印面設定", padding=12)
        form.grid(row=2, column=0, sticky="new")
        form.columnconfigure(1, weight=1)
        ttk.Label(form, text="姓・氏名").grid(row=0, column=0, sticky="w", pady=5, padx=(0, 10))
        self.name_entry = ttk.Entry(form, textvariable=self.v_name, width=20)
        self.name_entry.grid(row=0, column=1, columnspan=2, sticky="ew", pady=5)

        ttk.Label(form, text="フォント").grid(row=1, column=0, sticky="w", pady=5, padx=(0, 10))
        self.font_combo = ttk.Combobox(
            form,
            textvariable=self.v_font,
            values=[name for name, _ in self.fonts],
            state="readonly",
            width=28,
        )
        self.font_combo.grid(row=1, column=1, columnspan=2, sticky="ew", pady=5)

        ttk.Label(form, text="形状").grid(row=2, column=0, sticky="w", pady=5, padx=(0, 10))
        shape_frame = ttk.Frame(form)
        shape_frame.grid(row=2, column=1, columnspan=2, sticky="w", pady=5)
        ttk.Radiobutton(shape_frame, text="丸型", value="丸型", variable=self.v_shape).pack(side="left")
        ttk.Radiobutton(shape_frame, text="角型", value="角型", variable=self.v_shape).pack(
            side="left", padx=(12, 0)
        )

        ttk.Label(form, text="寸法").grid(row=3, column=0, sticky="w", pady=5, padx=(0, 10))
        ttk.Combobox(
            form,
            textvariable=self.v_diam,
            values=["9", "10.5", "12", "15", "18"],
            width=7,
        ).grid(row=3, column=1, sticky="w", pady=5)
        ttk.Label(form, text="mm").grid(row=3, column=2, sticky="w", pady=5)

        ttk.Label(form, text="枠の太さ").grid(row=4, column=0, sticky="w", pady=5, padx=(0, 10))
        width_frame = ttk.Frame(form)
        width_frame.grid(row=4, column=1, columnspan=2, sticky="w", pady=5)
        ttk.Spinbox(
            width_frame, from_=1, to=20, increment=1, textvariable=self.v_lw, width=6
        ).pack(side="left")
        ttk.Label(width_frame, text="× 0.1 mm").pack(side="left", padx=(5, 0))

        ttk.Label(form, text="傾き").grid(row=5, column=0, sticky="w", pady=5, padx=(0, 10))
        rotation_frame = ttk.Frame(form)
        rotation_frame.grid(row=5, column=1, columnspan=2, sticky="ew", pady=5)
        rotation_frame.columnconfigure(0, weight=1)
        ttk.Scale(
            rotation_frame,
            from_=-30,
            to=30,
            orient="horizontal",
            variable=self.v_rot,
        ).grid(row=0, column=0, sticky="ew")
        self.v_rot_lbl = ttk.Label(rotation_frame, text="0°", width=5, anchor="e")
        self.v_rot_lbl.grid(row=0, column=1, padx=(8, 0))

        ttk.Label(form, text="文字色").grid(row=6, column=0, sticky="w", pady=5, padx=(0, 10))
        color_frame = ttk.Frame(form)
        color_frame.grid(row=6, column=1, columnspan=2, sticky="w", pady=5)
        self.color_swatch = tk.Label(
            color_frame, width=3, relief="solid", borderwidth=1, background=self._rgb_hex(self.v_color)
        )
        self.color_swatch.pack(side="left", ipady=4)
        ttk.Button(color_frame, text="色を選択…", command=self.pick_color).pack(
            side="left", padx=(6, 10)
        )
        ttk.Button(color_frame, text="朱", width=3, command=lambda: self._set_color(DEFAULT_COLOR)).pack(
            side="left"
        )
        ttk.Button(color_frame, text="黒", width=3, command=lambda: self._set_color(BLACK)).pack(
            side="left", padx=(4, 0)
        )

        bar = ttk.Frame(right)
        bar.grid(row=3, column=0, sticky="ew", pady=(14, 0))
        bar.columnconfigure(0, weight=1)
        self.copy_button = ttk.Button(
            bar,
            text="印影をコピー",
            command=self.on_copy,
            default="active",
        )
        self.copy_button.grid(row=0, column=0, sticky="ew", padx=(0, 6), ipady=4)
        ttk.Button(bar, text="画像を保存…", command=self.on_save).grid(
            row=0, column=1, sticky="ew", ipady=4
        )
        shortcut = (
            "⌘↵ でコピー / ⌘S で保存"
            if sys.platform == "darwin"
            else "Ctrl+Enter でコピー / Ctrl+S で保存"
        )
        ttk.Label(right, text=shortcut).grid(row=4, column=0, sticky="e", pady=(6, 0))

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
        menubar.add_cascade(label="操作", menu=action_menu)
        self.root.config(menu=menubar)

    def _restore_config(self):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as config_file:
                data = json.load(config_file)
        except (OSError, ValueError, TypeError):
            return
        if not isinstance(data, dict):
            return
        try:
            self.v_name.set(str(data.get("name", self.v_name.get())))
            shape = data.get("shape", self.v_shape.get())
            if shape in ("丸型", "角型"):
                self.v_shape.set(shape)
            self.v_diam.set(str(float(data.get("diameter_mm", self.v_diam.get()))))
            self.v_lw.set(float(data.get("line_width_tenths_mm", self.v_lw.get())))
            self.v_rot.set(float(data.get("rotation", self.v_rot.get())))
        except (TypeError, ValueError, tk.TclError):
            pass
        font_name = data.get("font")
        if font_name in {name for name, _ in self.fonts}:
            self.v_font.set(font_name)
        color = data.get("color")
        if isinstance(color, list) and len(color) == 3:
            try:
                self.v_color = [max(0, min(255, int(value))) for value in color]
                self.color_swatch.config(background=self._rgb_hex(self.v_color))
            except (TypeError, ValueError):
                pass

    def _persist_config(self):
        data = {
            "name": self.v_name.get(),
            "font": self.v_font.get(),
            "shape": self.v_shape.get(),
            "diameter_mm": self.v_diam.get(),
            "line_width_tenths_mm": self.v_lw.get(),
            "rotation": self.v_rot.get(),
            "color": list(self.v_color),
        }
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            temporary = CONFIG_PATH.with_suffix(".tmp")
            with open(temporary, "w", encoding="utf-8") as config_file:
                json.dump(data, config_file, ensure_ascii=False, indent=2)
            os.replace(temporary, CONFIG_PATH)
        except OSError:
            pass

    def _on_close(self):
        self._persist_config()
        self.root.destroy()

    def _on_change(self):
        self._refresh()
        if self._save_after is not None:
            try:
                self.root.after_cancel(self._save_after)
            except ValueError:
                pass
        self._save_after = self.root.after(800, self._persist_config)

    def _cfg(self):
        try:
            diam = float(self.v_diam.get())
        except (TypeError, ValueError, tk.TclError):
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
        except (TypeError, ValueError, tk.TclError):
            lw = 6
        try:
            rot = float(self.v_rot.get())
        except (TypeError, ValueError, tk.TclError):
            rot = 0
        return dict(name=self.v_name.get().strip(), font_path=fpath,
                    line_width_mm=max(1, min(20, lw)),
                    diameter_mm=max(5, min(60, diam)),
                    shape="square" if self.v_shape.get() == "角型" else "circle",
                    rotation=rot,
                    color=tuple(self.v_color))

    def _refresh(self):
        cfg = self._cfg()
        seal = render_name_seal(cfg, dpi=600, max_out=self.PREVIEW_PX)
        bg = _checkerboard(self.PREVIEW_PX).convert("RGBA")
        bg.alpha_composite(
            seal,
            ((self.PREVIEW_PX - seal.width) // 2, (self.PREVIEW_PX - seal.height) // 2),
        )
        img = bg.convert("RGB")
        from PIL import ImageTk
        self._photo = ImageTk.PhotoImage(img)
        self.preview_lbl.config(image=self._photo)
        self.v_rot_lbl.config(text=f"{cfg['rotation']:.0f}°")
        self._set_status(
            f"{cfg['diameter_mm']:g} mm · {self.v_shape.get()} · "
            f"枠 {cfg['line_width_mm'] / 10:g} mm · 傾き {cfg['rotation']:.0f}°"
        )

    def _set_status(self, text):
        self.status.config(text=text)

    def pick_color(self):
        rgb, _ = colorchooser.askcolor(
            color=self._rgb_hex(self.v_color), parent=self.root, title="文字色"
        )
        if rgb:
            self._set_color(rgb)

    def _set_color(self, rgb):
        self.v_color = [int(rgb[0]), int(rgb[1]), int(rgb[2])]
        self.color_swatch.config(background=self._rgb_hex(self.v_color))
        self._on_change()

    @staticmethod
    def _rgb_hex(rgb):
        return "#%02x%02x%02x" % tuple(int(x) for x in rgb)

    def on_copy(self, event=None):
        if not self.v_name.get().strip():
            messagebox.showwarning(APP_TITLE, "姓・氏名を入力してください。", parent=self.root)
            self.name_entry.focus_set()
            return "break"
        img = render_name_seal(self._cfg(), dpi=600)
        tmp = app_temp_path("SimpleSeal", "simple_seal_clip.png")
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
        if not self.v_name.get().strip():
            messagebox.showwarning(APP_TITLE, "姓・氏名を入力してください。", parent=self.root)
            self.name_entry.focus_set()
            return "break"
        path = filedialog.asksaveasfilename(
            title="画像を保存", defaultextension=".png", initialfile="name_seal.png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg")], parent=self.root)
        if not path:
            return "break"
        extension = os.path.splitext(path)[1].lower()
        fmt = "JPEG" if extension in (".jpg", ".jpeg") else "PNG"
        seal = render_name_seal(self._cfg(), dpi=600)
        if fmt == "JPEG":
            bg = Image.new("RGBA", seal.size, (255, 255, 255, 255))
            Image.alpha_composite(bg, seal).convert("RGB").save(path, fmt)
        else:
            seal.save(path, "PNG")
        self._set_status(f"保存しました: {path}")
        return "break"


def self_test():
    test_text = "张伟"
    image = render_name_seal(
        {
            "name": test_text,
            "font_path": "/missing/font.ttf",
            "line_width_mm": 6,
            "diameter_mm": 15,
            "shape": "circle",
            "rotation": 8,
            "color": DEFAULT_COLOR,
        },
        dpi=150,
    )
    center = image.crop(
        (image.width // 3, image.height // 5, image.width * 2 // 3, image.height * 4 // 5)
    )
    font = load_cjk_font("/missing/font.ttf", 64, test_text)
    if (
        not os.path.isfile(bundled_font_path())
        or not font_supports_text(font, test_text)
        or center.getchannel("A").getbbox() is None
    ):
        raise RuntimeError("SimpleSeal self-test failed")
    return 0


def main():
    if "--self-test" in sys.argv:
        return self_test()
    enable_windows_dpi_awareness()
    root = tk.Tk()
    SimpleSealApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
