import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

load_dotenv()

from config import NOMBRE_EMPRESA, STREAMLIT_PANEL_URL
from routers import (
    acumulativo,
    auth_web,
    clientes,
    cobranzas,
    compras,
    logistica,
    productos,
    proveedores,
    reportes,
    ventas,
    web_publica,
)

app = FastAPI(
    title=f"{NOMBRE_EMPRESA} - Sistema Modular API",
    version="5.0",
    description="API RESTful unificada para gestión de inventarios, e-commerce y cobranzas acumulativas.",
)

# --- CONFIGURACIÓN DE CORS ---
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --- REDIRECCIONES Y CONFIGURACIÓN BASE ---
@app.get("/")
def home():
    return RedirectResponse(url="/web/index.html")


@app.get("/admin")
@app.get("/panel")
def redirigir_admin():
    panel_url = STREAMLIT_PANEL_URL or os.getenv("STREAMLIT_PANEL_URL", "http://localhost:8501")
    return RedirectResponse(url=panel_url)


@app.get("/config/empresa")
def config_empresa_fallback():
    """Fallback de configuración pública si no está sobrescrito por web_publica."""
    r2_url = (os.getenv("R2_PUBLIC_URL") or os.getenv("CLOUDFLARE_R2_PUBLIC_URL") or "").strip()
    whatsapp = (os.getenv("TELEFONO_WHATSAPP") or os.getenv("WHATSAPP_NUMERO") or "").strip()
    return JSONResponse(
        {
            "nombre": NOMBRE_EMPRESA,
            "r2_public_url": r2_url,
            "telefono_whatsapp": whatsapp,
            "direccion": os.getenv("EMPRESA_DIRECCION", ""),
            "correo": os.getenv("EMPRESA_CORREO", ""),
            "redes": {
                "whatsapp": f"https://wa.me/{''.join(ch for ch in whatsapp if ch.isdigit())}" if whatsapp else "",
                "instagram": os.getenv("RED_INSTAGRAM", ""),
                "facebook": os.getenv("RED_FACEBOOK", ""),
                "tiktok": os.getenv("RED_TIKTOK", ""),
            },
        }
    )


# --- ROUTERS DEL NEGOCIO ---
app.include_router(web_publica.router, tags=["Web Pública"])
app.include_router(ventas.router, prefix="/api", tags=["Ventas"])
app.include_router(clientes.router, prefix="/api", tags=["Clientes"])
app.include_router(proveedores.router, prefix="/api", tags=["Proveedores"])
app.include_router(productos.router, prefix="/api", tags=["Productos & Inventario"])
app.include_router(compras.router, prefix="/api", tags=["Compras"])
app.include_router(reportes.router, prefix="/api", tags=["Reportes"])
app.include_router(logistica.router, prefix="/api", tags=["Logística y Despachos"])
app.include_router(auth_web.router, tags=["Autenticación Web"])
app.include_router(acumulativo.router_acumulativo, tags=["Plan Acumulativo"])
app.include_router(cobranzas.router, tags=["Cobranzas y Abonos"])

# --- ARCHIVOS ESTÁTICOS ---
if os.path.exists("web"):
    app.mount("/web", StaticFiles(directory="web", html=True), name="web")
if os.path.exists("web/img"):
    app.mount("/img", StaticFiles(directory="web/img"), name="img")
