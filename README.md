# 🤖 Mail2OdooIA — Agente Comercial Automatizado

**Mail2OdooIA** es un agente de inteligencia artificial que monitorea tu bandeja de Gmail, detecta correos con oportunidades de venta y las gestiona automáticamente dentro del CRM de Odoo. Actúa como un SDR (Sales Development Representative) virtual, trabajando 24/7 sin intervención humana.

---

## 📌 ¿Qué hace exactamente?

```
Gmail (correos no leídos)
        ↓
  Filtro de Spam automático
        ↓
  IA analiza: ¿Es una oportunidad de venta?
        ↓ Sí
  Busca o crea el cliente en Odoo (res.partner)
        ↓
  Busca o crea la Oportunidad en el CRM (crm.lead)
        ↓
  Genera Checklist de preguntas según el tipo de servicio
        ↓
  IA intenta autocompletar el checklist con la info del correo
        ↓
  ¿Info completa? → Genera borrador de propuesta comercial en Odoo
  ¿Info incompleta? → Envía correo automático al cliente pidiendo los datos
```

---

## 🏢 Tipos de servicio gestionados

| Servicio | Identificador técnico |
|---|---|
| Auditoría Externa | `auditoria_externa` |
| Inventarios Físicos | `inventarios_fisicos` |
| Outsourcing Contable | `outsourcing_contable` |
| Doing Business | `doing_business` |
| Otros | `otros` |

> Puedes personalizar estos valores en `main.py` según los servicios de tu empresa.

---

## 📁 Estructura del proyecto

```
Mail2OdooIA/
├── main.py            # Agente principal (ejecutar esto)
├── test_ai.py         # Prueba de conexión con la IA
├── test_gmail.py      # Prueba de conexión con Gmail API
├── test_odoo.py       # Prueba de conexión con Odoo XML-RPC
├── ver_modelos.py     # Listar modelos personalizados en Odoo
├── credentials.json   # Credenciales OAuth2 de Google (NO subir a Git)
├── token.json         # Token de acceso Gmail generado automáticamente
└── .env               # Variables de entorno (NO subir a Git)
```

---

## ⚙️ Instalación y configuración

### 1. Clonar el repositorio

```bash
git clone <url-del-repo>
cd Mail2OdooIA
```

### 2. Crear y activar entorno virtual

```bash
python -m venv .venv
source .venv/bin/activate        # macOS/Linux
.venv\Scripts\activate           # Windows
```

### 3. Instalar dependencias

```bash
pip install openai google-auth google-auth-oauthlib google-api-python-client python-dotenv
```

### 4. Configurar variables de entorno

Crea un archivo `.env` en la raíz del proyecto con el siguiente contenido:

```env
# Odoo
ODOO_URL=https://tu-empresa.odoo.com
ODOO_DB=nombre_de_tu_base_de_datos
ODOO_USER=tu_usuario@email.com
ODOO_PASSWORD=tu_api_key_de_odoo

# IA (compatible con OpenAI o endpoints alternativos)
AI_API_KEY=sk-...
AI_BASE_URL=https://api.openai.com/v1
AI_MODEL=gpt-4o-mini
```

### 5. Configurar Gmail API

1. Ve a [Google Cloud Console](https://console.cloud.google.com/)
2. Crea un proyecto y habilita la **Gmail API**
3. Genera credenciales **OAuth 2.0 para aplicación de escritorio**
4. Descarga el archivo y guárdalo como `credentials.json` en la raíz del proyecto
5. La primera vez que ejecutes el agente, se abrirá el navegador para autorizar el acceso. Se generará `token.json` automáticamente.

### 6. Configurar correos internos

En `main.py`, edita la lista `MIS_CORREOS_INTERNOS` para incluir todas tus direcciones de correo internas. Esto evita que el agente se auto-procese:

```python
MIS_CORREOS_INTERNOS = [
    "ventas@tu-empresa.com",
    "info@tu-empresa.com",
]
```

---

## 🚀 Ejecución

### Modo producción (bucle automático cada 5 minutos)

```bash
python main.py
```

### Scripts de prueba individuales

```bash
python test_ai.py       # Verificar que la IA responde correctamente
python test_gmail.py    # Verificar conexión y lectura de Gmail
python test_odoo.py     # Verificar conexión a Odoo y crear lead de prueba
python ver_modelos.py   # Listar modelos personalizados (x_*) en Odoo
```

---

## 🛡️ Protecciones y seguridad

- **Lista negra de correos internos** — Previene que el sistema se procese a sí mismo o cree leads propios.
- **Filtro de spam automático** — Ignora remitentes como `no-reply`, `alerts`, `notifications`, `security`.
- **Limpieza de historial de respuestas** — Elimina el texto citado en correos "Re:" para que la IA analice solo el mensaje nuevo.
- **Lógica blindada de email** — Si la IA extrae por error un correo interno como cliente, se usa el header `From:` como fuente de verdad.

---

## 🧩 Modelos personalizados de Odoo requeridos

El sistema depende de los siguientes campos y modelos personalizados (creados con Odoo Studio):

**En `crm.lead`:**
- `x_studio_tipo_servicio` — Tipo de servicio solicitado
- `x_studio_estado_flujo` — Estado del flujo (`info_pendiente`, `listo_para_propuesta`)
- `x_studio_resumen_necesidad` — Resumen del correo del cliente

**Modelos personalizados:**
- `x_checklist_definicion` — Definición de las preguntas por tipo de servicio
- `x_checklist_item` — Respuestas del checklist por oportunidad

---

## 🔒 Archivos a excluir del repositorio (`.gitignore`)

```
.env
token.json
credentials.json
.venv/
__pycache__/
*.pyc
```

---

## 📄 Licencia

Uso interno de la empresa.
