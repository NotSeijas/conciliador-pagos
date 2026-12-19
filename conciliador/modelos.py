"""Estructuras de datos del conciliador."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

TIPOS_COMPROBANTE = {"01": "Factura", "03": "Boleta", "07": "Nota de crédito", "08": "Nota de débito"}


@dataclass
class Pago:
    """Datos leídos de un voucher o constancia de pago."""

    medio: str                      # yape, plin, bcp, interbank, bbva, scotiabank, deposito, otro
    monto: Decimal | None
    fecha: date | None
    hora: str | None = None
    nro_operacion: str | None = None
    contraparte: str | None = None  # nombre que aparece en el voucher (ordenante o destinatario)
    moneda: str = "PEN"
    archivo: str | None = None
    texto: str = ""
    id: int | None = None
    avisos: list[str] = field(default_factory=list)

    @property
    def completo(self) -> bool:
        return self.monto is not None and self.fecha is not None


@dataclass
class Comprobante:
    """Factura o boleta electrónica (formato SUNAT)."""

    tipo: str                       # 01 factura, 03 boleta, 07 nota de crédito
    serie: str
    numero: int
    fecha_emision: date
    total: Decimal
    cliente_nombre: str = ""
    cliente_doc: str = ""
    ruc_emisor: str = ""
    moneda: str = "PEN"
    igv: Decimal = Decimal("0.00")
    estado_pago: str = "pendiente"
    id: int | None = None

    @property
    def codigo(self) -> str:
        return f"{self.serie}-{self.numero}"

    @property
    def tipo_nombre(self) -> str:
        return TIPOS_COMPROBANTE.get(self.tipo, self.tipo)


@dataclass
class Cruce:
    """Un pago (o varios) asignado a un comprobante."""

    comprobante: Comprobante
    pagos: list[Pago]
    puntaje: float
    tipo: str = "exacto"            # exacto | partes
    detalle: str = ""


@dataclass
class Revision:
    """Pago con más de un comprobante posible: lo decide una persona."""

    pago: Pago
    candidatos: list[Comprobante]
    motivo: str


@dataclass
class Resultado:
    conciliados: list[Cruce] = field(default_factory=list)
    por_revisar: list[Revision] = field(default_factory=list)
    pagos_sin_comprobante: list[Pago] = field(default_factory=list)
    comprobantes_pendientes: list[Comprobante] = field(default_factory=list)
    duplicados: list[tuple[Pago, Pago]] = field(default_factory=list)
    ilegibles: list[Pago] = field(default_factory=list)

    @property
    def hay_alertas(self) -> bool:
        return bool(self.duplicados or self.por_revisar or self.ilegibles)
