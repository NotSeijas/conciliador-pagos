"""Reporte de conciliación en Excel, listo para el equipo contable."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .modelos import Resultado

AZUL = PatternFill("solid", fgColor="1F3A5F")
COLORES = {"ok": "E3F4E8", "revisar": "FFF4D6", "error": "FBE3E3"}
SOLES = '"S/" #,##0.00'


def _hoja(libro: Workbook, titulo: str, encabezados: list[str], filas: list[list], color: str | None = None):
    hoja = libro.create_sheet(titulo)
    hoja.append(encabezados)
    for celda in hoja[1]:
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = AZUL
        celda.alignment = Alignment(vertical="center")
    relleno = PatternFill("solid", fgColor=COLORES[color]) if color else None
    for fila in filas:
        hoja.append([float(v) if isinstance(v, Decimal) else v for v in fila])
        if relleno:
            for celda in hoja[hoja.max_row]:
                celda.fill = relleno
    for i, enc in enumerate(encabezados, start=1):
        letra = get_column_letter(i)
        if "monto" in enc.lower() or "total" in enc.lower():
            for celda in hoja[letra][1:]:
                celda.number_format = SOLES
        if "fecha" in enc.lower():
            for celda in hoja[letra][1:]:
                celda.number_format = "dd/mm/yyyy"
        ancho = max([len(str(enc))] + [len(str(c.value or "")) for c in hoja[letra][1:]])
        hoja.column_dimensions[letra].width = min(ancho + 3, 55)
    hoja.freeze_panes = "A2"
    if filas:
        hoja.auto_filter.ref = hoja.dimensions
    return hoja


def generar_reporte(res: Resultado, ruta: str | Path) -> Path:
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    libro = Workbook()
    resumen = libro.active
    resumen.title = "Resumen"

    cobrado = sum((c.comprobante.total for c in res.conciliados), Decimal("0"))
    por_cobrar = sum((c.total for c in res.comprobantes_pendientes), Decimal("0"))
    sin_comp = sum((p.monto for p in res.pagos_sin_comprobante), Decimal("0"))
    total_pagos = sum(len(c.pagos) for c in res.conciliados) + len(res.por_revisar) + len(res.pagos_sin_comprobante)

    resumen.append(["Conciliación de pagos"])
    resumen["A1"].font = Font(bold=True, size=14, color="1F3A5F")
    resumen.append([f"Generado el {datetime.now():%d/%m/%Y %H:%M}"])
    resumen.append([])
    for etiqueta, valor, es_monto in [
        ("Comprobantes conciliados", len(res.conciliados), False),
        ("Monto cobrado y conciliado", cobrado, True),
        ("Pagos por revisar (más de un comprobante posible)", len(res.por_revisar), False),
        ("Pagos sin comprobante", len(res.pagos_sin_comprobante), False),
        ("Monto de pagos sin comprobante", sin_comp, True),
        ("Comprobantes por cobrar", len(res.comprobantes_pendientes), False),
        ("Monto por cobrar", por_cobrar, True),
        ("Vouchers repetidos (alerta)", len(res.duplicados), False),
        ("Vouchers ilegibles", len(res.ilegibles), False),
        ("% de pagos conciliados", (sum(len(c.pagos) for c in res.conciliados) / total_pagos) if total_pagos else 0, False),
    ]:
        resumen.append([etiqueta, float(valor) if isinstance(valor, Decimal) else valor])
        if es_monto:
            resumen.cell(resumen.max_row, 2).number_format = SOLES
    resumen.cell(resumen.max_row, 2).number_format = "0.0%"
    resumen.column_dimensions["A"].width = 52
    resumen.column_dimensions["B"].width = 18

    _hoja(libro, "Conciliados",
          ["Comprobante", "Tipo", "Fecha emisión", "Cliente", "Total", "Medio", "Fecha pago", "N.° operación", "Monto pagado", "Puntaje", "Detalle", "Archivo"],
          [[c.comprobante.codigo, c.comprobante.tipo_nombre, c.comprobante.fecha_emision, c.comprobante.cliente_nombre,
            c.comprobante.total, p.medio, p.fecha, p.nro_operacion, p.monto, c.puntaje, c.detalle, p.archivo]
           for c in res.conciliados for p in c.pagos], "ok")

    _hoja(libro, "Por revisar",
          ["Archivo", "Medio", "Fecha pago", "Monto", "N.° operación", "Nombre en voucher", "Comprobantes posibles", "Motivo"],
          [[r.pago.archivo, r.pago.medio, r.pago.fecha, r.pago.monto, r.pago.nro_operacion, r.pago.contraparte,
            ", ".join(f"{c.codigo} ({c.cliente_nombre})" for c in r.candidatos), r.motivo]
           for r in res.por_revisar], "revisar")

    _hoja(libro, "Pagos sin comprobante",
          ["Archivo", "Medio", "Fecha pago", "Hora", "Monto", "N.° operación", "Nombre en voucher"],
          [[p.archivo, p.medio, p.fecha, p.hora, p.monto, p.nro_operacion, p.contraparte] for p in res.pagos_sin_comprobante],
          "revisar")

    _hoja(libro, "Por cobrar",
          ["Comprobante", "Tipo", "Fecha emisión", "Cliente", "RUC/DNI", "Total", "Días desde emisión"],
          [[c.codigo, c.tipo_nombre, c.fecha_emision, c.cliente_nombre, c.cliente_doc, c.total,
            (datetime.now().date() - c.fecha_emision).days] for c in res.comprobantes_pendientes])

    _hoja(libro, "Alertas",
          ["Tipo", "Archivo", "Detalle"],
          [["Voucher repetido", dup.archivo, f"Operación {dup.nro_operacion} ya usada en {orig.archivo}"] for orig, dup in res.duplicados]
          + [["Ilegible", p.archivo, "; ".join(p.avisos) or "Faltan monto o fecha"] for p in res.ilegibles],
          "error")

    libro.save(ruta)
    return ruta
