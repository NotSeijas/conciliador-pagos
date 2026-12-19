"""Genera datos de prueba FICTICIOS: comprobantes XML UBL 2.1 y vouchers en
imagen y PDF que cubren todos los casos del conciliador.

Ninguna marca, RUC, nombre ni número es real. Cada voucher lleva la leyenda
"EJEMPLO - DATOS FICTICIOS".
"""

from __future__ import annotations

import shutil
from datetime import date
from decimal import Decimal
from pathlib import Path

RUC_EMISOR = "20000000001"
EMISOR = "DISTRIBUIDORA EJEMPLO S.A.C."
LEYENDA = "EJEMPLO - DATOS FICTICIOS"

# (tipo, serie, numero, fecha, cliente_doc, cliente, total)
COMPROBANTES = [
    ("03", "B001", 101, date(2026, 12, 1), "40000001", "ROSA QUISPE MAMANI", "150.00"),
    ("03", "B001", 102, date(2026, 12, 2), "40000002", "JORGE RAMOS DIAZ", "80.50"),
    ("01", "F001", 201, date(2026, 12, 2), "20000000011", "COMERCIAL LOS ANDES S.A.C.", "1250.00"),
    ("01", "F001", 202, date(2026, 12, 3), "20000000012", "FERRETERIA EL MARTILLO E.I.R.L.", "590.00"),
    ("01", "F001", 203, date(2026, 12, 4), "20000000013", "CONSTRUCTORA RIO VERDE S.A.C.", "600.00"),
    ("03", "B001", 103, date(2026, 12, 5), "40000003", "LUIS TORRES VEGA", "45.00"),
    ("03", "B001", 104, date(2026, 12, 5), "40000004", "ANA FLORES RIOS", "45.00"),
    ("01", "F001", 204, date(2026, 12, 6), "20000000014", "INVERSIONES AMAZONIA S.R.L.", "2360.00"),
]
NOTA_CREDITO = ("07", "FC01", 1, date(2026, 12, 7), "20000000012", "FERRETERIA EL MARTILLO E.I.R.L.", "59.00")

UBL = """<?xml version="1.0" encoding="UTF-8"?>
<{raiz} xmlns="urn:oasis:names:specification:ubl:schema:xsd:{raiz}-2"
  xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
  xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:UBLVersionID>2.1</cbc:UBLVersionID>
  <cbc:CustomizationID>2.0</cbc:CustomizationID>
  <cbc:ID>{serie}-{numero}</cbc:ID>
  <cbc:IssueDate>{fecha}</cbc:IssueDate>
  {tipo_xml}
  <cbc:DocumentCurrencyCode>PEN</cbc:DocumentCurrencyCode>
  <cac:AccountingSupplierParty><cac:Party>
    <cac:PartyIdentification><cbc:ID schemeID="6">{ruc}</cbc:ID></cac:PartyIdentification>
    <cac:PartyLegalEntity><cbc:RegistrationName>{emisor}</cbc:RegistrationName></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingSupplierParty>
  <cac:AccountingCustomerParty><cac:Party>
    <cac:PartyIdentification><cbc:ID schemeID="{doc_tipo}">{doc}</cbc:ID></cac:PartyIdentification>
    <cac:PartyLegalEntity><cbc:RegistrationName>{cliente}</cbc:RegistrationName></cac:PartyLegalEntity>
  </cac:Party></cac:AccountingCustomerParty>
  <cac:TaxTotal><cbc:TaxAmount currencyID="PEN">{igv}</cbc:TaxAmount></cac:TaxTotal>
  <cac:LegalMonetaryTotal><cbc:PayableAmount currencyID="PEN">{total}</cbc:PayableAmount></cac:LegalMonetaryTotal>
</{raiz}>
"""


def _xml(c) -> str:
    tipo, serie, numero, fecha, doc, cliente, total = c
    total_d = Decimal(total)
    igv = (total_d - total_d / Decimal("1.18")).quantize(Decimal("0.01"))
    raiz = "CreditNote" if tipo == "07" else "Invoice"
    tipo_xml = "" if tipo == "07" else f'<cbc:InvoiceTypeCode listID="0101">{tipo}</cbc:InvoiceTypeCode>'
    return UBL.format(raiz=raiz, serie=serie, numero=numero, fecha=fecha.isoformat(), tipo_xml=tipo_xml,
                      ruc=RUC_EMISOR, emisor=EMISOR, doc_tipo="6" if len(doc) == 11 else "1", doc=doc,
                      cliente=cliente, igv=igv, total=total)


def _fuente(tamano: int, negrita: bool = False):
    from PIL import ImageFont

    for nombre in (["segoeuib.ttf", "DejaVuSans-Bold.ttf"] if negrita else ["segoeui.ttf", "DejaVuSans.ttf"]):
        for carpeta in ("C:/Windows/Fonts/", "/usr/share/fonts/truetype/dejavu/", ""):
            try:
                return ImageFont.truetype(carpeta + nombre, tamano)
            except OSError:
                continue
    return ImageFont.load_default(size=tamano)


def voucher_imagen(ruta: Path, color: str, titulo: str, lineas: list[tuple[str, int, bool]], barra: str = "") -> None:
    """Captura de celular genérica: cabecera de color y tarjeta blanca con el detalle."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (600, 1000), color)
    d = ImageDraw.Draw(img)
    if barra:  # barra de estado del celular (hora, batería): cambia entre capturas
        d.text((40, 8), barra, fill="white", font=_fuente(18))
    d.text((40, 40), titulo, fill="white", font=_fuente(38, True))
    d.rounded_rectangle([30, 130, 570, 900], radius=28, fill="white")
    y = 170
    for texto, tamano, negrita in lineas:
        d.text((65, y), texto, fill="#1d2330", font=_fuente(tamano, negrita))
        y += int(tamano * 1.9)
    d.text((65, 930), LEYENDA, fill="white", font=_fuente(22))
    img.save(ruta)


def voucher_pdf(ruta: Path, lineas: list[str]) -> None:
    """Constancia de transferencia en PDF con texto (como las que descargan las bancas por internet)."""
    import pymupdf

    doc = pymupdf.open()
    pagina = doc.new_page(width=420, height=560)
    y = 60
    for i, linea in enumerate(lineas):
        pagina.insert_text((40, y), linea, fontsize=15 if i == 0 else 11, fontname="helv")
        y += 28 if i == 0 else 22
    pagina.insert_text((40, 530), LEYENDA, fontsize=9, fontname="helv")
    doc.save(ruta)
    doc.close()


def pdf_escaneado(ruta: Path, imagen: Path) -> None:
    """PDF que solo contiene una imagen (sin texto): obliga a usar OCR."""
    import pymupdf

    doc = pymupdf.open()
    pagina = doc.new_page(width=300, height=500)
    pagina.insert_image(pagina.rect, filename=str(imagen))
    doc.save(ruta)
    doc.close()


def generar(base: str | Path) -> dict[str, Path]:
    base = Path(base)
    comp_dir, vou_dir = base / "comprobantes", base / "vouchers"
    for d in (comp_dir, vou_dir):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)

    for c in COMPROBANTES + [NOTA_CREDITO]:
        (comp_dir / f"{RUC_EMISOR}-{c[0]}-{c[1]}-{c[2]}.xml").write_text(_xml(c), encoding="utf-8")

    morado, verde_agua, rojo, azul, verde = "#5b2a86", "#0f8f8f", "#b3261e", "#1f4e8c", "#1e7a46"

    # 1. Yape que paga la boleta B001-101.
    voucher_imagen(vou_dir / "01-yape-rosa.png", morado, "Billetera Yape", [
        ("¡Pago exitoso!", 30, True), ("S/ 150.00", 60, True), ("Destino: Distribuidora Ejemplo", 26, False),
        ("01 dic. 2026 - 06:42 p. m.", 26, False), ("Nro. de operación", 24, False), ("10458823", 30, True),
    ])
    # 2. Plin que paga B001-102.
    voucher_imagen(vou_dir / "02-plin-jorge.jpg", verde_agua, "Plin", [
        ("Pago realizado", 30, True), ("S/ 80.50", 60, True), ("Para: Distribuidora Ejemplo", 26, False),
        ("Fecha: 02/12/2026  09:15", 26, False), ("Código de operación: 228741", 26, False),
    ])
    # 3. Transferencia BCP en PDF con texto, paga F001-201.
    voucher_pdf(vou_dir / "03-transferencia-bcp.pdf", [
        "Constancia de transferencia - BCP",
        "Ordenante: Comercial Los Andes SAC",
        "Beneficiario: Distribuidora Ejemplo SAC",
        "Monto transferido: S/ 1,250.00",
        "Fecha y hora: 03/12/2026 11:20",
        "Número de operación: 00845521",
    ])
    # 4. Interbank como PDF escaneado (solo imagen), paga F001-202.
    tmp = base / "_interbank.png"
    voucher_imagen(tmp, rojo, "Interbank", [
        ("Operación exitosa", 30, True), ("Monto S/ 590.00", 44, True), ("Ordenante: Ferreteria El Martillo", 24, False),
        ("05/12/2026 08:03", 26, False), ("Código de operación: 7712045", 26, False),
    ])
    pdf_escaneado(vou_dir / "04-interbank-escaneado.pdf", tmp)
    tmp.unlink()
    # 5. F001-203 pagada en dos partes por BBVA (adelanto y saldo).
    for i, (dia, op) in enumerate([("04/12/2026", "5501201"), ("10/12/2026", "5501877")], start=1):
        voucher_imagen(vou_dir / f"05-bbva-parte{i}.png", azul, "BBVA", [
            ("Transferencia realizada", 30, True), ("S/ 300.00", 60, True),
            ("Ordenante: Constructora Rio Verde", 24, False), (f"Fecha: {dia} 10:00", 26, False),
            (f"Nro. de operación: {op}", 26, False),
        ])
    # 6. El cliente reenvía el mismo Yape (otra captura, mismo número de operación).
    voucher_imagen(vou_dir / "06-yape-reenviado.png", morado, "Billetera Yape", [
        ("¡Pago exitoso!", 30, True), ("S/ 150.00", 60, True), ("Destino: Distribuidora Ejemplo", 26, False),
        ("01 dic. 2026 - 06:42 p. m.", 26, False), ("Nro. de operación", 24, False), ("10458823", 30, True),
    ], barra="20:15   4G   61%")
    # 7. Yape de S/ 45 sin nombre: hay dos boletas de S/ 45 del mismo día.
    voucher_imagen(vou_dir / "07-yape-45.png", morado, "Billetera Yape", [
        ("¡Pago exitoso!", 30, True), ("S/ 45.00", 60, True), ("05 dic. 2026 - 12:10 p. m.", 26, False),
        ("Nro. de operación", 24, False), ("10477120", 30, True),
    ])
    # 8. Depósito sin comprobante emitido.
    voucher_imagen(vou_dir / "08-deposito-sin-comprobante.png", verde, "Depósito en agente", [
        ("Depósito en cuenta", 30, True), ("S/ 999.00", 60, True), ("Fecha: 08/12/2026 16:45", 26, False),
        ("Nro. de operación: 3300912", 26, False),
    ])
    # 9. Captura recortada: no se ve el monto.
    voucher_imagen(vou_dir / "09-captura-recortada.png", morado, "Billetera Yape", [
        ("Nro. de operación", 24, False), ("10499001", 30, True),
    ])
    # F001-204 queda sin pagar (por cobrar). La nota de crédito se ignora en la cobranza.
    return {"comprobantes": comp_dir, "vouchers": vou_dir}


if __name__ == "__main__":
    import sys

    destino = sys.argv[1] if len(sys.argv) > 1 else "muestras/datos"
    rutas = generar(destino)
    print(f"Datos ficticios en {Path(destino).resolve()}")
