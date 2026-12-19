"""OCR local con RapidOCR (modelos ONNX incluidos, no requiere instalar Tesseract)."""

from __future__ import annotations

import logging
from functools import lru_cache
from io import BytesIO

log = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _motor():
    from rapidocr import RapidOCR

    motor = RapidOCR(params={"Global.log_level": "warning"})
    logging.getLogger("RapidOCR").setLevel(logging.WARNING)
    return motor


def _ordenar_lineas(cajas, textos) -> list[str]:
    """Ordena los fragmentos de arriba hacia abajo y de izquierda a derecha,
    juntando en una línea los que están a la misma altura."""
    items = []
    for caja, txt in zip(cajas, textos):
        ys = [p[1] for p in caja]
        xs = [p[0] for p in caja]
        items.append((sum(ys) / len(ys), min(xs), max(ys) - min(ys), txt))
    items.sort()
    lineas: list[list[tuple[float, str]]] = []
    ultima_y, alto = None, 0.0
    for y, x, h, txt in items:
        if ultima_y is not None and abs(y - ultima_y) < max(alto, h) * 0.5:
            lineas[-1].append((x, txt))
        else:
            lineas.append([(x, txt)])
            ultima_y, alto = y, h
    return [" ".join(t for _, t in sorted(linea)) for linea in lineas]


def ocr(imagen: bytes) -> str:
    """Devuelve el texto de la imagen, una línea visual por renglón."""
    from PIL import Image, ImageOps

    img = ImageOps.exif_transpose(Image.open(BytesIO(imagen))).convert("RGB")
    # Las capturas de celular pequeñas se leen mejor ampliadas.
    if img.width < 700:
        factor = 700 / img.width
        img = img.resize((700, int(img.height * factor)))
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    resultado = _motor()(buffer.getvalue())
    if not resultado.txts:
        log.warning("OCR sin texto")
        return ""
    return "\n".join(_ordenar_lineas(resultado.boxes, resultado.txts))
