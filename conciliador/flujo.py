"""Flujo completo: importar comprobantes, leer vouchers, conciliar, guardar y reportar."""

from __future__ import annotations

import logging
import shutil
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.engine import Engine

from . import db
from .alertas import avisar_si_hace_falta
from .comprobantes import leer_comprobantes
from .conciliacion import Reglas, conciliar
from .config import Config
from .lectores import EXTENSIONES, huella, leer_voucher
from .modelos import Resultado
from .reporte import generar_reporte
from .sunat import ErrorSunat, ValidadorSunat

log = logging.getLogger(__name__)


@dataclass
class Resumen:
    leidos: int = 0
    repetidos: int = 0
    errores: int = 0
    resultado: Resultado | None = None
    reporte: Path | None = None


def importar_comprobantes(motor: Engine, ruta: str | Path, cfg: Config, validar: bool = False) -> tuple[int, int]:
    """Guarda los comprobantes; con validar=True consulta su estado en SUNAT y
    deja fuera de la cobranza los anulados o inexistentes."""
    lista = leer_comprobantes(ruta)
    nuevos = db.guardar_comprobantes(motor, lista)
    descartados = 0
    if validar:
        sunat = ValidadorSunat(cfg.sunat_ruc, cfg.sunat_client_id, cfg.sunat_client_secret)
        if sunat.simulado:
            log.warning("Sin credenciales SUNAT: validación simulada")
        with motor.begin() as cx:
            for c in lista:
                try:
                    estado = sunat.validar(c)
                except ErrorSunat as e:
                    log.error("%s: %s", c.codigo, e)
                    continue
                valores = {"estado_sunat": estado}
                if estado in ("ANULADO", "NO EXISTE", "NO AUTORIZADO"):
                    valores["estado_pago"] = "anulado"
                    descartados += 1
                t = db.comprobantes.c
                cx.execute(update(db.comprobantes).where(
                    t.tipo == c.tipo, t.serie == c.serie, t.numero == c.numero, t.ruc_emisor == c.ruc_emisor,
                ).values(**valores))
    return nuevos, descartados


def leer_carpeta(motor: Engine, carpeta: str | Path, cfg: Config, mover_a: Path | None = None) -> Resumen:
    """Lee los vouchers nuevos de la carpeta y los guarda en la base."""
    resumen = Resumen()
    for archivo in sorted(Path(carpeta).iterdir()):
        if not archivo.is_file() or archivo.suffix.lower() not in EXTENSIONES:
            continue
        h = huella(archivo)
        if db.pago_existe(motor, h):
            resumen.repetidos += 1
            destino = "procesados"
        else:
            try:
                pago = leer_voucher(archivo, motor=cfg.motor_lectura)
                db.guardar_pago(motor, pago, h)
                resumen.leidos += 1
                destino = "procesados"
                log.info("%s -> %s S/ %s %s op. %s", archivo.name, pago.medio, pago.monto, pago.fecha, pago.nro_operacion)
            except Exception as e:  # un archivo dañado no debe detener el lote
                log.exception("No se pudo leer %s: %s", archivo.name, e)
                resumen.errores += 1
                destino = "errores"
        if mover_a:
            (mover_a / destino).mkdir(parents=True, exist_ok=True)
            shutil.move(str(archivo), mover_a / destino / archivo.name)
    return resumen


def conciliar_y_reportar(motor: Engine, cfg: Config, salida: str | Path) -> tuple[Resultado, Path]:
    pagos, comprobantes, historial = db.cargar_pendientes(motor)
    res = conciliar(pagos, comprobantes, Reglas(cfg.dias_antes, cfg.dias_despues), historial=historial)
    db.registrar_resultado(motor, res)
    ruta = generar_reporte(res, salida)
    avisar_si_hace_falta(res, cfg)
    return res, ruta


def procesar(carpeta: str | Path, cfg: Config, salida: str | Path, mover: bool = False) -> Resumen:
    motor = db.conectar(cfg.database_url)
    carpeta = Path(carpeta)
    resumen = leer_carpeta(motor, carpeta, cfg, mover_a=carpeta if mover else None)
    resumen.resultado, resumen.reporte = conciliar_y_reportar(motor, cfg, salida)
    return resumen
