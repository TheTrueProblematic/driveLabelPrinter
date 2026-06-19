"""Render the 24 mm round label to a PDF.

This reproduces the small-label layout from the original ``labels.py`` exactly
(positions, fonts and sizes are unchanged) with two modernisations:

* the QR code is drawn as vector graphics via reportlab's built-in QR widget,
  so no separate image/QR library or temp PNG is needed; and
* the font and logo are loaded from the bundled ``src/assets`` folder.
"""

from __future__ import annotations

import datetime
import logging
from pathlib import Path

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from config import Config
from paths import FONT_PATH, LOGO_PATH

log = logging.getLogger(__name__)

_FONT_NAME = "ArialNarrow"
_font_registered = False


def _ensure_font() -> None:
    global _font_registered
    if _font_registered:
        return
    if not FONT_PATH.is_file():
        raise FileNotFoundError(f"Bundled font missing: {FONT_PATH}")
    pdfmetrics.registerFont(TTFont(_FONT_NAME, str(FONT_PATH)))
    _font_registered = True
    log.debug("Registered font %s from %s", _FONT_NAME, FONT_PATH)


def _draw_qr(pdf: Canvas, url: str, x: float, y: float, size: float) -> None:
    """Draw a vector QR code with no quiet zone (matches the original)."""

    widget = qr.QrCodeWidget(url, barLevel="L", barBorder=0)
    bounds = widget.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    drawing = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, pdf, x, y)


def render_label(config: Config, output_path: Path) -> Path:
    """Render the configured label to ``output_path`` and return that path."""

    _ensure_font()
    if not LOGO_PATH.is_file():
        raise FileNotFoundError(f"Bundled logo missing: {LOGO_PATH}")

    label = config.label
    output_path.parent.mkdir(parents=True, exist_ok=True)

    log.debug("Rendering label PDF to %s", output_path)
    pdf = Canvas(str(output_path), pagesize=(24 * mm, 24 * mm))

    # QR code (encodes the configured URL, bottom-left).
    _draw_qr(pdf, config.qr_url, x=10, y=0, size=12 * mm)

    # Company logo (top), aspect ratio preserved from the original layout.
    scale = 20
    width = scale * 1.186
    height = scale
    pdf.drawImage(str(LOGO_PATH), 28, 53, width, height)

    # Date.
    pdf.setFont(_FONT_NAME, 6)
    today = datetime.date.today()
    pdf.drawString(41, 23, today.isoformat())

    # Cage code.
    pdf.setFont(_FONT_NAME, 8)
    pdf.drawString(45, 15, "Cage")
    pdf.drawString(45, 5, config.cage_code)

    # Text fields.
    pdf.setFont(_FONT_NAME, 7)
    pdf.setStrokeColorRGB(0, 0, 0)
    if label.box_serial:
        pdf.drawString(5, 33, "Box #: " + label.box_serial)
    pdf.drawString(5, 48, label.customer)
    pdf.drawString(5, 41, label.purpose)

    pdf.showPage()
    pdf.save()

    log.info("Rendered label PDF (%d bytes) at %s", output_path.stat().st_size, output_path)
    return output_path
