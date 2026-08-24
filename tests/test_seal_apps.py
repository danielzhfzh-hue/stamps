import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import ImageChops

import seal_common
import shokuin_kun
import simple_seal


class FontFallbackTests(unittest.TestCase):
    def test_bundled_font_is_the_default_and_covers_chinese_and_japanese(self):
        bundled = Path(seal_common.bundled_font_path())

        self.assertTrue(bundled.is_file())
        self.assertEqual(Path(seal_common.list_cjk_fonts()[0][1]), bundled)

        font = seal_common.load_cjk_font(str(bundled), 64, "张伟総務部")
        self.assertTrue(seal_common.font_supports_text(font, "张伟総務部"))

    def test_missing_or_incomplete_font_falls_back_to_bundled_font(self):
        font = seal_common.load_cjk_font("/font/does/not/exist.ttf", 64, "张伟")

        self.assertEqual(Path(font.path), Path(seal_common.bundled_font_path()))
        self.assertTrue(seal_common.font_supports_text(font, "张伟"))

    def test_simple_seal_renders_chinese_with_an_invalid_selected_font(self):
        cfg = {
            "name": "张伟",
            "font_path": "/font/does/not/exist.ttf",
            "line_width_mm": 6,
            "diameter_mm": 15,
            "shape": "circle",
            "rotation": 0,
            "color": (192, 0, 0),
        }

        image = simple_seal.render_name_seal(cfg, dpi=150)
        center = image.crop(
            (image.width // 3, image.height // 5, image.width * 2 // 3, image.height * 4 // 5)
        )

        self.assertIsNotNone(center.getchannel("A").getbbox())


class ShokuinRenderingTests(unittest.TestCase):
    def setUp(self):
        self.cfg = {
            "department": "人事部",
            "name": "张伟",
            "year": 2026,
            "month": 8,
            "day": 24,
            "show_dept": True,
            "show_date": True,
            "double_circle": False,
            "diameter_mm": 15,
            "shape": "circle",
            "line_width_mm": 2,
            "era": "西暦",
            "bold": False,
            "italic": False,
            "color": (192, 0, 0),
            "font_path": seal_common.bundled_font_path(),
        }

    def test_double_circle_setting_changes_the_rendered_seal(self):
        single = shokuin_kun.render_seal(self.cfg, dpi=150)
        self.cfg["double_circle"] = True
        double = shokuin_kun.render_seal(self.cfg, dpi=150)

        self.assertIsNotNone(ImageChops.difference(single, double).getbbox())

    def test_wareki_uses_the_actual_era_boundary_and_gannen(self):
        self.assertEqual(shokuin_kun.to_wareki(2019, 4, 30), "平成31.4.30")
        self.assertEqual(shokuin_kun.to_wareki(2019, 5, 1), "令和元.5.1")


@unittest.skipUnless(
    sys.platform == "darwin" and os.environ.get("RUN_GUI_TESTS") == "1",
    "set RUN_GUI_TESTS=1 for the Aqua Tk geometry regression test",
)
class ShokuinWindowTests(unittest.TestCase):
    def test_copy_feedback_does_not_resize_the_window(self):
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(shokuin_kun, "CONFIG_PATH", Path(tmp) / "config.json"), \
                mock.patch.object(shokuin_kun, "copy_image_to_clipboard"):
            app = shokuin_kun.ShokuinApp(root)
            app.v_dpi.set(150)
            root.update_idletasks()
            size_before = (root.winfo_reqwidth(), root.winfo_reqheight())

            app.on_copy()
            root.update_idletasks()
            size_after = (root.winfo_reqwidth(), root.winfo_reqheight())

        root.destroy()
        self.assertEqual(size_after, size_before)


class ApplicationMetadataTests(unittest.TestCase):
    def test_shokuin_is_not_described_as_mac_only(self):
        self.assertNotIn("Mac 版", shokuin_kun.APP_TITLE)


if __name__ == "__main__":
    unittest.main()
