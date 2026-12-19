from datetime import date
from decimal import Decimal

import pytest

from conciliador.lectores.parser import parsear_voucher
from conciliador.texto import a_monto, buscar_fecha, buscar_hora


@pytest.mark.parametrize("texto, esperado", [
    ("S/ 1,250.00", Decimal("1250.00")),
    ("1.250,50", Decimal("1250.50")),
    ("150", Decimal("150.00")),
    ("S/80.5", Decimal("80.50")),
    ("12.345.678,9", Decimal("12345678.90")),
    ("", None),
])
def test_montos(texto, esperado):
    assert a_monto(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("Fecha: 02/12/2026", date(2026, 12, 2)),
    ("01 dic. 2026 - 06:42 p. m.", date(2026, 12, 1)),
    ("5 de setiembre de 2026", date(2026, 9, 5)),
    ("2026-11-30T10:00", date(2026, 11, 30)),
    ("02/12/202609:15", date(2026, 12, 2)),  # el OCR pegó fecha y hora
    ("sin fecha", None),
])
def test_fechas(texto, esperado):
    assert buscar_fecha(texto) == esperado


@pytest.mark.parametrize("texto, esperado", [
    ("06:42 p. m.", "18:42"),
    ("12:10 a. m.", "00:10"),
    ("Fecha: 08/12/2026 16:45", "16:45"),
    ("02/12/202609:15", "09:15"),
])
def test_horas(texto, esperado):
    assert buscar_hora(texto) == esperado


def test_yape_etiqueta_y_numero_en_lineas_distintas():
    texto = "Billetera Yape\n¡Pago exitoso!\nS/150.00\nDestino: Distribuidora Ejemplo\n01 dic. 2026 - 06:42 p. m.\nNro. de operación\n10458823"
    p = parsear_voucher(texto)
    assert (p.medio, p.monto, p.fecha, p.hora, p.nro_operacion) == ("yape", Decimal("150.00"), date(2026, 12, 1), "18:42", "10458823")
    assert p.avisos == []


def test_transferencia_bancaria_con_ordenante():
    texto = ("Constancia de transferencia - BCP\nOrdenante: Comercial Los Andes SAC\n"
             "Monto transferido: S/ 1,250.00\nComisión: S/ 0.00\nFecha y hora: 03/12/2026 11:20\nNúmero de operación: 00845521")
    p = parsear_voucher(texto)
    assert p.medio == "bcp"
    assert p.monto == Decimal("1250.00")
    assert p.contraparte == "Comercial Los Andes Sac"
    assert p.nro_operacion == "00845521"


def test_sin_etiqueta_toma_el_mayor_monto():
    p = parsear_voucher("Plin\nS/ 2.00 comisión\nS/ 80.50\n02/12/2026\nCódigo de operación: 228741")
    assert p.monto == Decimal("80.50")


def test_captura_incompleta_avisa_lo_que_falta():
    p = parsear_voucher("Yape\nNro. de operación\n10499001")
    assert p.monto is None and p.fecha is None
    assert "No se encontró el monto" in p.avisos
