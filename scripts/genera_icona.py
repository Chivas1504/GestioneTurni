"""Genera assets/gestione_turni.ico e .png da assets/gestione_turni.svg.

Uso: .venv\\Scripts\\python.exe scripts\\genera_icona.py
Sotto i 32 px il numero sarebbe illeggibile: si usa il biglietto senza testo.
"""

import io
import re
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QRectF
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ASSETS = Path(__file__).resolve().parent.parent / "assets"
ICO_SIZES = [16, 24, 32, 48, 64, 128, 256]
PNG_SIZE = 1024


def small_variant(svg: str) -> str:
    """Toglie numero e riga sottile, lascia un segno spesso leggibile."""
    svg = re.sub(r"<text[^>]*>.*?</text>", "", svg)
    thin_line = re.search(r'<rect x="92" y="88" width="72" height="8" rx="4" fill="(#[0-9a-fA-F]{6})" opacity=".35"/>', svg)
    if not thin_line:
        raise ValueError("Riga sottile del biglietto non trovata nell'SVG")
    thick = f'<rect x="92" y="104" width="72" height="22" rx="11" fill="{thin_line.group(1)}"/>'
    return svg.replace(thin_line.group(0), thick)


def render(svg: str, size: int) -> Image.Image:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size, size))
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return Image.open(io.BytesIO(bytes(data))).convert("RGBA")


def main() -> None:
    QGuiApplication(sys.argv)
    svg = (ASSETS / "gestione_turni.svg").read_text(encoding="utf-8")
    small = small_variant(svg)
    images = [render(small if size < 32 else svg, size) for size in ICO_SIZES]
    largest = images[-1]
    largest.save(
        ASSETS / "gestione_turni.ico",
        sizes=[(size, size) for size in ICO_SIZES],
        append_images=images[:-1],
    )
    render(svg, PNG_SIZE).save(ASSETS / "gestione_turni.png")
    print("Icona generata:", ", ".join(f"{size}px" for size in ICO_SIZES))


if __name__ == "__main__":
    main()
