"""Crea lo ZIP per la TV: APK firmato, installer Windows offline e ADB dell'SDK.

La versione viene letta da app/build.gradle.kts; prima va eseguito build_apk.py.
"""
from pathlib import Path
import hashlib
import json
import shutil
import zipfile

from tv_version import read_version

ROOT = Path(__file__).resolve().parent
SDK = Path.home() / 'AppData/Local/Android/Sdk/platform-tools'
_, VERSION = read_version()
NAME = f'GestioneTurniTV_FireTV_{VERSION}'
apk = ROOT / 'output' / f'GestioneTurniTV-{VERSION}.apk'
if not apk.is_file():
    raise SystemExit(f'APK non trovato: {apk}. Eseguire prima build_apk.py.')

destination = ROOT / 'output' / NAME
# Si riparte da una cartella vuota, cosi nello ZIP non finiscono file di prove precedenti.
shutil.rmtree(destination, ignore_errors=True)
destination.mkdir(parents=True)
for source in (ROOT / 'windows-installer').iterdir():
    if source.suffix not in {'.ps1', '.cmd', '.txt'}:
        continue
    text = source.read_text(encoding='utf-8-sig').replace('{VERSIONE}', VERSION)
    # Windows PowerShell 5.1 needs a BOM to recognize UTF-8; all launchers use CRLF.
    (destination / source.name).write_bytes(text.replace('\r\n', '\n').replace('\n', '\r\n').encode('utf-8-sig' if source.suffix == '.ps1' else 'utf-8'))
shutil.copy2(apk, destination / apk.name)
tools = destination / 'strumenti'
tools.mkdir()
for name in ['adb.exe', 'AdbWinApi.dll', 'AdbWinUsbApi.dll', 'NOTICE.txt', 'source.properties']:
    shutil.copy2(SDK / name, tools / name)
files = sorted(p for p in destination.rglob('*') if p.is_file())
manifest = [{'path': p.relative_to(destination).as_posix(), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest().upper()} for p in files]
(destination / 'SHA256SUMS.json').write_text(json.dumps(manifest, indent=2), encoding='ascii')
archive = ROOT / 'output' / (NAME + '.zip')
with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as out:
    for file in files + [destination / 'SHA256SUMS.json']:
        out.write(file, NAME + '/' + file.relative_to(destination).as_posix())
print(archive)
print(f'{archive.stat().st_size / 1024 / 1024:.1f} MiB; {len(files)} files + checksums')
