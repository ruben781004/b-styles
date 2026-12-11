# B STYLES

Aplicación web y API en FastAPI para gestión de barberías, reservas, favoritos, geolocalización y pagos en línea.

## Requisitos previos
- Python 3.10+
- MySQL Server
- Cuenta o credenciales de Mercado Pago (opcional según el entorno)

## Instalación local
1. Crea la base de datos ejecutando `BARBERIA.sql` en MySQL.
2. Copia `.env.example` a `.env` y completa tus credenciales.
3. Instala dependencias: `pip install -r requirements.txt`
4. Inicia el servidor: `uvicorn main:app --reload`