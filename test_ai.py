import os
import json
from dotenv import load_dotenv
from openai import OpenAI

# 1. Cargar configuración
load_dotenv()

api_key = os.getenv("AI_API_KEY")
model = os.getenv("AI_MODEL")
base_url = os.getenv("AI_BASE_URL")

print(f"🧠 Conectando con IA ({model})...")

client = OpenAI(
    api_key=api_key,
    base_url=base_url
)

# 2. Simulamos un correo de un cliente
correo_falso = """
De: Juan Pérez (jperez@constructora-andina.com)
Asunto: Cotización auditoría

Hola equipo,
Somos Constructora Andina S.A., una empresa mediana del sector construcción.
Necesitamos una auditoría externa para el año 2025. 
Nuestra facturación es de 2 millones anuales y tenemos 45 empleados.
Quedo atento.
Juan.
"""

# 3. Prompt para la IA (Instrucciones)
prompt_sistema = """
Eres un experto en extracción de datos.
Analiza el correo y extrae la información en formato JSON estricto.
Campos requeridos:
- cliente_nombre (Persona)
- empresa_razon_social
- tipo_servicio (usa uno de estos: auditoria_externa, auditoria_interna, inventarios_fisicos, outsourcing_contable, doing_business, otros)
- sector_economico
- resumen_necesidad
"""

print("📨 Enviando correo simulado a la IA...")

try:
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": prompt_sistema},
            {"role": "user", "content": correo_falso}
        ],
        response_format={"type": "json_object"}  # Esto fuerza a que devuelva JSON limpio
    )

    # 4. Procesar respuesta
    contenido = response.choices[0].message.content
    datos = json.loads(contenido)

    print("\n✅ ¡Respuesta de la IA recibida!")
    print("------------------------------------------------")
    print(json.dumps(datos, indent=4, ensure_ascii=False))
    print("------------------------------------------------")

    # Validación rápida
    if datos.get("tipo_servicio") == "auditoria_externa":
        print("🎯 La IA detectó correctamente el servicio.")
    else:
        print("⚠️ La IA falló en la clasificación.")

except Exception as e:
    print(f"❌ Error: {e}")