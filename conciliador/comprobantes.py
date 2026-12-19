"""Lectura de comprobantes electrónicos: XML UBL 2.1 de SUNAT y registros en CSV/Excel."""

from __future__ import annotations

import csv
from decimal import Decimal
from pathlib import Path

from lxml import etree

from .modelos import Comprobante
from .texto import a_fecha, a_monto, normalizar

NS = {
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
}


def _txt(nodo, xpath: str) -> str:
    r = nodo.xpath(xpath, namespaces=NS)
    return r[0].strip() if r else ""


def leer_xml_ubl(ruta: str | Path) -> Comprobante:
    """Lee una factura, boleta o nota de crédito en XML UBL 2.1 (formato SUNAT)."""
    raiz = etree.parse(str(ruta), etree.XMLParser(resolve_entities=False, no_network=True)).getroot()
    nombre_raiz = etree.QName(raiz).localname
    serie_numero = _txt(raiz, "cbc:ID/text()")
    serie, _, numero = serie_numero.partition("-")

    if nombre_raiz == "CreditNote":
        tipo = "07"
        total = _txt(raiz, "cac:LegalMonetaryTotal/cbc:PayableAmount/text()")
    elif nombre_raiz == "DebitNote":
        tipo = "08"
        total = _txt(raiz, "cac:RequestedMonetaryTotal/cbc:PayableAmount/text()")
    else:
        tipo = _txt(raiz, "cbc:InvoiceTypeCode/text()") or ("01" if serie.startswith("F") else "03")
        total = _txt(raiz, "cac:LegalMonetaryTotal/cbc:PayableAmount/text()")

    return Comprobante(
        tipo=tipo,
        serie=serie,
        numero=int(numero),
        fecha_emision=a_fecha(_txt(raiz, "cbc:IssueDate/text()")),
        total=a_monto(total),
        moneda=_txt(raiz, "cbc:DocumentCurrencyCode/text()") or "PEN",
        igv=a_monto(_txt(raiz, "cac:TaxTotal/cbc:TaxAmount/text()")) or Decimal("0.00"),
        ruc_emisor=_txt(raiz, "cac:AccountingSupplierParty/cac:Party/cac:PartyIdentification/cbc:ID/text()"),
        cliente_doc=_txt(raiz, "cac:AccountingCustomerParty/cac:Party/cac:PartyIdentification/cbc:ID/text()"),
        cliente_nombre=_txt(raiz, "cac:AccountingCustomerParty/cac:Party/cac:PartyLegalEntity/cbc:RegistrationName/text()"),
    )


# Nombres de columna aceptados en registros CSV/Excel (sin tildes, minúsculas).
COLUMNAS = {
    "fecha": ["fecha", "fecha emision", "fecha de emision", "f. emision"],
    "tipo": ["tipo", "tipo cp", "tipo comprobante", "tipo de comprobante"],
    "serie": ["serie"],
    "numero": ["numero", "nro", "correlativo"],
    "cliente_doc": ["doc cliente", "ruc/dni", "ruc", "dni", "nro doc", "documento"],
    "cliente_nombre": ["cliente", "razon social", "nombre", "denominacion"],
    "total": ["total", "importe total", "monto", "importe"],
    "moneda": ["moneda"],
}


def _mapear_columnas(encabezados: list[str]) -> dict[str, int]:
    norm = [normalizar(str(h or "")) for h in encabezados]
    mapa = {}
    for campo, opciones in COLUMNAS.items():
        for i, h in enumerate(norm):
            if h in opciones:
                mapa[campo] = i
                break
    faltan = {"fecha", "serie", "numero", "total"} - mapa.keys()
    if faltan:
        raise ValueError(f"Faltan columnas en el registro: {', '.join(sorted(faltan))}")
    return mapa


def _fila_a_comprobante(fila: list, mapa: dict[str, int]) -> Comprobante | None:
    def val(campo, defecto=""):
        i = mapa.get(campo)
        return fila[i] if i is not None and i < len(fila) and fila[i] not in (None, "") else defecto

    serie = str(val("serie")).strip()
    if not serie:
        return None
    tipo = str(val("tipo", "01" if serie.upper().startswith("F") else "03")).strip().zfill(2)
    return Comprobante(
        tipo=tipo,
        serie=serie.upper(),
        numero=int(float(val("numero"))),
        fecha_emision=a_fecha(val("fecha")),
        total=a_monto(val("total")),
        cliente_doc=str(val("cliente_doc")).strip(),
        cliente_nombre=str(val("cliente_nombre")).strip(),
        moneda=str(val("moneda", "PEN")).strip().upper() or "PEN",
    )


def leer_registro(ruta: str | Path) -> list[Comprobante]:
    """Lee un registro de ventas en CSV o Excel (.xlsx)."""
    ruta = Path(ruta)
    if ruta.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook

        hoja = load_workbook(ruta, read_only=True, data_only=True).active
        filas = [list(f) for f in hoja.iter_rows(values_only=True)]
    else:
        with open(ruta, encoding="utf-8-sig", newline="") as f:
            muestra = f.read(2048)
            f.seek(0)
            dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t|")
            filas = list(csv.reader(f, dialecto))
    if not filas:
        return []
    mapa = _mapear_columnas(filas[0])
    return [c for f in filas[1:] if (c := _fila_a_comprobante(f, mapa))]


def leer_comprobantes(ruta: str | Path) -> list[Comprobante]:
    """Acepta un XML, un CSV/Excel o una carpeta con XML."""
    ruta = Path(ruta)
    if ruta.is_dir():
        return [leer_xml_ubl(x) for x in sorted(ruta.glob("*.xml"))]
    if ruta.suffix.lower() == ".xml":
        return [leer_xml_ubl(ruta)]
    return leer_registro(ruta)
