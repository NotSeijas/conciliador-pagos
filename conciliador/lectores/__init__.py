"""Lectura de vouchers: PDF con texto, imágenes con OCR o con IA (Claude)."""

from __future__ import annotations

import hashlib
from pathlib import Path

from ..modelos import Pago
from .parser import parsear_voucher

EXT_IMAGEN = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
EXT_PDF = {".pdf"}
EXTENSIONES = EXT_IMAGEN | EXT_PDF


def huella(ruta: Path) -> str:
    """SHA-256 del archivo: evita procesar dos veces la misma imagen."""
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


def texto_de_pdf(ruta: Path) -> str:
    import pymupdf

    with pymupdf.open(ruta) as doc:
        return "\n".join(pagina.get_text() for pagina in doc)


def imagen_de_pdf(ruta: Path) -> bytes:
    """PDF escaneado (sin texto): se convierte la primera página a PNG para OCR."""
    import pymupdf

    with pymupdf.open(ruta) as doc:
        return doc[0].get_pixmap(dpi=200).tobytes("png")


def leer_voucher(ruta: str | Path, motor: str = "ocr") -> Pago:
    """Lee un voucher y devuelve el Pago.

    motor: "ocr" (local, sin internet) o "ia" (Claude, mejor con fotos torcidas
    o de baja calidad). Los PDF con texto no necesitan ninguno de los dos.
    """
    ruta = Path(ruta)
    ext = ruta.suffix.lower()
    if ext not in EXTENSIONES:
        raise ValueError(f"Formato no soportado: {ruta.name}")

    if ext in EXT_PDF:
        texto = texto_de_pdf(ruta)
        if len(texto.strip()) > 20:
            return parsear_voucher(texto, archivo=ruta.name)
        contenido, tipo = imagen_de_pdf(ruta), "image/png"
    else:
        contenido = ruta.read_bytes()
        tipo = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}.get(ext, "image/png")

    if motor == "ia":
        from .ia import extraer_con_ia

        return extraer_con_ia(contenido, tipo, archivo=ruta.name)

    from .ocr import ocr

    return parsear_voucher(ocr(contenido), archivo=ruta.name)
