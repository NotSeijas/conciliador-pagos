"""Extracción con IA: Claude lee la imagen del voucher y devuelve JSON validado.

Útil cuando el OCR falla: fotos torcidas, con reflejos o capturas recortadas.
Requiere el paquete `anthropic` y credenciales (`ant auth login` o la
variable ANTHROPIC_API_KEY).
"""

from __future__ import annotations

import base64
import json

from ..modelos import Pago
from ..texto import a_fecha, a_monto

MODELO = "claude-opus-5-5"

ESQUEMA = {
    "type": "object",
    "properties": {
        "es_voucher": {"type": "boolean", "description": "true si la imagen es un comprobante de pago o transferencia"},
        "medio": {
            "type": "string",
            "enum": ["yape", "plin", "bcp", "interbank", "bbva", "scotiabank", "bn", "deposito", "otro"],
        },
        "monto": {"type": "string", "description": "Monto pagado, solo números con punto decimal, ej. 1250.50. Vacío si no se ve."},
        "moneda": {"type": "string", "enum": ["PEN", "USD"]},
        "fecha": {"type": "string", "description": "Fecha de la operación en formato AAAA-MM-DD. Vacío si no se ve."},
        "hora": {"type": "string", "description": "Hora en formato 24 h HH:MM. Vacío si no se ve."},
        "nro_operacion": {"type": "string", "description": "Número o código de operación, solo dígitos. Vacío si no se ve."},
        "contraparte": {"type": "string", "description": "Nombre del ordenante o destinatario que aparece. Vacío si no hay."},
    },
    "required": ["es_voucher", "medio", "monto", "moneda", "fecha", "hora", "nro_operacion", "contraparte"],
    "additionalProperties": False,
}

INSTRUCCIONES = (
    "Eres un asistente contable en Perú. Te llega la imagen de un voucher de pago "
    "(Yape, Plin, transferencia o depósito bancario). Extrae los datos exactamente como "
    "aparecen; no inventes ni completes datos que no se ven: deja el campo vacío."
)


class ErrorIA(RuntimeError):
    pass


def extraer_con_ia(imagen: bytes, media_type: str, archivo: str | None = None, cliente=None) -> Pago:
    if cliente is None:
        import anthropic

        cliente = anthropic.Anthropic()

    respuesta = cliente.beta.messages.create(
        model=MODELO,
        max_tokens=2000,
        # Si el modelo declinara la solicitud, la API reintenta con el modelo de respaldo recomendado.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=INSTRUCCIONES,
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": ESQUEMA}},
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                             "data": base64.standard_b64encode(imagen).decode()}},
                {"type": "text", "text": "Extrae los datos de este voucher."},
            ],
        }],
    )

    if respuesta.stop_reason == "refusal":
        raise ErrorIA("La IA no procesó la imagen (refusal)")
    if respuesta.stop_reason == "max_tokens":
        raise ErrorIA("Respuesta incompleta de la IA")

    texto = next((b.text for b in respuesta.content if b.type == "text"), "")
    datos = json.loads(texto)
    pago = Pago(
        medio=datos["medio"],
        monto=a_monto(datos["monto"]) if datos["monto"] else None,
        fecha=a_fecha(datos["fecha"]),
        hora=datos["hora"] or None,
        nro_operacion="".join(c for c in datos["nro_operacion"] if c.isdigit()) or None,
        contraparte=datos["contraparte"] or None,
        moneda=datos["moneda"],
        archivo=archivo,
        texto=texto,
    )
    if not datos["es_voucher"]:
        pago.avisos.append("La imagen no parece un voucher de pago")
    if pago.monto is None:
        pago.avisos.append("No se encontró el monto")
    if pago.fecha is None:
        pago.avisos.append("No se encontró la fecha")
    return pago
