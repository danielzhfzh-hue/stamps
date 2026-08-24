import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import ImageChops

import seal_common
import seal_assistant
import simple_seal


ROOT = Path(__file__).resolve().parents[1]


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


class SealAssistantRenderingTests(unittest.TestCase):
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
        single = seal_assistant.render_seal(self.cfg, dpi=150)
        self.cfg["double_circle"] = True
        double = seal_assistant.render_seal(self.cfg, dpi=150)

        self.assertIsNotNone(ImageChops.difference(single, double).getbbox())

    def test_wareki_uses_the_actual_era_boundary_and_gannen(self):
        self.assertEqual(seal_assistant.to_wareki(2019, 4, 30), "平成31.4.30")
        self.assertEqual(seal_assistant.to_wareki(2019, 5, 1), "令和元.5.1")


@unittest.skipUnless(
    sys.platform == "darwin" and os.environ.get("RUN_GUI_TESTS") == "1",
    "set RUN_GUI_TESTS=1 for the Aqua Tk geometry regression test",
)
class SealAssistantWindowTests(unittest.TestCase):
    def test_copy_feedback_does_not_resize_the_window(self):
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(seal_assistant, "CONFIG_PATH", Path(tmp) / "config.json"), \
                mock.patch.object(seal_assistant, "copy_image_to_clipboard"):
            app = seal_assistant.SealAssistantApp(root)
            app.v_dpi.set(150)
            root.update_idletasks()
            size_before = (root.winfo_reqwidth(), root.winfo_reqheight())

            app.on_copy()
            root.update_idletasks()
            size_after = (root.winfo_reqwidth(), root.winfo_reqheight())

        root.destroy()
        self.assertEqual(size_after, size_before)


class ApplicationMetadataTests(unittest.TestCase):
    def test_assistant_uses_the_new_name(self):
        self.assertEqual(seal_assistant.APP_TITLE, "印章助手")

    def test_current_source_has_no_legacy_branding(self):
        legacy_terms = tuple(
            "".join(chr(codepoint) for codepoint in codepoints)
            for codepoints in (
                (0x8077, 0x5370, 0x304F, 0x3093),
                (83, 104, 111, 107, 117, 105, 110, 75, 117, 110),
                (115, 104, 111, 107, 117, 105, 110, 95, 107, 117, 110),
                (65, 107, 105, 104, 105, 114, 111, 32, 72, 97, 115, 104, 105),
                (98, 111, 115, 115, 97, 45, 104, 97, 115, 104, 105),
                (0x30AF, 0x30ED, 0x30FC, 0x30F3),
                (99, 108, 111, 110, 101),
            )
        )
        source_suffixes = {".command", ".md", ".py", ".spec", ".txt", ".yaml", ".yml"}
        excluded_parts = {".git", ".venv", "build", "dist", "release"}

        for path in ROOT.rglob("*"):
            if not path.is_file() or path.suffix not in source_suffixes:
                continue
            if excluded_parts.intersection(path.relative_to(ROOT).parts):
                continue
            content = path.read_text(encoding="utf-8", errors="ignore")
            for term in legacy_terms:
                with self.subTest(path=path.relative_to(ROOT), term=term):
                    self.assertNotIn(term, content)


if __name__ == "__main__":
    unittest.main()
