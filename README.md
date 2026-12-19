# Conciliador de pagos

Automatiza una tarea que en muchos negocios y estudios contables del Perú se hace a mano todos los días: **revisar las capturas de Yape, Plin y transferencias que mandan los clientes y cruzarlas con las facturas y boletas emitidas a SUNAT**.

Lee los vouchers (imágenes o PDF), extrae monto, fecha, hora y número de operación, los cruza con los comprobantes electrónicos, guarda todo en una base SQL y entrega un reporte en Excel. Avisa por correo o webhook cuando algo necesita a una persona.

![Vouchers de ejemplo](docs/vouchers-ejemplo.png)

> Todos los datos del repositorio son **ficticios** (empresa, RUC, clientes y números de operación).

## Qué resuelve

| Caso real | Qué hace el conciliador |
|---|---|
| Captura de Yape o Plin por WhatsApp | OCR local, sin internet ni costo por imagen |
| Constancia de transferencia en PDF | Lee el texto del PDF directamente |
| PDF escaneado o foto torcida | OCR sobre la imagen, o **IA (Claude)** con salida JSON validada |
| El cliente reenvía la misma captura | Detecta el número de operación repetido y alerta (fraude común) |
| Dos boletas del mismo monto el mismo día | No adivina: lo deja "por revisar" con los candidatos |
| Factura pagada en adelanto + saldo | Encuentra los dos pagos que suman el total |
| Pago sin comprobante emitido | Lo lista para emitir o investigar |
| Comprobante anulado en SUNAT | Lo excluye de la cobranza (API de validez de CPE) |
| Voucher recortado sin monto | Lo marca como ilegible con el motivo |

## Demo en un minuto

```bash
python -m venv .venv
.venv/Scripts/activate          # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python -m conciliador demo
```

```
Vouchers leídos: 10 | ya vistos: 0 | con error: 0
Conciliados: 5 | por revisar: 1 | pagos sin comprobante: 1 | por cobrar: 3 | vouchers repetidos: 1 | ilegibles: 1
Reporte: salida/reporte-demo.xlsx
```

El demo genera 9 comprobantes en XML UBL 2.1 y 10 vouchers que cubren todos los casos de la tabla, y produce un Excel con las hojas **Resumen, Conciliados, Por revisar, Pagos sin comprobante, Por cobrar y Alertas**.

## Uso diario

```bash
# 1. Cargar los comprobantes emitidos (carpeta de XML de SUNAT, un CSV o un Excel)
python -m conciliador importar ruta/xml/ --validar-sunat

# 2. Procesar la carpeta donde se guardan los vouchers
python -m conciliador procesar ruta/vouchers/ --mover --salida reportes/hoy.xlsx

# 3. O dejarlo corriendo: revisa la carpeta cada 5 minutos y avisa si hay alertas
python -m conciliador vigilar ruta/vouchers/ --cada 300
```

Con `--mover`, cada archivo pasa a `procesados/` o `errores/`. Un voucher ya procesado (misma huella SHA-256) nunca se lee dos veces. Para programarlo sin dejar una terminal abierta: Programador de tareas de Windows o `cron` con el comando `procesar`.

## Cómo funciona

```mermaid
flowchart LR
    A[Vouchers<br>PNG / JPG / PDF] --> B{¿PDF con texto?}
    B -- sí --> C[Texto del PDF]
    B -- no --> D[OCR local<br>o IA Claude]
    C --> E[Parser: medio, monto,<br>fecha, hora, operación]
    D --> E
    F[Comprobantes<br>XML UBL / CSV / Excel] --> G[(Base SQL)]
    S[API SUNAT<br>validez de CPE] -.-> G
    E --> G
    G --> H[Motor de conciliación]
    H --> I[Reporte Excel]
    H --> J[Alertas<br>correo / webhook]
```

**Reglas del cruce** ([`conciliacion.py`](conciliador/conciliacion.py)):

1. Se separan los vouchers repetidos (mismo medio y número de operación, también contra el historial).
2. Un pago cruza con un comprobante pendiente del **mismo monto y moneda**, pagado entre 3 días antes y 30 días después de la emisión (configurable).
3. Si hay varios candidatos, se puntúa de 0 a 100: 60 % cercanía de fechas y 40 % parecido entre el nombre del voucher y el del cliente (sin tildes ni "S.A.C.", con RapidFuzz). Si el mejor no supera al segundo por 15 puntos, **queda por revisar**.
4. Los pagos sobrantes se combinan de a dos para cubrir pagos en partes.
5. Las notas de crédito y los comprobantes anulados no entran a la cobranza.

## Estructura

```
conciliador/
  lectores/
    parser.py      texto del voucher -> Pago (regex tolerantes a errores de OCR)
    ocr.py         OCR local con RapidOCR (modelos ONNX, no requiere Tesseract)
    ia.py          Claude con salida estructurada (JSON Schema)
  comprobantes.py  XML UBL 2.1 de SUNAT y registros de ventas CSV/Excel
  conciliacion.py  motor de cruce
  db.py            SQLAlchemy Core: SQLite, MySQL o PostgreSQL
  sunat.py         API de consulta de validez de comprobantes (OAuth2)
  reporte.py       Excel con formato para el área contable
  alertas.py       correo SMTP y webhooks
  flujo.py         orquesta el proceso completo
muestras/generar.py  datos ficticios para el demo y las pruebas
tests/               36 pruebas (pytest), incluida una de punta a punta con OCR real
```

## Configuración

Copia `.env.example` a `.env`. Lo principal:

| Variable | Para qué |
|---|---|
| `DATABASE_URL` | `sqlite:///conciliador.db` por defecto; MySQL: `mysql+pymysql://usuario:clave@host/base` |
| `MOTOR_LECTURA` | `ocr` (local) o `ia` (Claude; `pip install anthropic` y `ant auth login` o `ANTHROPIC_API_KEY`) |
| `DIAS_ANTES`, `DIAS_DESPUES` | Ventana de días aceptada alrededor de la emisión |
| `ALERTA_WEBHOOK_URL`, `SMTP_*` | Dónde llegan las alertas |
| `SUNAT_RUC`, `SUNAT_CLIENT_ID`, `SUNAT_CLIENT_SECRET` | Credenciales de API SUNAT (se generan en SOL); sin ellas la validación se simula |

## Pruebas

```bash
pip install -r requirements-dev.txt
pytest -q
```

Cubren el parser (montos con coma o punto, fechas en español, fecha y hora pegadas por el OCR), cada regla del motor, la lectura de XML UBL y CSV, el flujo completo con base de datos y Excel, la extracción con IA (con un cliente simulado, sin red) y el cliente de SUNAT. GitHub Actions las corre en cada push.

## Próximos pasos

- Descarga automática de comprobantes recibidos desde SIRE (SUNAT).
- Conciliación contra el extracto bancario (CSV del banco) además de los vouchers.
- Panel web para resolver los "por revisar" con un clic.

---

Hecho por **Diego Seijas Vásquez** · [anclawebs.com](https://anclawebs.com) · [LinkedIn](https://www.linkedin.com/in/diego-antonio-seijas-vasquez-a798a9303/)
