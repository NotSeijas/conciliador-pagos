"""Avisos cuando algo necesita atención: por correo, por webhook (Slack, Discord,
Google Chat, n8n...) o solo en el log si no hay nada configurado."""

from __future__ import annotations

import json
import logging
import smtplib
import urllib.request
from email.message import EmailMessage

from .config import Config
from .modelos import Resultado

log = logging.getLogger(__name__)


def resumen_alertas(res: Resultado) -> str:
    lineas = []
    for orig, dup in res.duplicados:
        lineas.append(f"- Voucher repetido: {dup.archivo} usa la operación {dup.nro_operacion} de {orig.archivo}")
    for r in res.por_revisar:
        lineas.append(f"- Revisar {r.pago.archivo}: {r.motivo}")
    for p in res.ilegibles:
        lineas.append(f"- Ilegible {p.archivo}: {'; '.join(p.avisos)}")
    return "\n".join(lineas)


def enviar(asunto: str, cuerpo: str, cfg: Config) -> None:
    log.warning("%s\n%s", asunto, cuerpo)
    if cfg.webhook_url:
        try:
            datos = json.dumps({"text": f"*{asunto}*\n{cuerpo}", "content": f"**{asunto}**\n{cuerpo}"}).encode()
            req = urllib.request.Request(cfg.webhook_url, data=datos, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=10)
        except OSError as e:
            log.error("No se pudo enviar el webhook: %s", e)
    if cfg.smtp_host and cfg.alerta_correo:
        try:
            msg = EmailMessage()
            msg["Subject"], msg["From"], msg["To"] = asunto, cfg.smtp_usuario or cfg.alerta_correo, cfg.alerta_correo
            msg.set_content(cuerpo)
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_puerto, timeout=15) as s:
                s.starttls()
                if cfg.smtp_usuario:
                    s.login(cfg.smtp_usuario, cfg.smtp_clave)
                s.send_message(msg)
        except (OSError, smtplib.SMTPException) as e:
            log.error("No se pudo enviar el correo: %s", e)


def avisar_si_hace_falta(res: Resultado, cfg: Config) -> bool:
    if not res.hay_alertas:
        return False
    enviar("Conciliación: hay pagos que revisar", resumen_alertas(res), cfg)
    return True
