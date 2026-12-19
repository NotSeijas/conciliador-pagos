"""Cruce de pagos con comprobantes.

Reglas:
1. Vouchers repetidos (mismo número de operación y medio) se separan como
   alerta: es el fraude más común, reenviar la misma captura dos veces.
2. Un pago se cruza con un comprobante pendiente del mismo monto y moneda,
   pagado dentro de una ventana de días alrededor de la emisión.
3. Si hay varios candidatos se puntúa: cercanía de fechas y parecido del
   nombre del voucher con el del cliente. Si el mejor no gana con claridad,
   el pago queda "por revisar" en lugar de adivinar.
4. Los pagos que sobran se prueban de a dos para cubrir comprobantes pagados
   en partes (adelanto + saldo).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import combinations

from rapidfuzz import fuzz

from .modelos import Comprobante, Cruce, Pago, Resultado, Revision
from .texto import normalizar

TOLERANCIA = Decimal("0.01")
PALABRAS_RUIDO = {"sac", "s.a.c.", "eirl", "e.i.r.l.", "srl", "sa", "s.a.", "de", "la", "el", "y"}


@dataclass
class Reglas:
    dias_antes: int = 3       # pago anticipado: hasta 3 días antes de emitir
    dias_despues: int = 30    # crédito: hasta 30 días después
    ventaja_minima: float = 15.0
    pagos_en_partes: bool = True


def _limpiar_nombre(nombre: str) -> str:
    return " ".join(p for p in normalizar(nombre).replace(",", " ").split() if p not in PALABRAS_RUIDO)


def parecido_nombre(a: str | None, b: str | None) -> float:
    """0 a 100: qué tanto se parece el nombre del voucher al del cliente."""
    if not a or not b:
        return 0.0
    return float(fuzz.token_set_ratio(_limpiar_nombre(a), _limpiar_nombre(b)))


def _dentro_de_ventana(fecha_pago: date, emision: date, reglas: Reglas) -> bool:
    dias = (fecha_pago - emision).days
    return -reglas.dias_antes <= dias <= reglas.dias_despues


def puntaje(pago: Pago, comp: Comprobante) -> float:
    """0 a 100: 60 % cercanía de fechas (pierde 2 puntos por día) y 40 % parecido del nombre."""
    dias = abs((pago.fecha - comp.fecha_emision).days)
    cercania = max(0, 100 - dias * 2)
    return round(cercania * 0.6 + parecido_nombre(pago.contraparte, comp.cliente_nombre) * 0.4, 1)


def detectar_duplicados(pagos: list[Pago], historial: list[Pago] | None = None) -> tuple[list[Pago], list[tuple[Pago, Pago]]]:
    """Separa los vouchers cuyo número de operación ya apareció (en este lote o antes)."""
    vistos: dict[tuple[str, str], Pago] = {(p.medio, p.nro_operacion): p for p in historial or [] if p.nro_operacion}
    unicos, duplicados = [], []
    for p in pagos:
        clave = (p.medio, p.nro_operacion or "")
        if p.nro_operacion and clave in vistos:
            duplicados.append((vistos[clave], p))
            continue
        if p.nro_operacion:
            vistos[clave] = p
        unicos.append(p)
    return unicos, duplicados


def conciliar(
    pagos: list[Pago], comprobantes: list[Comprobante], reglas: Reglas | None = None,
    historial: list[Pago] | None = None,
) -> Resultado:
    """historial: pagos ya conciliados antes; solo sirven para detectar vouchers repetidos."""
    reglas = reglas or Reglas()
    res = Resultado()

    legibles = []
    for p in pagos:
        if p.completo:
            legibles.append(p)
            continue
        if not p.avisos:
            p.avisos = [m for falta, m in ((p.monto is None, "No se encontró el monto"),
                                          (p.fecha is None, "No se encontró la fecha")) if falta]
        res.ilegibles.append(p)
    pagos, res.duplicados = detectar_duplicados(legibles, historial)

    # Las notas de crédito no se cobran; solo facturas y boletas pendientes.
    pendientes = [c for c in comprobantes if c.tipo in ("01", "03") and c.estado_pago == "pendiente"]

    # Todos los pares posibles, de mejor a peor puntaje.
    candidatos: dict[int, list[tuple[float, Comprobante]]] = {}
    for i, p in enumerate(pagos):
        for c in pendientes:
            if c.moneda == p.moneda and abs(c.total - p.monto) <= TOLERANCIA and _dentro_de_ventana(p.fecha, c.fecha_emision, reglas):
                candidatos.setdefault(i, []).append((puntaje(p, c), c))

    usados_pago: set[int] = set()
    usados_comp: set[int] = set()
    orden = sorted(candidatos.items(), key=lambda kv: -max(s for s, _ in kv[1]))
    for i, lista in orden:
        libres = sorted([(s, c) for s, c in lista if id(c) not in usados_comp], key=lambda x: -x[0])
        if not libres:
            continue
        p = pagos[i]
        mejor_s, mejor_c = libres[0]
        if len(libres) > 1 and mejor_s - libres[1][0] < reglas.ventaja_minima:
            res.por_revisar.append(Revision(
                pago=p, candidatos=[c for _, c in libres[:5]],
                motivo=f"{len(libres)} comprobantes de S/ {p.monto} en fechas cercanas",
            ))
            usados_pago.add(i)
            continue
        res.conciliados.append(Cruce(comprobante=mejor_c, pagos=[p], puntaje=mejor_s))
        usados_pago.add(i)
        usados_comp.add(id(mejor_c))

    sobrantes = [p for i, p in enumerate(pagos) if i not in usados_pago]

    if reglas.pagos_en_partes:
        for c in pendientes:
            if id(c) in usados_comp:
                continue
            for a, b in combinations([p for p in sobrantes if p.moneda == c.moneda], 2):
                if abs(a.monto + b.monto - c.total) <= TOLERANCIA and all(
                    _dentro_de_ventana(x.fecha, c.fecha_emision, reglas) for x in (a, b)
                ):
                    res.conciliados.append(Cruce(
                        comprobante=c, pagos=[a, b], tipo="partes",
                        puntaje=round((puntaje(a, c) + puntaje(b, c)) / 2, 1),
                        detalle=f"Pagado en 2 partes: S/ {a.monto} + S/ {b.monto}",
                    ))
                    usados_comp.add(id(c))
                    sobrantes = [p for p in sobrantes if p is not a and p is not b]
                    break

    res.pagos_sin_comprobante = sobrantes
    res.comprobantes_pendientes = [c for c in pendientes if id(c) not in usados_comp]
    return res
