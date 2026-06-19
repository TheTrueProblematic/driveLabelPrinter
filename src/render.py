"""Render the 24 mm round label to a PDF.

Modernised from the original ``labels.py`` small-label layout:

* the QR code is drawn as vector graphics via reportlab's built-in QR widget,
  so no separate image/QR library or temp PNG is needed;
* the font and logo are loaded from the bundled ``src/assets`` folder; and
* the elements are laid out so they do **not** overlap (the original crammed the
  QR under the text), and long text auto-shrinks/truncates to stay inside the
  round die-cut.

Coordinates are in points with the origin at the bottom-left. The label is a
24 mm circle (~68 pt diameter); content is kept inside that circle.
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

LABEL_SIZE = 24 * mm  # ~68.03 pt diameter round label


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


def _draw_fitted(
    pdf: Canvas,
    x: float,
    y: float,
    text: str,
    size: float,
    max_width: float,
    min_size: float = 4.5,
) -> None:
    """Draw left-aligned text, shrinking the font (then truncating) to fit width."""

    if not text:
        return
    current = size
    while current > min_size and pdf.stringWidth(text, _FONT_NAME, current) > max_width:
        current -= 0.25
    if pdf.stringWidth(text, _FONT_NAME, current) > max_width:
        # Still too wide even at min size: truncate with an ellipsis.
        while text and pdf.stringWidth(text + "...", _FONT_NAME, current) > max_width:
            text = text[:-1]
        text = (text + "...") if text else ""
    pdf.setFont(_FONT_NAME, current)
    pdf.drawString(x, y, text)


def render_label(config: Config, output_path: Path) -> Path:
    """Render the configured label to ``output_path`` and return that path."""

    _ensure_font()
    if not LOGO_PATH.is_file():
        raise FileNotFoundError(f"Bundled logo missing: {LOGO_PATH}")

    label = config.label
    output_path.parent.mkdir(parents=True, exist_ok=True)

    log.debug("Rendering label PDF to %s", output_path)
    pdf = Canvas(str(output_path), pagesize=(LABEL_SIZE, LABEL_SIZE))

    # Everything is positioned to stay inside the ~24 mm round die-cut (corners
    # of the page are trimmed away by the round label), and not to overlap.

    # Logo: top centre, keeping its natural-ish aspect (no squishing).
    logo_w, logo_h = 15.0, 12.6
    pdf.drawImage(str(LOGO_PATH), 34 - logo_w / 2, 53, logo_w, logo_h)

    # Text block (left), top to bottom: customer, purpose, box number.
    _draw_fitted(pdf, 8, 45, label.customer, size=7, max_width=50)
    _draw_fitted(pdf, 7, 37, label.purpose, size=7, max_width=58)
    if label.box_serial:
        _draw_fitted(pdf, 7, 30, "Box #: " + label.box_serial, size=7, max_width=58)

    # QR code: lower-left, kept fully within the circle and clear of the text
    # above and the right-hand column.
    _draw_qr(pdf, config.qr_url, x=12.5, y=9.5, size=18.5)

    # Right column (clear of the QR): date, "Cage", then the cage code.
    pdf.setStrokeColorRGB(0, 0, 0)
    today = datetime.date.today()
    _draw_fitted(pdf, 33, 21, today.isoformat(), size=6, max_width=31)
    _draw_fitted(pdf, 33, 13, "Cage", size=7, max_width=26)
    _draw_fitted(pdf, 33, 5, config.cage_code, size=7, max_width=18)

    pdf.showPage()
    pdf.save()

    log.info("Rendered label PDF (%d bytes) at %s", output_path.stat().st_size, output_path)
    return output_path
