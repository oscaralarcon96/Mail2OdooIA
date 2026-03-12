import xmlrpc.client
import os
from dotenv import load_dotenv

load_dotenv()
url = os.getenv('ODOO_URL')
db = os.getenv('ODOO_DB')
username = os.getenv('ODOO_USER')
password = os.getenv('ODOO_PASSWORD')

print("🔌 Conectando...")
common = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/common')
uid = common.authenticate(db, username, password, {})
models = xmlrpc.client.ServerProxy(f'{url}/xmlrpc/2/object')

print("🔍 Buscando modelos personalizados (que empiezan con 'x_')...\n")

# Buscamos en la tabla maestra de modelos de Odoo ('ir.model')
modelos = models.execute_kw(db, uid, password, 'ir.model', 'search_read',
    [[('model', 'like', 'x_')]],
    {'fields': ['model', 'name']}
)

for m in modelos:
    print(f"👉 Nombre Humano: {m['name']}  |  Nombre Técnico: {m['model']}")