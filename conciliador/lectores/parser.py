"""Convierte el texto de un voucher (OCR o PDF) en un Pago.

Los vouchers de Yape, Plin y de las apps de los bancos tienen formatos
distintos, pero todos muestran lo mismo: monto, fecha, hora, número de
operación y un nombre. Se detecta el medio por palabras clave y luego se
buscan los campos con expresiones regulares tolerantes a errores de OCR.
"""

from __future__ import annotations

import re

from ..modelos import Pago
from ..texto import a_monto, buscar_fecha, buscar_hora, normalizar

# Orden importa: lo más específico primero.
MEDIOS = [
    ("yape", [r"\byape", r"yapeaste", r"te yapearon"]),
    ("plin", [r"\bplin\b", r"plineaste"]),
    ("interbank", [r"interbank"]),
    ("bbva", [r"\bbbva\b", r"continental"]),
    ("scotiabank", [r"scotiabank"]),
    ("bcp", [r"\bbcp\b", r"banco de credito", r"viabcp"]),
    ("bn", [r"banco de la nacion"]),
    ("deposito", [r"deposito", r"agente"]),
]

_MONEDA = r"(?:s/\.?|s/|pen|\$|us\$|usd)"
_NUM = r"(\d{1,3}(?:[.,]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)"
RE_MONTO_ETIQUETA = re.compile(
    rf"(?:monto(?: transferido| pagado| depositado| total)?|importe|total|yapeaste|plineaste|pagaste|enviaste)"
    rf"\s*:?\s*{_MONEDA}\s*{_NUM}"
)
RE_MONTO = re.compile(rf"{_MONEDA}\s*{_NUM}")
RE_OPERACION = re.compile(
    r"(?:n(?:ro|um(?:ero)?|o|°|º)?\.?\s*(?:de\s+)?operacion|codigo\s+(?:de\s+)?operacion|"
    r"operacion\s*(?:n(?:ro|°|º)?\.?)?|nro\.?\s*de\s+transaccion|id\s+de\s+transaccion)"
    r"\s*[:#]?\s*([0-9][0-9\s-]{4,20}[0-9])"
)
RE_CONTRAPARTE = re.compile(
    r"\b(?:para|destino|destinatario|beneficiario|ordenante|de|enviado a|pagado a|yapeaste a|plineaste a)"
    r"\s*:\s*([a-zñ][a-zñ .&'-]{3,60})"
)


def detectar_medio(texto_normal: str) -> str:
    for medio, patrones in MEDIOS:
        if any(re.search(p, texto_normal) for p in patrones):
            return medio
    return "otro"


def _monto(texto_normal: str):
    m = RE_MONTO_ETIQUETA.search(texto_normal)
    if m:
        return a_monto(m.group(1))
    # Sin etiqueta: el mayor monto con símbolo de moneda suele ser el pagado
    # (las comisiones y saldos son menores o no llevan símbolo).
    montos = [a_monto(x) for x in RE_MONTO.findall(texto_normal)]
    montos = [x for x in montos if x is not None and x > 0]
    return max(montos) if montos else None


def _operacion(texto_normal: str) -> str | None:
    m = RE_OPERACION.search(texto_normal)
    if m:
        return re.sub(r"\D", "", m.group(1))
    # Etiqueta en una línea y número en la siguiente (pasa mucho con OCR).
    lineas = texto_normal.split("\n")
    for i, linea in enumerate(lineas[:-1]):
        if "operacion" in linea:
            siguiente = re.sub(r"\D", "", lineas[i + 1])
            if 5 <= len(siguiente) <= 20:
                return siguiente
    return None


def _contraparte(texto: str, texto_normal: str) -> str | None:
    m = RE_CONTRAPARTE.search(texto_normal)
    if m:
        return m.group(1).strip(" .-").title()
    return None


def _moneda(texto_normal: str) -> str:
    return "USD" if re.search(r"(?:us\$|usd|\$\s*\d)", texto_normal) and "s/" not in texto_normal else "PEN"


def parsear_voucher(texto: str, archivo: str | None = None) -> Pago:
    """Extrae los datos del pago desde el texto crudo del voucher."""
    # Se normaliza por línea para conservar los saltos (sirven para el OCR).
    normal = "\n".join(normalizar(linea) for linea in texto.splitlines() if linea.strip())
    pago = Pago(
        medio=detectar_medio(normal),
        monto=_monto(normal),
        fecha=buscar_fecha(normal),
        hora=buscar_hora(normal),
        nro_operacion=_operacion(normal),
        contraparte=_contraparte(texto, normal),
        moneda=_moneda(normal),
        archivo=archivo,
        texto=texto,
    )
    if pago.monto is None:
        pago.avisos.append("No se encontró el monto")
    if pago.fecha is None:
        pago.avisos.append("No se encontró la fecha")
    if pago.nro_operacion is None:
        pago.avisos.append("No se encontró el número de operación")
    return pago
