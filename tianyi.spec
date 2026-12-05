# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the 洛天依 desktop pet (one-folder build)."""
from PyInstaller.utils.hooks import collect_all

datas, binaries, hiddenimports = collect_all("webview")
datas += [
    ("index.html", "."),
    ("ui.css", "."),
    ("ui.js", "."),
    ("assets/live2d", "assets/live2d"),
    ("README.md", "."),
    ("LICENSE", "."),
]

a = Analysis(
    ["main.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "matplotlib",
        "pandas",
        "IPython",
        "pytest",
        "notebook",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="\u6d1b\u5929\u4f9d",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="\u6d1b\u5929\u4f9d",
)
