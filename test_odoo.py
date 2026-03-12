import xmlrpc.client
import os
from dotenv import load_dotenv

# 1. Cargar credenciales
load_dotenv()

url = os.getenv('ODOO_URL')
db = os.getenv('ODOO_DB')
username = os.getenv('ODOO_USER')
password = os.getenv('ODOO_PASSWORD')

print(f"🔄 Conectando a {url}...")

# 2. Conexión (Login)
common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common')
uid = common.authenticate(db, username, password, {})

if uid:
    print(f"✅ ¡Conexión Exitosa! UID del usuario: {uid}")

    # Preparar el modelo para ejecutar comandos
    models = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object')

    # --- PRUEBA 1: LEER TUS CAMPOS PERSONALIZADOS ---
    print("\n🔍 Buscando oportunidades existentes...")
    # Buscamos 1 oportunidad cualquiera para ver si tiene los campos
    leads = models.execute_kw(db, uid, password, 'crm.lead', 'search_read',
                              [[]],  # Filtro vacío (trae todo)
                              {'fields': ['name', 'x_studio_tipo_servicio', 'x_studio_estado_flujo'], 'limit': 1}
                              )

    if leads:
        print(f"   Registro encontrado: {leads[0]['name']}")
        print(f"   Tipo Servicio actual: {leads[0].get('x_studio_tipo_servicio', 'Vacío')}")
    else:
        print("   No hay oportunidades aún, o no tienes permisos de lectura.")

    # --- PRUEBA 2: CREAR UNA OPORTUNIDAD DE PRUEBA ---
    print("\n✍️ Intentando crear una oportunidad de prueba desde Python...")

    nuevo_lead = {
        'name': 'PRUEBA PYTHON - Auditoría 2025',
        'x_studio_tipo_servicio': 'auditoria_externa',  # Usamos uno de tus valores válidos
        'x_studio_estado_flujo': 'info_pendiente',
        'x_studio_resumen_necesidad': 'Esta es una prueba de conexión automática.',
        'type': 'opportunity'  # Para que sea oportunidad y no iniciativa
    }

    try:
        lead_id = models.execute_kw(db, uid, password, 'crm.lead', 'create', [nuevo_lead])
        print(f"🎉 ¡ÉXITO! Se creó la oportunidad con ID: {lead_id}")
        print("   -> Ve a tu Odoo / CRM y verifica si apareció 'PRUEBA PYTHON'.")
    except Exception as e:
        print(f"❌ Error al crear: {e}")

else:
    print("❌ Falló la autenticación. Revisa tu .env (URL, DB, User, API Key).")