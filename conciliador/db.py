"""Base de datos con SQLAlchemy Core: SQLite por defecto, MySQL o PostgreSQL por DATABASE_URL."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Column, Date, DateTime, ForeignKey, Integer, MetaData, Numeric, String, Table, Text,
    UniqueConstraint, create_engine, insert, select, update,
)
from sqlalchemy.engine import Engine

from .modelos import Comprobante, Pago, Resultado

meta = MetaData()

comprobantes = Table(
    "comprobantes", meta,
    Column("id", Integer, primary_key=True),
    Column("ruc_emisor", String(11)),
    Column("tipo", String(2), nullable=False),
    Column("serie", String(4), nullable=False),
    Column("numero", Integer, nullable=False),
    Column("fecha_emision", Date, nullable=False),
    Column("cliente_doc", String(15)),
    Column("cliente_nombre", String(200)),
    Column("moneda", String(3), nullable=False, default="PEN"),
    Column("total", Numeric(12, 2), nullable=False),
    Column("igv", Numeric(12, 2), nullable=False, default=0),
    Column("estado_pago", String(15), nullable=False, default="pendiente"),
    Column("estado_sunat", String(20)),
    UniqueConstraint("ruc_emisor", "tipo", "serie", "numero", name="uq_comprobante"),
)

pagos = Table(
    "pagos", meta,
    Column("id", Integer, primary_key=True),
    Column("archivo", String(255)),
    Column("huella", String(64), unique=True),
    Column("medio", String(20), nullable=False),
    Column("monto", Numeric(12, 2)),
    Column("moneda", String(3), nullable=False, default="PEN"),
    Column("fecha", Date),
    Column("hora", String(5)),
    Column("nro_operacion", String(30)),
    Column("contraparte", String(200)),
    Column("texto", Text),
    Column("estado", String(20), nullable=False, default="nuevo"),
    Column("procesado_en", DateTime, nullable=False, default=datetime.now),
)

conciliaciones = Table(
    "conciliaciones", meta,
    Column("id", Integer, primary_key=True),
    Column("pago_id", ForeignKey("pagos.id"), nullable=False),
    Column("comprobante_id", ForeignKey("comprobantes.id"), nullable=False),
    Column("tipo", String(10), nullable=False),
    Column("puntaje", Numeric(5, 1)),
    Column("creado_en", DateTime, nullable=False, default=datetime.now),
)


def conectar(url: str) -> Engine:
    motor = create_engine(url, future=True)
    meta.create_all(motor)
    return motor


def guardar_comprobantes(motor: Engine, lista: list[Comprobante]) -> int:
    """Inserta los comprobantes nuevos; los que ya existen se ignoran. Devuelve cuántos entraron."""
    nuevos = 0
    with motor.begin() as cx:
        for c in lista:
            existe = cx.execute(select(comprobantes.c.id).where(
                comprobantes.c.ruc_emisor == c.ruc_emisor, comprobantes.c.tipo == c.tipo,
                comprobantes.c.serie == c.serie, comprobantes.c.numero == c.numero,
            )).first()
            if existe:
                continue
            cx.execute(insert(comprobantes).values(
                ruc_emisor=c.ruc_emisor, tipo=c.tipo, serie=c.serie, numero=c.numero,
                fecha_emision=c.fecha_emision, cliente_doc=c.cliente_doc, cliente_nombre=c.cliente_nombre,
                moneda=c.moneda, total=c.total, igv=c.igv, estado_pago=c.estado_pago,
            ))
            nuevos += 1
    return nuevos


def pago_existe(motor: Engine, huella: str) -> bool:
    with motor.connect() as cx:
        return cx.execute(select(pagos.c.id).where(pagos.c.huella == huella)).first() is not None


def guardar_pago(motor: Engine, p: Pago, huella: str) -> int:
    with motor.begin() as cx:
        r = cx.execute(insert(pagos).values(
            archivo=p.archivo, huella=huella, medio=p.medio, monto=p.monto, moneda=p.moneda,
            fecha=p.fecha, hora=p.hora, nro_operacion=p.nro_operacion, contraparte=p.contraparte,
            texto=p.texto, estado="nuevo",
        ))
        return r.inserted_primary_key[0]


def cargar_pendientes(motor: Engine) -> tuple[list[Pago], list[Comprobante], list[Pago]]:
    """Pagos aún no conciliados, comprobantes por cobrar y pagos ya conciliados (historial)."""
    with motor.connect() as cx:
        filas_p = cx.execute(select(pagos).where(pagos.c.estado.in_(["nuevo", "revisar", "sin_comprobante", "ilegible"]))).mappings()
        lista_p = [Pago(
            id=f["id"], medio=f["medio"], monto=f["monto"], moneda=f["moneda"], fecha=f["fecha"], hora=f["hora"],
            nro_operacion=f["nro_operacion"], contraparte=f["contraparte"], archivo=f["archivo"], texto=f["texto"] or "",
        ) for f in filas_p]
        # Un voucher ya conciliado también cuenta para detectar duplicados.
        filas_ok = cx.execute(select(pagos).where(pagos.c.estado == "conciliado")).mappings()
        ya_usados = [Pago(id=f["id"], medio=f["medio"], monto=f["monto"], moneda=f["moneda"], fecha=f["fecha"],
                          nro_operacion=f["nro_operacion"], archivo=f["archivo"]) for f in filas_ok]
        filas_c = cx.execute(select(comprobantes).where(comprobantes.c.estado_pago == "pendiente")).mappings()
        lista_c = [Comprobante(
            id=f["id"], tipo=f["tipo"], serie=f["serie"], numero=f["numero"], fecha_emision=f["fecha_emision"],
            total=f["total"], cliente_nombre=f["cliente_nombre"] or "", cliente_doc=f["cliente_doc"] or "",
            ruc_emisor=f["ruc_emisor"] or "", moneda=f["moneda"], igv=f["igv"],
        ) for f in filas_c]
    return lista_p, lista_c, ya_usados


def registrar_resultado(motor: Engine, res: Resultado) -> None:
    """Marca comprobantes cobrados y el estado de cada pago."""
    with motor.begin() as cx:
        for cruce in res.conciliados:
            cx.execute(update(comprobantes).where(comprobantes.c.id == cruce.comprobante.id).values(estado_pago="pagado"))
            for p in cruce.pagos:
                cx.execute(update(pagos).where(pagos.c.id == p.id).values(estado="conciliado"))
                cx.execute(insert(conciliaciones).values(
                    pago_id=p.id, comprobante_id=cruce.comprobante.id, tipo=cruce.tipo, puntaje=cruce.puntaje,
                ))
        for estado, lista in (
            ("revisar", [r.pago for r in res.por_revisar]),
            ("sin_comprobante", res.pagos_sin_comprobante),
            ("ilegible", res.ilegibles),
            ("duplicado", [d for _, d in res.duplicados]),
        ):
            for p in lista:
                if p.id is not None:
                    cx.execute(update(pagos).where(pagos.c.id == p.id).values(estado=estado))
