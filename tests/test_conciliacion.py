from datetime import date
from decimal import Decimal as D

from conciliador.conciliacion import Reglas, conciliar, parecido_nombre
from conciliador.modelos import Comprobante, Pago


def comp(serie, numero, fecha, total, cliente="", tipo=None):
    return Comprobante(tipo=tipo or ("01" if serie.startswith("F") else "03"), serie=serie, numero=numero,
                       fecha_emision=fecha, total=D(total), cliente_nombre=cliente)


def pago(monto, fecha, op, medio="yape", nombre=None, archivo=None):
    return Pago(medio=medio, monto=D(monto), fecha=fecha, nro_operacion=op, contraparte=nombre, archivo=archivo or f"{op}.png")


def test_cruce_exacto():
    r = conciliar([pago("150.00", date(2026, 12, 1), "1")], [comp("B001", 1, date(2026, 12, 1), "150.00")])
    assert len(r.conciliados) == 1
    assert r.conciliados[0].comprobante.codigo == "B001-1"
    assert not r.pagos_sin_comprobante and not r.comprobantes_pendientes


def test_monto_distinto_no_cruza():
    r = conciliar([pago("149.00", date(2026, 12, 1), "1")], [comp("B001", 1, date(2026, 12, 1), "150.00")])
    assert not r.conciliados
    assert len(r.pagos_sin_comprobante) == 1 and len(r.comprobantes_pendientes) == 1


def test_fuera_de_la_ventana_de_dias():
    reglas = Reglas(dias_antes=3, dias_despues=30)
    r = conciliar([pago("150.00", date(2026, 12, 31), "1")], [comp("B001", 1, date(2026, 11, 1), "150.00")], reglas)
    assert not r.conciliados


def test_el_nombre_desempata():
    pagos = [pago("500.00", date(2026, 12, 3), "1", medio="bcp", nombre="Comercial Los Andes SAC")]
    comps = [comp("F001", 1, date(2026, 12, 2), "500.00", "FERRETERIA EL MARTILLO EIRL"),
             comp("F001", 2, date(2026, 12, 2), "500.00", "COMERCIAL LOS ANDES S.A.C.")]
    r = conciliar(pagos, comps)
    assert [c.comprobante.numero for c in r.conciliados] == [2]


def test_empate_queda_por_revisar():
    comps = [comp("B001", 1, date(2026, 12, 5), "45.00", "LUIS TORRES"), comp("B001", 2, date(2026, 12, 5), "45.00", "ANA FLORES")]
    r = conciliar([pago("45.00", date(2026, 12, 5), "1")], comps)
    assert not r.conciliados
    assert len(r.por_revisar) == 1 and len(r.por_revisar[0].candidatos) == 2


def test_voucher_repetido():
    p1, p2 = pago("150.00", date(2026, 12, 1), "777", archivo="a.png"), pago("150.00", date(2026, 12, 1), "777", archivo="b.png")
    r = conciliar([p1, p2], [comp("B001", 1, date(2026, 12, 1), "150.00")])
    assert len(r.conciliados) == 1
    assert r.duplicados == [(p1, p2)]


def test_repetido_contra_historial():
    antiguo = pago("150.00", date(2026, 12, 1), "777", archivo="ayer.png")
    nuevo = pago("150.00", date(2026, 12, 1), "777", archivo="hoy.png")
    r = conciliar([nuevo], [comp("B001", 9, date(2026, 12, 1), "150.00")], historial=[antiguo])
    assert not r.conciliados and r.duplicados == [(antiguo, nuevo)]


def test_pago_en_dos_partes():
    pagos = [pago("300.00", date(2026, 12, 4), "1", "bbva"), pago("300.00", date(2026, 12, 10), "2", "bbva")]
    r = conciliar(pagos, [comp("F001", 1, date(2026, 12, 4), "600.00")])
    assert len(r.conciliados) == 1
    assert r.conciliados[0].tipo == "partes" and len(r.conciliados[0].pagos) == 2


def test_notas_de_credito_y_pagados_no_se_cobran():
    nc = comp("FC01", 1, date(2026, 12, 1), "59.00", tipo="07")
    pagado = comp("F001", 5, date(2026, 12, 1), "59.00")
    pagado.estado_pago = "pagado"
    r = conciliar([pago("59.00", date(2026, 12, 1), "1")], [nc, pagado])
    assert not r.conciliados and not r.comprobantes_pendientes


def test_ilegibles_se_separan():
    p = Pago(medio="yape", monto=None, fecha=None, nro_operacion="1")
    r = conciliar([p], [])
    assert r.ilegibles == [p] and p.avisos


def test_parecido_ignora_sociedad_y_tildes():
    assert parecido_nombre("Ferretería El Martillo", "FERRETERIA EL MARTILLO E.I.R.L.") == 100
    assert parecido_nombre(None, "X") == 0
