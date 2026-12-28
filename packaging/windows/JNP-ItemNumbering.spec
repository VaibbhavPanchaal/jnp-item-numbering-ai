# -*- mode: python ; coding: utf-8 -*-
# PyInstaller --onedir spec for JNP AI Item Numbering System (Windows x64 CPU-only).
# Explicitly excludes torch/cuda/tkinter/matplotlib bloat.

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

block_cipher = None

datas = []
binaries = []
try:
    datas += collect_data_files("sqlite_vec")
    binaries += collect_dynamic_libs("sqlite_vec")
except Exception:
    pass

hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "sqlite_vec",
    "onnxruntime",
    "tokenizers",
    "rapidfuzz",
    "openpyxl",
    "PIL",
    "multipart",
]

a = Analysis(
    ["../../backend/launcher.py"],
    pathex=["../../backend"],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["torch", "torchvision", "torchaudio", "tensorflow", "matplotlib", "tkinter", "scipy", "pandas", "IPython", "jupyter"],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="JNP-ItemNumbering",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # clean GUI launch without black console window
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="JNP-ItemNumbering",
)
