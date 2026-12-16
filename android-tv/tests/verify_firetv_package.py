"""Estrae lo ZIP in una cartella con spazi e prova l'installer in modalita -VerifyOnly.

Avvia ADB solo con 'version': nessuna TV viene contattata.
"""
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tv_version import read_version  # noqa: E402

_, version = read_version()
name = f'GestioneTurniTV_FireTV_{version}'
target = ROOT / 'build' / 'prova pacchetto'
shutil.rmtree(target, ignore_errors=True)
target.mkdir(parents=True)
with zipfile.ZipFile(ROOT / 'output' / (name + '.zip')) as z:
    assert z.testzip() is None
    assert not any('private-signing' in n or n.endswith(('.p12', '.key')) for n in z.namelist()), 'chiave nello ZIP!'
    z.extractall(target)
package = target / name
assert '{VERSIONE}' not in (package / 'LEGGIMI.txt').read_text(encoding='utf-8')
cmd = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(package / 'Installa_TV.ps1'), '-VerifyOnly']


def run(expected, needle):
    p = subprocess.run(cmd, capture_output=True, text=True)
    assert p.returncode == expected, (p.returncode, p.stdout, p.stderr)
    assert needle in p.stdout, (p.stdout, p.stderr)


run(0, 'Pacchetto integro')
apk = package / f'GestioneTurniTV-{version}.apk'
original = apk.read_bytes()
apk.write_bytes(original + b'x')
run(1, 'File incompleto o modificato')
apk.write_bytes(original)
(package / 'strumenti/AdbWinApi.dll').unlink()
run(1, 'File mancante')
shutil.rmtree(target, ignore_errors=True)
print(f'OK pacchetto {version}: integro, APK alterato e DLL mancante bloccati. Nessuna TV contattata.')
