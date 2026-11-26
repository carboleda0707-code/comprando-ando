import configparser
import os
from dotenv import load_dotenv

load_dotenv()

config = configparser.ConfigParser()
config_file_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.ini")

if os.path.exists(config_file_path):
    config.read(config_file_path, encoding="utf-8")


def get_cfg(env_name: str, section: str, option: str, default: str = "") -> str:
    val = os.getenv(env_name)
    if val is not None and val.strip() != "":
        return val.strip()
    if config.has_option(section, option):
        ini_val = config.get(section, option, fallback=default).strip()
        if ini_val != "":
            return ini_val
    return default


# Datos Principales de la Empresa
NOMBRE_EMPRESA = get_cfg("NOMBRE_EMPRESA", "EMPRESA", "nombre", "Sistema Comercial")
TELEFONO_WHATSAPP = get_cfg("TELEFONO_WHATSAPP", "EMPRESA", "telefono_whatsapp", "")
CORREO_EMPRESA = get_cfg("CORREO_EMPRESA", "EMPRESA", "correo_contacto", "")
DIRECCION_EMPRESA = get_cfg("DIRECCION_EMPRESA", "EMPRESA", "direccion_local", "")

# Redes Sociales
INSTAGRAM_URL = get_cfg("INSTAGRAM_URL", "REDES_SOCIALES", "instagram", "")
FACEBOOK_URL = get_cfg("FACEBOOK_URL", "REDES_SOCIALES", "facebook", "")
TIKTOK_URL = get_cfg("TIKTOK_URL", "REDES_SOCIALES", "tiktok", "")
WHATSAPP_LINK = get_cfg("WHATSAPP_LINK", "REDES_SOCIALES", "whatsapp_url", "")

# URLs del Sistema / Despliegue
API_BASE_URL = get_cfg("API_BASE_URL", "SISTEMA", "api_base_url", "")
STREAMLIT_PANEL_URL = get_cfg("STREAMLIT_PANEL_URL", "SISTEMA", "streamlit_panel_url", "")

# Almacenamiento Cloudflare R2
R2_ACCESS_KEY_ID = get_cfg("R2_ACCESS_KEY_ID", "R2", "access_key_id", "")
R2_SECRET_ACCESS_KEY = get_cfg("R2_SECRET_ACCESS_KEY", "R2", "secret_access_key", "")
R2_BUCKET_NAME = get_cfg("R2_BUCKET_NAME", "R2", "bucket_name", "")
R2_ENDPOINT_URL = get_cfg("R2_ENDPOINT_URL", "R2", "endpoint_url", "")
R2_PUBLIC_URL = get_cfg("R2_PUBLIC_URL", "R2", "public_url", "")

# Credenciales de Correo Electrónico (SMTP)
SMTP_SERVER = get_cfg("SMTP_SERVER", "EMAIL_NOTIFICACIONES", "smtp_server", "smtp.gmail.com")
SMTP_PORT = int(get_cfg("SMTP_PORT", "EMAIL_NOTIFICACIONES", "smtp_port", "465"))
EMAIL_EMISOR = get_cfg("EMAIL_EMISOR", "EMAIL_NOTIFICACIONES", "email_emisor", "")
EMAIL_PASSWORD = get_cfg("EMAIL_PASSWORD", "EMAIL_NOTIFICACIONES", "email_password", "")

# Cuenta A: Notificaciones internas de nuevos pedidos (Ventas)
BREVO_VENTAS_API_KEY = get_cfg("BREVO_VENTAS_API_KEY", "BREVO_API", "brevo_ventas_api_key", "")
EMAIL_VENTAS_ORIGEN = get_cfg("EMAIL_VENTAS_ORIGEN", "BREVO_API", "email_ventas_origen", "")
EMAIL_DESTINO_VENTAS = get_cfg("EMAIL_DESTINO_VENTAS", "BREVO_API", "email_destino_ventas", "")

# Cuenta B: Notificaciones directas al cliente
BREVO_CLIENTES_API_KEY = get_cfg("BREVO_CLIENTES_API_KEY", "BREVO_API", "brevo_clientes_api_key", "")
EMAIL_CLIENTES_ORIGEN = get_cfg("EMAIL_CLIENTES_API_KEY", "BREVO_API", "email_clientes_origen", "")