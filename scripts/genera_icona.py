"""Genera le icone da assets/gestione_turni.svg.

- assets/gestione_turni.ico e .png (programma PC);
- icona e banner della Home della TV (android-tv/app/src/main/res).

Uso: %USERPROFILE%\\.venvs\\GestioneTurni\\Scripts\\python.exe scripts\\genera_icona.py
Sotto i 32 px il numero sarebbe illeggibile: si usa il biglietto senza testo.
"""

import io
import re
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QLinearGradient, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TV_RES = ROOT / "android-tv" / "app" / "src" / "main" / "res"
TV_ICON_PX = 192  # 96 dp in drawable-xhdpi
TV_BANNER = (320, 180)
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


def to_pillow(image: QImage) -> Image.Image:
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return Image.open(io.BytesIO(bytes(data))).convert("RGBA")


def render(svg: str, size: int) -> Image.Image:
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(0, 0, size, size))
    painter.end()
    return to_pillow(image)


def tv_banner(svg: str) -> Image.Image:
    """Banner della Home Fire TV: icona a sinistra, nome dell'app a destra."""
    width, height = TV_BANNER
    image = QImage(width, height, QImage.Format.Format_ARGB32)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    gradient = QLinearGradient(QPointF(0, 0), QPointF(width, height))
    gradient.setColorAt(0, QColor("#147d75"))
    gradient.setColorAt(1, QColor("#0b2d47"))
    painter.fillRect(0, 0, width, height, gradient)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(18, 40, 100, 100))
    painter.setPen(QColor("#ffffff"))
    title = QFont("Segoe UI", 1, QFont.Weight.Bold)
    title.setPixelSize(30)
    painter.setFont(title)
    painter.drawText(QRectF(132, 52, width - 140, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Gestione")
    painter.drawText(QRectF(132, 86, width - 140, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "Turni")
    subtitle = QFont("Segoe UI", 1, QFont.Weight.DemiBold)
    subtitle.setPixelSize(15)
    painter.setFont(subtitle)
    painter.setPen(QColor(255, 255, 255, 190))
    painter.drawText(QRectF(134, 122, width - 140, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "SALA D'ATTESA")
    painter.end()
    return to_pillow(image).convert("RGB")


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
    (TV_RES / "drawable-xhdpi").mkdir(parents=True, exist_ok=True)
    render(svg, TV_ICON_PX).save(TV_RES / "drawable-xhdpi" / "tv_icon.png")
    tv_banner(svg).save(TV_RES / "drawable" / "tv_banner.png")
    print("Icone generate (PC e TV):", ", ".join(f"{size}px" for size in ICO_SIZES))


if __name__ == "__main__":
    main()
