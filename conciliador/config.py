"""Configuración desde variables de entorno (o archivo .env)."""

from __future__ import annotations

import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:  # python-dotenv es opcional
    pass


@dataclass
class Config:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///conciliador.db")
    motor_lectura: str = os.getenv("MOTOR_LECTURA", "ocr")          # ocr | ia
    dias_antes: int = int(os.getenv("DIAS_ANTES", "3"))
    dias_despues: int = int(os.getenv("DIAS_DESPUES", "30"))
    # Alertas
    webhook_url: str = os.getenv("ALERTA_WEBHOOK_URL", "")
    alerta_correo: str = os.getenv("ALERTA_CORREO", "")
    smtp_host: str = os.getenv("SMTP_HOST", "")
    smtp_puerto: int = int(os.getenv("SMTP_PUERTO", "587"))
    smtp_usuario: str = os.getenv("SMTP_USUARIO", "")
    smtp_clave: str = os.getenv("SMTP_CLAVE", "")
    # API SUNAT (consulta de validez de comprobantes)
    sunat_ruc: str = os.getenv("SUNAT_RUC", "")
    sunat_client_id: str = os.getenv("SUNAT_CLIENT_ID", "")
    sunat_client_secret: str = os.getenv("SUNAT_CLIENT_SECRET", "")
