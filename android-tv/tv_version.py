"""Unica fonte della versione TV: android-tv/app/build.gradle.kts."""
from pathlib import Path
import re

GRADLE = Path(__file__).resolve().parent / "app" / "build.gradle.kts"


def read_version() -> tuple[int, str]:
    text = GRADLE.read_text(encoding="utf-8")
    code = re.search(r"^\s*versionCode\s*=\s*(\d+)\s*$", text, re.M)
    name = re.search(r'^\s*versionName\s*=\s*"([0-9]+\.[0-9]+\.[0-9]+)"\s*$', text, re.M)
    if not code or not name:
        raise RuntimeError("versionCode/versionName non trovati in " + str(GRADLE))
    return int(code.group(1)), name.group(1)
