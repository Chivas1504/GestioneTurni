# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path
import sys


PROJECT_ROOT = Path(SPECPATH).parent
ICON_FILE = PROJECT_ROOT / "assets" / "gestione_turni.ico"

# Unica fonte della versione: app/version.py. Il file di risorse Windows
# viene generato qui a ogni compilazione, partendo dal modello.
sys.path.insert(0, str(PROJECT_ROOT))
from app.version import APP_AUTHOR, APP_COPYRIGHT, APP_DESCRIPTION, APP_NAME, APP_VERSION

_numbers = tuple(int(part) for part in APP_VERSION.split(".")) + (0,)
VERSION_FILE = Path(workpath) / "version_info.txt"
VERSION_FILE.parent.mkdir(parents=True, exist_ok=True)
VERSION_FILE.write_text(
    (Path(SPECPATH) / "version_info_modello.txt").read_text(encoding="utf-8")
    .replace("{NUMERI}", repr(_numbers))
    .replace("{VERSIONE4}", ".".join(map(str, _numbers)))
    .replace("{VERSIONE}", APP_VERSION)
    .replace("{AUTORE}", APP_AUTHOR)
    .replace("{DESCRIZIONE}", APP_DESCRIPTION)
    .replace("{NOME}", APP_NAME)
    .replace("{COPYRIGHT}", APP_COPYRIGHT),
    encoding="utf-8",
)


a = Analysis(
    [str(PROJECT_ROOT / "main.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=[
        (str(ICON_FILE), "assets"),
        (str(PROJECT_ROOT / "assets" / "display.html"), "assets"),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

# Qt 6 on Windows uses the operating system's ICU implementation. An unrelated
# ICU (e.g. from Poppler/Conda on PATH) exports version-suffixed symbols and makes
# QtCore fail at startup when PyInstaller accidentally bundles it.
if sys.platform == "win32":
    a.binaries = [
        entry for entry in a.binaries
        if Path(entry[0]).name.lower() not in {"icuuc.dll", "icuin.dll"}
        and not Path(entry[0]).name.lower().startswith("icudt")
    ]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GestioneTurni",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON_FILE),
    version=str(VERSION_FILE),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="GestioneTurni",
)
