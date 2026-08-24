# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path


ROOT = Path(SPECPATH).parent
IS_MACOS = sys.platform == "darwin"
ICON = ROOT / "assets" / "icons" / ("SimpleSeal.icns" if IS_MACOS else "SimpleSeal.ico")
DATAS = [
    (str(ROOT / "assets" / "fonts" / "NotoSerifCJKsc-Regular.otf"), "assets/fonts"),
    (str(ROOT / "assets" / "fonts" / "OFL.txt"), "assets/fonts"),
    (str(ROOT / "assets" / "icons" / "SimpleSeal.png"), "assets/icons"),
]

a = Analysis(
    [str(ROOT / "simple_seal.py")],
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
        name="SimpleSeal",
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
        name="SimpleSeal",
    )
    app = BUNDLE(
        coll,
        name="SimpleSeal.app",
        icon=str(ICON),
        bundle_identifier="com.danielzhu.simpleseal",
        info_plist={
            "CFBundleShortVersionString": "2.0.0",
            "CFBundleVersion": "2.0.0",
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
        name="SimpleSeal",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        icon=str(ICON),
        version=str(ROOT / "packaging" / "SimpleSeal.version.txt"),
    )
