# Gestione Turni

Eliminacode per studio medico: programma per i PC dei medici (Windows) e app per
la TV della sala d'attesa (Android / Fire TV).

## Struttura

| Cartella / file | Contenuto |
|---|---|
| `main.py`, `app/` | Programma PC (Python + PySide6) |
| `assets/` | Icone |
| `tests/` | Test del programma PC e del display |
| `packaging/` | Configurazione PyInstaller e installer Inno Setup |
| `scripts/` | Comandi per test e compilazione |
| `android-tv/` | App TV, installer Fire TV per Windows e relativi test |
| `docs/` | Guida TV e aggiornamenti; `docs/storico/` note delle versioni vecchie |
| `pyproject.toml` | Impostazioni del controllo del codice (ruff) |
| `Installer/` | Setup generati (non in git) |
| `build/`, `dist/` | File temporanei di compilazione (non in git, si possono cancellare) |

I dati reali dello studio non stanno qui ma in `%USERPROFILE%\GestioneTurniData`
(config, queue, history, logs, accounts.json).

## Comandi

Dalla cartella del progetto, in PowerShell:

```powershell
# Tutti i test (PC, display, installer TV)
.\scripts\test_tutto.ps1

# Programma PC: test, eseguibile, prova di avvio, installer in Installer\
.\scripts\build_windows.ps1

# App TV: APK firmato, poi ZIP da consegnare, poi verifica dello ZIP
python -B android-tv\build_apk.py --java-home "C:\Users\matti\AppData\Local\Programs\Microsoft\jdk-21.0.13.102-hotspot"
python -B android-tv\build_firetv_package.py
python -B android-tv\tests\verify_firetv_package.py
```

## Nuova versione

- **PC:** cambiare solo `APP_VERSION` in `app/version.py`. Eseguibile e installer
  la leggono da lì.
- **TV:** cambiare solo `versionCode` (+1) e `versionName` in
  `android-tv/app/build.gradle.kts`. APK, ZIP, installer e app la leggono da lì.

Nella release GitHub allegare:
- `Setup_GestioneTurni_vX.Y.Z.exe` (aggiornamento dei PC);
- `GestioneTurniTV-X.Y.Z.apk` se l'app TV è cambiata: la TV (dalla 1.1.4) lo trova da
  Impostazioni > Controlla aggiornamenti tra le ultime 10 release, ne verifica SHA-256 e
  chiede di confermare l'installazione sulla TV;
- facoltativo `GestioneTurniTV_FireTV_X.Y.Z.zip` per l'installazione da PC via ADB.

La chiave di firma della TV è in `android-tv/private-signing/` (non in git).
**Non perderla:** senza di lei la TV non accetta aggiornamenti dell'app.
