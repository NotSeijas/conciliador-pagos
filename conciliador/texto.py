"""Utilidades para normalizar texto, montos y fechas en español."""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

MESES = {
    "ene": 1, "enero": 1, "feb": 2, "febrero": 2, "mar": 3, "marzo": 3,
    "abr": 4, "abril": 4, "may": 5, "mayo": 5, "jun": 6, "junio": 6,
    "jul": 7, "julio": 7, "ago": 8, "agosto": 8, "set": 9, "sep": 9,
    "sept": 9, "setiembre": 9, "septiembre": 9, "oct": 10, "octubre": 10,
    "nov": 11, "noviembre": 11, "dic": 12, "diciembre": 12,
}


def sin_tildes(texto: str) -> str:
    """Quita tildes y diéresis; el OCR no siempre las reconoce."""
    normal = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normal if not unicodedata.combining(c)).replace("�", "")


def normalizar(texto: str) -> str:
    """Minúsculas, sin tildes y con espacios simples."""
    return re.sub(r"\s+", " ", sin_tildes(texto).lower()).strip()


def a_monto(valor: str | float | int | Decimal | None) -> Decimal | None:
    """Convierte '1,250.50', '1.250,50', 'S/ 150' o 150 en Decimal con 2 decimales."""
    if valor is None:
        return None
    if isinstance(valor, (int, float, Decimal)):
        return Decimal(str(valor)).quantize(Decimal("0.01"))
    limpio = re.sub(r"[^\d.,]", "", str(valor))
    if not limpio:
        return None
    if "," in limpio and "." in limpio:
        # El último separador es el decimal.
        if limpio.rfind(",") > limpio.rfind("."):
            limpio = limpio.replace(".", "").replace(",", ".")
        else:
            limpio = limpio.replace(",", "")
    elif "," in limpio:
        entero, _, dec = limpio.rpartition(",")
        limpio = f"{entero.replace(',', '')}.{dec}" if len(dec) in (1, 2) else limpio.replace(",", "")
    elif limpio.count(".") > 1:
        entero, _, dec = limpio.rpartition(".")
        limpio = f"{entero.replace('.', '')}.{dec}"
    try:
        return Decimal(limpio).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


_RE_FECHA_NUM = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?!\d)")
_RE_FECHA_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})(?!\d)")
_RE_FECHA_TXT = re.compile(
    r"\b(\d{1,2})\s*(?:de\s+)?([a-z]{3,10})\.?\s*(?:de\s+|del\s+)?(\d{4})\b"
)
_RE_HORA = re.compile(r"\b(\d{1,2}):(\d{2})(?::\d{2})?\s*(a\.?\s*m\.?|p\.?\s*m\.?)?", re.I)


def _separar_fecha_hora(texto: str) -> str:
    """El OCR a veces pega la fecha y la hora: '02/12/202609:15' -> '02/12/2026 09:15'."""
    return re.sub(r"(\d{1,2}[/\-.]\d{1,2}[/\-.]\d{4})(\d{1,2}:\d{2})", r"\1 \2", texto)


def buscar_fecha(texto: str) -> date | None:
    """Encuentra la primera fecha: 12/12/2026, 2026-12-12 o '12 dic. 2026'."""
    t = _separar_fecha_hora(normalizar(texto))
    candidatos: list[tuple[int, date]] = []
    for m in _RE_FECHA_ISO.finditer(t):
        try:
            candidatos.append((m.start(), date(int(m[1]), int(m[2]), int(m[3]))))
        except ValueError:
            pass
    for m in _RE_FECHA_NUM.finditer(t):
        anio = int(m[3])
        anio = anio + 2000 if anio < 100 else anio
        try:
            candidatos.append((m.start(), date(anio, int(m[2]), int(m[1]))))
        except ValueError:
            pass
    for m in _RE_FECHA_TXT.finditer(t):
        mes = MESES.get(m[2])
        if mes:
            try:
                candidatos.append((m.start(), date(int(m[3]), mes, int(m[1]))))
            except ValueError:
                pass
    return min(candidatos)[1] if candidatos else None


def buscar_hora(texto: str) -> str | None:
    """Devuelve la hora en formato 24 h ('15:04') si aparece en el texto."""
    m = _RE_HORA.search(_separar_fecha_hora(normalizar(texto)))
    if not m:
        return None
    hora, minuto = int(m[1]), int(m[2])
    sufijo = (m[3] or "").replace(".", "").replace(" ", "")
    if sufijo == "pm" and hora < 12:
        hora += 12
    if sufijo == "am" and hora == 12:
        hora = 0
    if hora > 23 or minuto > 59:
        return None
    return f"{hora:02d}:{minuto:02d}"


def a_fecha(valor) -> date | None:
    """Acepta date, datetime, '2026-12-12', '12/12/2026' o texto con fecha."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    return buscar_fecha(str(valor))
