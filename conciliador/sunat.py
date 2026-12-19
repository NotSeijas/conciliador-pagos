"""Consulta de validez de comprobantes en la API de SUNAT.

Antes de dar por cobrado un comprobante conviene confirmar que existe y que no
fue anulado. SUNAT ofrece la "Consulta Integrada de Validez de CPE" por API:
las credenciales (client_id y client_secret) se generan en SUNAT Operaciones
en Línea (menú "Credenciales de API SUNAT").

Sin credenciales, el validador trabaja en modo simulado (todo "ACEPTADO") para
poder probar el flujo completo.
"""

from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request

from .modelos import Comprobante

URL_TOKEN = "https://api-seguridad.sunat.gob.pe/v1/clientesextranet/{client_id}/oauth2/token/"
URL_VALIDAR = "https://api.sunat.gob.pe/v1/contribuyente/contribuyentes/{ruc}/validarcomprobante"
SCOPE = "https://api.sunat.gob.pe/v1/contribuyente/contribuyentes"

ESTADOS_CP = {"0": "NO EXISTE", "1": "ACEPTADO", "2": "ANULADO", "3": "AUTORIZADO", "4": "NO AUTORIZADO"}


class ErrorSunat(RuntimeError):
    pass


class ValidadorSunat:
    def __init__(self, ruc: str = "", client_id: str = "", client_secret: str = "", abrir=urllib.request.urlopen):
        self.ruc, self.client_id, self.client_secret = ruc, client_id, client_secret
        self._abrir = abrir
        self._token: str | None = None
        self._vence = 0.0

    @property
    def simulado(self) -> bool:
        return not (self.ruc and self.client_id and self.client_secret)

    def _pedir(self, req: urllib.request.Request) -> dict:
        try:
            with self._abrir(req, timeout=20) as r:
                return json.loads(r.read().decode())
        except OSError as e:
            raise ErrorSunat(f"SUNAT no respondió: {e}") from e

    def token(self) -> str:
        if self._token and time.time() < self._vence - 60:
            return self._token
        datos = urllib.parse.urlencode({
            "grant_type": "client_credentials", "scope": SCOPE,
            "client_id": self.client_id, "client_secret": self.client_secret,
        }).encode()
        resp = self._pedir(urllib.request.Request(URL_TOKEN.format(client_id=self.client_id), data=datos))
        if "access_token" not in resp:
            raise ErrorSunat(f"No se obtuvo token: {resp}")
        self._token = resp["access_token"]
        self._vence = time.time() + int(resp.get("expires_in", 3600))
        return self._token

    def validar(self, c: Comprobante) -> str:
        """Devuelve ACEPTADO, ANULADO, NO EXISTE, etc."""
        if self.simulado:
            return "ACEPTADO"
        cuerpo = json.dumps({
            "numRuc": c.ruc_emisor or self.ruc,
            "codComp": c.tipo,
            "numeroSerie": c.serie,
            "numero": str(c.numero),
            "fechaEmision": c.fecha_emision.strftime("%d/%m/%Y"),
            "monto": f"{c.total:.2f}",
        }).encode()
        req = urllib.request.Request(
            URL_VALIDAR.format(ruc=self.ruc), data=cuerpo,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.token()}"},
        )
        resp = self._pedir(req)
        if not resp.get("success"):
            raise ErrorSunat(resp.get("message", "Respuesta sin éxito"))
        return ESTADOS_CP.get(str(resp["data"].get("estadoCp")), "DESCONOCIDO")
