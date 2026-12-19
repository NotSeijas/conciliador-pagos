"""Prueba de punta a punta con los datos ficticios: XML SUNAT, imágenes con OCR,
PDF con texto, PDF escaneado, base de datos y reporte Excel."""

import json
from datetime import date
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from conciliador import db
from conciliador.comprobantes import leer_comprobantes, leer_registro
from conciliador.config import Config
from conciliador.flujo import importar_comprobantes, procesar
from conciliador.lectores.ia import extraer_con_ia
from conciliador.sunat import ValidadorSunat
from conciliador.modelos import Comprobante
from muestras.generar import generar


@pytest.fixture(scope="module")
def datos(tmp_path_factory):
    return generar(tmp_path_factory.mktemp("demo"))


def test_lee_xml_ubl(datos):
    comps = {c.codigo: c for c in leer_comprobantes(datos["comprobantes"])}
    f = comps["F001-201"]
    assert (f.tipo, f.total, f.fecha_emision, f.cliente_doc) == ("01", Decimal("1250.00"), date(2026, 12, 2), "20000000011")
    assert f.igv == Decimal("190.68")
    assert comps["FC01-1"].tipo == "07"


def test_lee_registro_csv(tmp_path):
    ruta = tmp_path / "ventas.csv"
    ruta.write_text("Fecha emisión;Tipo;Serie;Número;RUC/DNI;Razón social;Importe total\n"
                    "03/12/2026;1;F001;15;20000000011;Cliente SAC;1.180,00\n", encoding="utf-8")
    [c] = leer_registro(ruta)
    assert (c.tipo, c.codigo, c.total, c.fecha_emision) == ("01", "F001-15", Decimal("1180.00"), date(2026, 12, 3))


def test_flujo_completo(datos, tmp_path):
    cfg = Config()
    cfg.database_url = f"sqlite:///{(tmp_path / 'prueba.db').as_posix()}"
    motor = db.conectar(cfg.database_url)
    assert importar_comprobantes(motor, datos["comprobantes"], cfg, validar=True) == (9, 0)

    resumen = procesar(datos["vouchers"], cfg, tmp_path / "reporte.xlsx")
    r = resumen.resultado
    assert sorted(c.comprobante.codigo for c in r.conciliados) == ["B001-101", "B001-102", "F001-201", "F001-202", "F001-203"]
    assert [x.pago.archivo for x in r.por_revisar] == ["07-yape-45.png"]
    assert [p.archivo for p in r.pagos_sin_comprobante] == ["08-deposito-sin-comprobante.png"]
    assert [d.archivo for _, d in r.duplicados] == ["06-yape-reenviado.png"]
    assert [p.archivo for p in r.ilegibles] == ["09-captura-recortada.png"]

    hojas = load_workbook(resumen.reporte).sheetnames
    assert hojas == ["Resumen", "Conciliados", "Por revisar", "Pagos sin comprobante", "Por cobrar", "Alertas"]

    # Una segunda pasada no vuelve a leer ni a cobrar nada.
    otra = procesar(datos["vouchers"], cfg, tmp_path / "reporte2.xlsx")
    assert otra.leidos == 0 and otra.repetidos == 10 and not otra.resultado.conciliados


class _Respuesta:
    def __init__(self, texto, stop="end_turn"):
        self.stop_reason = stop
        self.content = [type("B", (), {"type": "text", "text": texto})()]


class _ClienteFalso:
    """Imita al cliente de Anthropic para probar sin red ni costo."""

    def __init__(self, respuesta):
        self.pedido = None
        mensajes = type("M", (), {"create": self._crear})()
        self.beta = type("B", (), {"messages": mensajes})()
        self._respuesta = respuesta

    def _crear(self, **kwargs):
        self.pedido = kwargs
        return self._respuesta


def test_extraccion_con_ia_usa_salida_estructurada():
    datos = {"es_voucher": True, "medio": "yape", "monto": "150.00", "moneda": "PEN", "fecha": "2026-12-01",
             "hora": "18:42", "nro_operacion": "1045 8823", "contraparte": ""}
    cliente = _ClienteFalso(_Respuesta(json.dumps(datos)))
    p = extraer_con_ia(b"png", "image/png", archivo="x.png", cliente=cliente)
    assert (p.monto, p.fecha, p.nro_operacion, p.contraparte) == (Decimal("150.00"), date(2026, 12, 1), "10458823", None)
    assert cliente.pedido["output_config"]["format"]["type"] == "json_schema"
    assert cliente.pedido["fallbacks"] == "default"


def test_validador_sunat_lee_estado():
    llamadas = []

    class _Resp:
        def __init__(self, cuerpo):
            self.cuerpo = cuerpo

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(self.cuerpo).encode()

    def abrir(req, timeout):
        llamadas.append(req.full_url)
        if "oauth2" in req.full_url:
            return _Resp({"access_token": "abc", "expires_in": 3600})
        return _Resp({"success": True, "data": {"estadoCp": "2"}})

    v = ValidadorSunat("20000000001", "id", "secreto", abrir=abrir)
    c = Comprobante(tipo="01", serie="F001", numero=1, fecha_emision=date(2026, 12, 1), total=Decimal("10"))
    assert v.validar(c) == "ANULADO"
    assert v.validar(c) == "ANULADO"
    assert sum("oauth2" in u for u in llamadas) == 1  # el token se reutiliza
