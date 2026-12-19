"""Línea de comandos: python -m conciliador <comando>."""

from __future__ import annotations

import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

from . import db
from .alertas import enviar
from .config import Config
from .flujo import importar_comprobantes, procesar


def _imprimir(resumen) -> None:
    r = resumen.resultado
    print(f"Vouchers leídos: {resumen.leidos} | ya vistos: {resumen.repetidos} | con error: {resumen.errores}")
    print(f"Conciliados: {len(r.conciliados)} | por revisar: {len(r.por_revisar)} | "
          f"pagos sin comprobante: {len(r.pagos_sin_comprobante)} | por cobrar: {len(r.comprobantes_pendientes)} | "
          f"vouchers repetidos: {len(r.duplicados)} | ilegibles: {len(r.ilegibles)}")
    print(f"Reporte: {resumen.reporte}")


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="conciliador", description="Concilia vouchers de pago con comprobantes SUNAT.")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="comando", required=True)

    p = sub.add_parser("importar", help="Importa comprobantes (carpeta de XML, XML, CSV o Excel)")
    p.add_argument("ruta")
    p.add_argument("--validar-sunat", action="store_true", help="Consulta el estado de cada comprobante en SUNAT")

    p = sub.add_parser("procesar", help="Lee los vouchers de una carpeta, concilia y genera el reporte")
    p.add_argument("carpeta")
    p.add_argument("--salida", default="salida/conciliacion.xlsx")
    p.add_argument("--mover", action="store_true", help="Mueve cada archivo a procesados/ o errores/")
    p.add_argument("--motor", choices=["ocr", "ia"], help="Cómo leer imágenes (por defecto: MOTOR_LECTURA u ocr)")

    p = sub.add_parser("vigilar", help="Revisa la carpeta cada cierto tiempo y procesa lo nuevo")
    p.add_argument("carpeta")
    p.add_argument("--cada", type=int, default=300, help="Segundos entre revisiones (300 por defecto)")
    p.add_argument("--salida", default="salida/conciliacion.xlsx")
    p.add_argument("--motor", choices=["ocr", "ia"])

    p = sub.add_parser("demo", help="Genera datos ficticios y corre el flujo completo")
    p.add_argument("--salida", default="salida/reporte-demo.xlsx")

    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO if args.verbose else logging.WARNING,
                        format="%(asctime)s %(levelname)s %(message)s")
    cfg = Config()
    if getattr(args, "motor", None):
        cfg.motor_lectura = args.motor

    if args.comando == "importar":
        nuevos, descartados = importar_comprobantes(db.conectar(cfg.database_url), args.ruta, cfg, args.validar_sunat)
        print(f"Comprobantes nuevos: {nuevos}" + (f" | anulados o inexistentes en SUNAT: {descartados}" if args.validar_sunat else ""))

    elif args.comando == "procesar":
        _imprimir(procesar(args.carpeta, cfg, args.salida, mover=args.mover))

    elif args.comando == "vigilar":
        print(f"Vigilando {args.carpeta} cada {args.cada} s (Ctrl+C para salir)")
        while True:
            try:
                if any(f.is_file() for f in Path(args.carpeta).iterdir()):
                    print(f"[{datetime.now():%H:%M:%S}]", end=" ")
                    _imprimir(procesar(args.carpeta, cfg, args.salida, mover=True))
            except KeyboardInterrupt:
                return 0
            except Exception as e:  # sigue vigilando, pero avisa
                logging.exception("Falló una vuelta")
                enviar("Conciliación: error en el proceso automático", str(e), cfg)
            time.sleep(args.cada)

    elif args.comando == "demo":
        from muestras.generar import generar

        base = Path("salida/demo")
        rutas = generar(base)
        cfg.database_url = f"sqlite:///{(base / 'demo.db').as_posix()}"
        (base / "demo.db").unlink(missing_ok=True)
        importar_comprobantes(db.conectar(cfg.database_url), rutas["comprobantes"], cfg, validar=True)
        _imprimir(procesar(rutas["vouchers"], cfg, args.salida))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
