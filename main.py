import os
import json
import base64
import time
import re
import xmlrpc.client
from dotenv import load_dotenv
from openai import OpenAI
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from email.mime.text import MIMEText

# --- CONFIGURACIÓN INICIAL ---
load_dotenv()

# Credenciales Odoo
ODOO_URL = os.getenv('ODOO_URL')
ODOO_DB = os.getenv('ODOO_DB')
ODOO_USER = os.getenv('ODOO_USER')
ODOO_PASSWORD = os.getenv('ODOO_PASSWORD')

# Credenciales IA
client_ai = OpenAI(
    api_key=os.getenv("AI_API_KEY"),
    base_url=os.getenv("AI_BASE_URL")
)
AI_MODEL = os.getenv("AI_MODEL")

# Credenciales Gmail
SCOPES = ['https://www.googleapis.com/auth/gmail.modify']

# --- LISTA NEGRA DE TUS CORREOS (PARA QUE NO SE AUTO-CREEN LEADS) ---
# Agrega aquí todos los correos desde los que envías notificaciones o respuestas
MIS_CORREOS_INTERNOS = [
    # Agrega aquí los correos internos de tu empresa
    # Ejemplo: "ventas@tu-empresa.com", "info@tu-empresa.com"
]


# --- FUNCIONES AUXILIARES DE CONEXIÓN Y UTILIDADES ---

def conectar_odoo():
    """Conecta a Odoo y devuelve uid y modelos (Permitiendo valores None/Null)"""
    common = xmlrpc.client.ServerProxy(f'{ODOO_URL}/xmlrpc/2/common')
    uid = common.authenticate(ODOO_DB, ODOO_USER, ODOO_PASSWORD, {})
    models = xmlrpc.client.ServerProxy(f'{ODOO_URL}/xmlrpc/2/object', allow_none=True)
    return uid, models


def conectar_gmail():
    """Conecta a Gmail y devuelve el servicio"""
    creds = None
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.json', 'w') as token:
            token.write(creds.to_json())
    return build('gmail', 'v1', credentials=creds)


def extraer_cuerpo_email(payload):
    """Decodifica el cuerpo intentando obtener texto plano, o limpiando HTML como respaldo"""
    parts = [payload]
    if 'parts' in payload:
        parts = payload['parts']

    cuerpo_texto = ""
    cuerpo_html = ""

    for part in parts:
        mime_type = part.get('mimeType')
        body = part.get('body', {})
        data = body.get('data')

        if data:
            decoded_data = base64.urlsafe_b64decode(data).decode('utf-8')
            if mime_type == 'text/plain':
                cuerpo_texto += decoded_data
            elif mime_type == 'text/html':
                cuerpo_html += decoded_data

    if cuerpo_texto.strip():
        return cuerpo_texto
    elif cuerpo_html:
        texto_limpio = re.sub(r'<[^<]+?>', ' ', cuerpo_html)
        texto_limpio = re.sub(r'\s+', ' ', texto_limpio).strip()
        return texto_limpio

    return ""


def limpiar_texto_respuesta(texto):
    """Corta el historial de correos anteriores para que la IA no se confunda"""
    patrones_corte = [
        r"On .* wrote:",
        r"El .* escribió:",
        r"From:.*",
        r"De:.*",
        r"Sent from my iPhone",
        r"Enviado desde mi iPhone",
        r"________________",
        r"---------- Forwarded message"
    ]
    lineas = texto.split('\n')
    texto_nuevo = []
    for linea in lineas:
        detener = False
        for patron in patrones_corte:
            if re.search(patron, linea, re.IGNORECASE):
                detener = True
                break
        if detener: break
        texto_nuevo.append(linea)
    return "\n".join(texto_nuevo).strip()


def enviar_correo_gmail(service, destinatario, asunto, cuerpo_mensaje):
    """Envía un correo usando la API de Gmail"""
    try:
        message = MIMEText(cuerpo_mensaje)
        message['to'] = destinatario
        message['subject'] = asunto
        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode('utf-8')
        body = {'raw': raw_message}

        sent_message = service.users().messages().send(userId='me', body=body).execute()
        print(f"      🚀 Correo enviado a {destinatario} (ID: {sent_message['id']})")
        return True
    except Exception as e:
        print(f"      ❌ Error enviando correo: {e}")
        return False


# --- FUNCIONES LÓGICAS (IA y ODOO) ---

def analizar_con_ia(asunto, cuerpo):
    """Clasifica el correo filtrando Marketing/Spam pero aceptando Respuestas cortas"""
    prompt = """
    Eres un filtro de ventas para nuestra empresa.
    Tu trabajo es clasificar correos.

    CRITERIOS DE ACEPTACIÓN (es_oportunidad: true):
    1. INTENCIÓN DE COMPRA: El remitente quiere contratar o cotizar.
    2. FORMULARIOS WEB: Contiene "Nombre:", "Teléfono:", "Servicio:".
    3. RESPUESTAS CON INFORMACIÓN (CRUCIAL): Si el correo es una respuesta entregando datos técnicos (ej: "Tengo 50 empleados", "Mis activos son...", "Adjunto lo pedido"), MÁRCALO COMO TRUE.
       -> NO rechaces respuestas cortas solo porque falta el teléfono o el email.
       -> Si es una respuesta, Python usará el email del remitente.

    CRITERIOS DE RECHAZO (es_oportunidad: false):
    - Publicidad, Newsletters, Promociones (ej: "60% OFF", "Webinar").
    - Alertas de seguridad automáticas.

    MAPEO DE SERVICIOS:
    - "Auditoria" -> "auditoria_externa"
    - "Inventario", "Físico", "Mercadería" -> "inventarios_fisicos"
    - "Contabilidad", "Outsourcing" -> "outsourcing_contable"
    - "Doing Business" -> "doing_business"
    - Si no encaja -> "otros"

    Devuelve JSON estricto:
    {
        "es_oportunidad": true/false,
        "razon_rechazo": "...",
        "datos": {
            "cliente_nombre": "Nombre encontrado o null",
            "empresa": "Nombre empresa o null",
            "email": "Email EN EL TEXTO (Si no hay, pon null)",
            "telefono": "telefono o null",
            "tipo_servicio": "valor técnico",
            "resumen": "Resumen del contenido",
            "sector": null
        }
    }
    """
    contenido_email = f"Asunto: {asunto}\n\nCuerpo:\n{cuerpo}"
    try:
        response = client_ai.chat.completions.create(
            model=AI_MODEL,
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": contenido_email}
            ],
            response_format={"type": "json_object"}
        )
        return json.loads(response.choices[0].message.content)
    except Exception as e:
        print(f"❌ Error IA: {e}")
        return None


def buscar_o_crear_cliente(models, uid, datos_cliente):
    """Busca partner por email, si no existe lo crea"""
    email = datos_cliente.get('email')
    nombre_principal = datos_cliente.get('empresa') or datos_cliente.get('cliente_nombre') or 'Cliente Nuevo'

    # 1. Buscar
    domain = [['email', '=', email]]
    partners = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'res.partner', 'search_read', [domain],
                                 {'fields': ['id', 'name'], 'limit': 1})

    if partners:
        print(f"   👤 Cliente existente encontrado: {partners[0]['name']}")
        return partners[0]['id']
    else:
        # 2. Crear
        print(f"   ✨ Creando nuevo cliente: {nombre_principal}")
        vals = {
            'name': nombre_principal,
            'email': email,
            'phone': datos_cliente.get('telefono'),
            'mobile': datos_cliente.get('telefono'),
            'x_studio_sector_economico_1': datos_cliente.get('sector'),
            'company_type': 'company' if datos_cliente.get('empresa') else 'person'
        }
        partner_id = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'res.partner', 'create', [vals])
        return partner_id


# --- FUNCIONES CHECKLISTS Y PROPUESTAS ---

def generar_checklist_inicial(models, uid, lead_id, tipo_servicio):
    """Genera checklist basado en el servicio configurado en Odoo"""
    print(f"   📋 Generando checklist para: {tipo_servicio}...")

    domain = [['x_studio_service_type', '=', tipo_servicio]]
    campos_a_leer = ['id', 'x_name', 'x_studio_is_required']

    preguntas = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'x_checklist_definicion', 'search_read', [domain],
                                  {'fields': campos_a_leer})

    if not preguntas:
        print("      ⚠️ No hay preguntas definidas para este servicio en Odoo.")
        return []

    items_creados = []
    for p in preguntas:
        vals = {
            'x_name': p['x_name'],
            'x_studio_lead_id': lead_id,
            'x_studio_checklist_id': p['id'],
            'x_studio_state': 'pendiente',
            'x_studio_value_text': ''
        }
        item_id = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'x_checklist_item', 'create', [vals])

        items_creados.append({
            'item_id': item_id,
            'pregunta': p['x_name'],
            'es_requerido': p['x_studio_is_required'],
            'estado_actual': 'pendiente'
        })

    print(f"      ✅ Se crearon {len(items_creados)} ítems de checklist en Odoo.")
    return items_creados


def intentar_autocompletar_checklist(models, uid, items_creados, cuerpo_correo):
    """Vuelve a leer el correo con INFERENCIA"""
    print("   🤖 IA Analizando correo de nuevo para buscar respuestas...")
    lista_preguntas = [f"- ID {i['item_id']}: {i['pregunta']}" for i in items_creados]
    texto_preguntas = "\n".join(lista_preguntas)

    prompt = f"""
    Actúa como analista de datos. TU MISIÓN: Responder preguntas con INFERENCIA LÓGICA.
    Si el correo dice "zapatos", la respuesta a "Tipo de Inventario" es "Mercadería".
    No busques palabras exactas, usa la lógica.

    Preguntas a buscar: {texto_preguntas}

    Devuelve JSON: {{ "respuestas": [ {{ "id_item": 123, "encontrado": true, "valor": "..." }} ] }}
    """
    try:
        response = client_ai.chat.completions.create(
            model=AI_MODEL,
            messages=[{"role": "system", "content": prompt}, {"role": "user", "content": cuerpo_correo}],
            response_format={"type": "json_object"}
        )
        data = json.loads(response.choices[0].message.content)

        for r in data.get('respuestas', []):
            if r.get('encontrado') and r.get('valor'):
                print(f"      💡 ¡Dato encontrado!: {r['valor']} (Para ID: {r['id_item']})")
                models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'x_checklist_item', 'write', [
                    [r['id_item']],
                    {'x_studio_value_text': r['valor'], 'x_studio_state': 'completo'}
                ])
    except Exception as e:
        print(f"      ❌ Error autocompletando: {e}")


def gestionar_respuesta_automatica(models, uid, service, lead_id, datos_cliente, items_checklist):
    """Revisa si faltan ítems obligatorios. Si es así, envía correo."""
    destinatario = datos_cliente.get('email')

    # VERIFICACIÓN DE SEGURIDAD (No enviar a nosotros mismos)
    if not destinatario or destinatario in MIS_CORREOS_INTERNOS:
        print(f"      ⛔ Cancelado envío: El destinatario es inválido o interno ({destinatario}).")
        return

    print("   🤖 Analizando si falta información para enviar correo...")
    ids_items = [i['item_id'] for i in items_checklist]
    items_odoo = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'x_checklist_item', 'read', [ids_items],
                                   {'fields': ['id', 'x_studio_state']})

    faltantes_nombres = []
    for item_memoria in items_checklist:
        estado_actual = next((x['x_studio_state'] for x in items_odoo if x['id'] == item_memoria['item_id']),
                             'pendiente')
        if item_memoria['es_requerido'] and estado_actual != 'completo':
            faltantes_nombres.append(item_memoria['pregunta'])

    if not faltantes_nombres:
        print("      ✅ ¡Información completa! Pasamos a propuesta.")
        return

    print(f"      ⚠️ Faltan datos obligatorios: {faltantes_nombres}")
    prompt_redaccion = f"""
    Eres un asistente comercial de nuestra empresa.
    Cliente: {datos_cliente.get('cliente_nombre')}. Servicio: {datos_cliente.get('tipo_servicio')}.
    Pide esta información faltante: {", ".join(faltantes_nombres)}
    Redacta un correo corto, profesional y amable. Firma: "Equipo Comercial".
    """
    try:
        response = client_ai.chat.completions.create(
            model=AI_MODEL,
            messages=[{"role": "system", "content": prompt_redaccion}]
        )
        cuerpo_correo = response.choices[0].message.content
        asunto = f"Información requerida - {datos_cliente.get('tipo_servicio').title()}"

        enviado = enviar_correo_gmail(service, destinatario, asunto, cuerpo_correo)
        if enviado:
            models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'crm.lead', 'message_post', [lead_id], {
                'body': f"🤖 <b>IA Auto-respuesta:</b> Se envió correo solicitando: {', '.join(faltantes_nombres)}",
                'subtype_xmlid': 'mail.mt_note',
            })
    except Exception as e:
        print(f"      ❌ Error generando respuesta automática: {e}")


def verificar_y_generar_propuesta(models, uid, lead_id, datos_cliente, items_checklist):
    """Genera borrador de propuesta si todo está completo"""
    print("   ⚖️ Verificando si podemos generar propuesta...")

    mapa_requeridos = {i['item_id']: i['es_requerido'] for i in items_checklist}
    ids_items = [i['item_id'] for i in items_checklist]
    items_odoo = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'x_checklist_item', 'read', [ids_items],
                                   {'fields': ['id', 'x_name', 'x_studio_state', 'x_studio_value_text']})

    faltantes = []
    for item in items_odoo:
        es_requerido = mapa_requeridos.get(item['id'], False)
        esta_incompleto = item['x_studio_state'] != 'completo'
        if es_requerido and esta_incompleto:
            faltantes.append(item['x_name'])

    if faltantes:
        print(f"      ⏳ Aún faltan datos para la propuesta: {faltantes}")
        return False

    print("      🎉 ¡Toda la información lista! Generando borrador...")
    info_recolectada = "\n".join([f"- {i['x_name']}: {i['x_studio_value_text']}" for i in items_odoo])

    prompt_propuesta = f"""
    Actúas como Consultor Senior de nuestra empresa. Escribe un BORRADOR DE PROPUESTA COMERCIAL formal.
    Cliente: {datos_cliente.get('cliente_nombre')}. Servicio: {datos_cliente.get('tipo_servicio')}.
    Datos: {info_recolectada}
    Estructura: Saludo, Alcance, Metodología, Cierre. NO INCLUYAS PRECIOS.
    """
    try:
        response = client_ai.chat.completions.create(
            model=AI_MODEL,
            messages=[{"role": "system", "content": prompt_propuesta}]
        )
        texto_propuesta = response.choices[0].message.content
        models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'crm.lead', 'message_post', [lead_id], {
            'body': f"📄 <b>BORRADOR DE PROPUESTA GENERADO POR IA:</b><br><br><pre>{texto_propuesta}</pre>",
            'subtype_xmlid': 'mail.mt_note',
        })
        models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'crm.lead', 'write',
                          [[lead_id], {'x_studio_estado_flujo': 'listo_para_propuesta'}])
        print("      ✅ Borrador guardado en Odoo.")
        return True
    except Exception as e:
        print(f"      ❌ Error generando propuesta: {e}")
        return False


# --- FUNCIÓN PRINCIPAL ---

def main():
    try:
        uid, models = conectar_odoo()
        service = conectar_gmail()
    except Exception as e:
        print(f"❌ Error de conexión inicial: {e}")
        return

    try:
        results = service.users().messages().list(userId='me', labelIds=['INBOX', 'UNREAD'], maxResults=5).execute()
        messages = results.get('messages', [])
    except Exception as e:
        print(f"⚠️ Error leyendo Gmail: {e}")
        return

    if not messages:
        print(f"[{time.strftime('%H:%M:%S')}] 📭 No hay correos nuevos.")
        return

    print(f"[{time.strftime('%H:%M:%S')}] 📨 Se encontraron {len(messages)} correos nuevos. Procesando...")

    REMITENTES_IGNORADOS = ["no-reply", "accounts.google.com", "notifications", "alert", "security"]

    for msg in messages:
        try:
            msg_detail = service.users().messages().get(userId='me', id=msg['id']).execute()
            headers = msg_detail['payload']['headers']

            asunto = next((h['value'] for h in headers if h['name'] == 'Subject'), 'Sin Asunto')
            remitente = next((h['value'] for h in headers if h['name'] == 'From'), 'Desconocido')

            email_remitente = remitente
            if "<" in remitente:
                email_remitente = remitente.split("<")[1].replace(">", "")

            email_remitente = email_remitente.strip()  # Limpieza extra

            print(f"\n🔎 Analizando: {asunto} ({email_remitente})")

            # Filtro Spam
            es_spam = False
            for ignorado in REMITENTES_IGNORADOS:
                if ignorado in email_remitente.lower():
                    print(f"   🗑️ Ignorado automáticamente (Spam/Sistema)")
                    service.users().messages().modify(userId='me', id=msg['id'],
                                                      body={'removeLabelIds': ['UNREAD']}).execute()
                    es_spam = True
                    break
            if es_spam: continue

            cuerpo = extraer_cuerpo_email(msg_detail['payload'])

            # --- LIMPIEZA DE HISTORIAL DE RESPUESTAS (Vital para evitar duplicados) ---
            if "Re:" in asunto or "RE:" in asunto:
                print("   🧹 Correo de respuesta: Limpiando historial para que la IA no se confunda...")
                cuerpo = limpiar_texto_respuesta(cuerpo)
            # -------------------------------------------------------------------------

            resultado_ia = analizar_con_ia(asunto, cuerpo)

            if not resultado_ia or not resultado_ia.get('es_oportunidad'):
                print(
                    f"   ⛔ IA: No es oportunidad. Razón: {resultado_ia.get('razon_rechazo') if resultado_ia else 'Desconocida'}")
                continue

            print("   ✅ IA: ¡Es una oportunidad de venta!")
            datos = resultado_ia['datos']

            # Protección servicio nulo
            if not datos.get('tipo_servicio'):
                datos['tipo_servicio'] = 'otros'

            # --- LÓGICA BLINDADA DE EMAIL (La solución a tu problema) ---
            email_ia = datos.get('email')

            # 1. Si la IA detecta uno de MIS correos como cliente, ¡Es un error de lectura de historial!
            if email_ia in MIS_CORREOS_INTERNOS:
                print(f"   ⚠️ IA confundida: Detectó mi propio correo ({email_ia}) como cliente. Ignorando IA.")
                email_ia = None

            # 2. Prioridad: Si es una respuesta normal, el Header manda.
            if email_remitente not in MIS_CORREOS_INTERNOS:
                email_cliente = email_remitente
                if email_ia and email_ia != email_remitente:
                    print(f"   ℹ️ Usando email del remitente ({email_cliente}) en lugar del texto.")
            else:
                # Si el remitente SOY YO (caso WordPress), entonces sí confío en la IA
                email_cliente = email_ia

            # 3. Bloqueo final si no tenemos nada
            if not email_cliente:
                print("   ⛔ No hay email válido. (Remitente interno y sin datos en texto).")
                datos['email'] = False
            else:
                datos['email'] = email_cliente
            # ------------------------------------------------------------

            if datos['email']:
                partner_id = buscar_o_crear_cliente(models, uid, datos)

                # Búsqueda de Oportunidad EXISTENTE (Cualquiera abierta)
                domain_lead = [
                    ['partner_id', '=', partner_id],
                    ['type', '=', 'opportunity'],
                    ['stage_id.is_won', '=', False]
                ]
                leads_existentes = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'crm.lead', 'search',
                                                     [domain_lead], {'limit': 1, 'order': 'id desc'})

                if leads_existentes:
                    lead_id = leads_existentes[0]
                    print(f"   🔄 Cliente respondiendo. Usando oportunidad existente (ID: {lead_id}).")
                else:
                    vals_lead = {
                        'name': f"{datos['tipo_servicio'].upper()} - {datos.get('empresa') or datos.get('cliente_nombre')}",
                        'partner_id': partner_id,
                        'email_from': datos['email'],
                        'phone': datos.get('telefono'),
                        'partner_name': datos.get('empresa'),
                        'contact_name': datos.get('cliente_nombre'),
                        'x_studio_tipo_servicio': datos['tipo_servicio'],
                        'x_studio_resumen_necesidad': datos['resumen'],
                        'x_studio_estado_flujo': 'info_pendiente',
                        'description': cuerpo,
                        'type': 'opportunity'
                    }
                    lead_id = models.execute_kw(ODOO_DB, uid, ODOO_PASSWORD, 'crm.lead', 'create', [vals_lead])
                    print(f"   🎉 Nueva Oportunidad creada en Odoo con ID: {lead_id}")

                try:
                    items_checklist = generar_checklist_inicial(models, uid, lead_id, datos['tipo_servicio'])
                    if items_checklist:
                        intentar_autocompletar_checklist(models, uid, items_checklist, cuerpo)
                        propuesta_creada = verificar_y_generar_propuesta(models, uid, lead_id, datos, items_checklist)
                        if not propuesta_creada:
                            gestionar_respuesta_automatica(models, uid, service, lead_id, datos, items_checklist)

                except Exception as e_checklist:
                    print(f"   ❌ Error en Checklists: {e_checklist}")

            service.users().messages().modify(userId='me', id=msg['id'], body={'removeLabelIds': ['UNREAD']}).execute()
            print("   📩 Correo marcado como leído.")

        except Exception as e_general:
            print(f"   ❌ Error procesando mensaje específico: {e_general}")


if __name__ == '__main__':
    print("🤖 --- SERVICIO DE AGENTE IA INICIADO ---")
    while True:
        try:
            main()
            print("💤 Durmiendo 5 minutos...")
            time.sleep(300)
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"⚠️ Error: {e}")
            time.sleep(60)