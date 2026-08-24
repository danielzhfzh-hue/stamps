# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path


ROOT = Path(SPECPATH).parent
IS_MACOS = sys.platform == "darwin"
ICON = ROOT / "assets" / "icons" / ("SealAssistant.icns" if IS_MACOS else "SealAssistant.ico")
DATAS = [
    (str(ROOT / "assets" / "fonts" / "NotoSerifCJKsc-Regular.otf"), "assets/fonts"),
    (str(ROOT / "assets" / "fonts" / "OFL.txt"), "assets/fonts"),
    (str(ROOT / "assets" / "icons" / "SealAssistant.png"), "assets/icons"),
]

a = Analysis(
    [str(ROOT / "seal_assistant.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=DATAS,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)

if IS_MACOS:
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="SealAssistant",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=str(ICON),
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="SealAssistant",
    )
    app = BUNDLE(
        coll,
        name="印章助手.app",
        icon=str(ICON),
        bundle_identifier="com.danielzhu.sealassistant",
        info_plist={
            "CFBundleDisplayName": "印章助手",
            "CFBundleName": "印章助手",
            "CFBundleShortVersionString": "2.0.1",
            "CFBundleVersion": "2.0.1",
            "LSApplicationCategoryType": "public.app-category.productivity",
            "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True,
        },
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="SealAssistant",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ICON),
        version=str(ROOT / "packaging" / "SealAssistant.version.txt"),
    )
