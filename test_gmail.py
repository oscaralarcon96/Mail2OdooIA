import os.path
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

# Si modificas los permisos (scopes), borra el archivo token.json
SCOPES = ['https://www.googleapis.com/auth/gmail.readonly', 'https://www.googleapis.com/auth/gmail.send']


def main():
    creds = None
    # 1. Busca si ya existe un token de acceso guardado
    if os.path.exists('token.json'):
        creds = Credentials.from_authorized_user_file('token.json', SCOPES)

    # 2. Si no hay credenciales válidas, inicia el login en el navegador
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            print("🌐 Abriendo navegador para autenticación...")
            flow = InstalledAppFlow.from_client_secrets_file(
                'credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)

        # Guarda las credenciales para la próxima vez
        with open('token.json', 'w') as token:
            token.write(creds.to_json())

    # 3. Conexión con el servicio de Gmail
    try:
        service = build('gmail', 'v1', credentials=creds)

        # --- PRUEBA: Leer los últimos 3 correos ---
        print("✅ Conexión con Gmail exitosa via API.")
        print("📨 Leyendo los últimos 3 correos de la bandeja de entrada...\n")

        results = service.users().messages().list(userId='me', labelIds=['INBOX'], maxResults=3).execute()
        messages = results.get('messages', [])

        if not messages:
            print('No se encontraron correos.')
        else:
            for message in messages:
                msg = service.users().messages().get(userId='me', id=message['id']).execute()
                headers = msg['payload']['headers']
                subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'Sin Asunto')
                sender = next((h['value'] for h in headers if h['name'] == 'From'), 'Desconocido')

                print(f"🔹 De: {sender}")
                print(f"   Asunto: {subject}")
                print("-" * 40)

    except Exception as error:
        print(f'❌ Ocurrió un error: {error}')


if __name__ == '__main__':
    main()