import sys
import os
import socket
from dotenv import load_dotenv

load_dotenv()

current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.append(current_dir)

import streamlit as st
from config import NOMBRE_EMPRESA, API_BASE_URL
from modules.login_admin import render_login_admin
from modules.notificaciones_ui import render_live_notifications_widget

from modules.inventario_ui import render_inventario
from modules.ventas_ui import render_ventas
from modules.logistica_ui import render_logistica
from modules.compras_ui import render_compras
from modules.proveedores_ui import render_proveedores
from modules.clientes_ui import render_clientes
from modules.reportes_ui import render_reportes
from modules.home_admin_ui import render_home_admin
from modules.cobranzas_ui import render_gestion_cobranzas
from modules.dashboard_ui import render_dashboard_admin

st.set_page_config(
    page_title=f"{NOMBRE_EMPRESA} - Sistema Modular",
    page_icon="🛍️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .stButton > button:hover {
        border-color: #f97316 !important;
        color: #f97316 !important;
    }
    div[data-testid="stSidebar"] [role="radiogroup"] label[data-checked="true"] > div:first-child {
        background-color: #f97316 !important;
        border-color: #f97316 !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def obtener_url_api():
    if API_BASE_URL:
        return API_BASE_URL.strip()

    railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if railway_domain:
        return railway_domain if railway_domain.startswith("http") else f"https://{railway_domain}"

    es_nube = os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("PORT")
    if es_nube:
        return ""

    try:
        hostname = socket.gethostname().lower()
        if "localhost" in hostname or "desktop" in hostname or os.getenv("USERNAME") or os.getenv("USER"):
            return "http://localhost:8000"
    except Exception:
        pass

    return "http://localhost:8000"


base_url = obtener_url_api().rstrip("/")
if not base_url:
    st.session_state["API_URL"] = "/api"
elif base_url.endswith("/api"):
    st.session_state["API_URL"] = base_url
else:
    st.session_state["API_URL"] = f"{base_url}/api"

# --- ESTADOS DE SESIÓN ---
if "autenticado" not in st.session_state:
    st.session_state["autenticado"] = False
if "usuario_actual" not in st.session_state:
    st.session_state["usuario_actual"] = None
if "rol_actual" not in st.session_state:
    st.session_state["rol_actual"] = None

# --- EVALUACIÓN DE LOGIN DEL PANEL ---
if not st.session_state["autenticado"]:
    render_login_admin()
    st.stop()

# --- WIDGET DE NOTIFICACIONES EN TIEMPO REAL ---
render_live_notifications_widget(st.session_state["API_URL"])

# --- INFORMACIÓN Y CERRAR SESIÓN EN SIDEBAR ---
st.sidebar.markdown(f"👤 **Usuario:** {st.session_state['usuario_actual']}")
st.sidebar.markdown(f"🛡️ **Rol:** `{st.session_state['rol_actual']}`")
st.sidebar.caption(f"🔌 **API Activa:** `{st.session_state['API_URL']}`")

if st.sidebar.button("🔒 Cerrar Sesión", use_container_width=True):
    st.session_state["autenticado"] = False
    st.session_state["usuario_actual"] = None
    st.session_state["rol_actual"] = None
    st.rerun()

# --- MENÚ LATERAL INTELIGENTE ---
rol_actual_str = str(st.session_state["rol_actual"] or "").strip()

es_administrador = "Administrador" in rol_actual_str
es_ventas = "Ventas" in rol_actual_str
es_logistica = "Logística" in rol_actual_str or "Despacho" in rol_actual_str
es_inventario = "Inventario" in rol_actual_str

modulos_disponibles = []

if es_administrador:
    modulos_disponibles = [
        "📊 Panel Ejecutivo",
        "📦 Inventario",
        "💳 Ventas",
        "✨ Cobranzas Acumulativas",
        "🚚 Logística",
        "📥 Compras",
        "🏭 Proveedores",
        "👥 Clientes",
        "📊 Reportes",
        "🌐 Panel Web",
    ]
else:
    if es_ventas:
        modulos_disponibles.extend(["📊 Panel Ejecutivo", "💳 Ventas", "✨ Cobranzas Acumulativas", "👥 Clientes"])
    if es_logistica:
        modulos_disponibles.append("🚚 Logística")
    if es_inventario:
        modulos_disponibles.append("📦 Inventario")

    if not modulos_disponibles:
        modulos_disponibles = ["📊 Panel Ejecutivo", "📦 Inventario"]

modulos_disponibles = list(dict.fromkeys(modulos_disponibles))

if "menu_modulo_activo" not in st.session_state:
    st.session_state["menu_modulo_activo"] = modulos_disponibles[0]

if st.session_state["menu_modulo_activo"] not in modulos_disponibles:
    st.session_state["menu_modulo_activo"] = modulos_disponibles[0]

seccion = st.sidebar.radio(
    "Seleccione el Módulo de Trabajo:",
    modulos_disponibles,
    key="menu_modulo_activo",
)

# --- ENCABEZADO SUPERIOR EN 2 NIVELES ---
col_head1, col_head2 = st.columns([2.5, 1.5])

with col_head1:
    st.markdown(
        f"""
        <div style="line-height: 1.2;">
            <div style="font-size: 1.8rem; font-weight: 800; color: #0f172a;">🛍️ {NOMBRE_EMPRESA}</div>
            <div style="font-size: 1.1rem; font-weight: 700; color: #334155; margin-top: 4px;">Panel de Gestión Administrativa</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col_head2:
    st.markdown(
        f"""
        <div style="text-align: right; line-height: 1.3; padding-top: 4px;">
            <span style="font-size: 0.85rem; color: #64748b; font-weight: 600;">Módulo Activo:</span><br>
            <span style="font-size: 0.95rem; color: #f97316; font-weight: 700;">{seccion}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown("<div style='margin-bottom: 20px; border-bottom: 2px solid #f97316;'></div>", unsafe_allow_html=True)

# --- RENDERIZADO DE MÓDULOS ---
if seccion == "📊 Panel Ejecutivo":
    render_dashboard_admin(st.session_state["API_URL"])
elif seccion == "📦 Inventario":
    render_inventario()
elif seccion == "💳 Ventas":
    render_ventas()
elif seccion == "✨ Cobranzas Acumulativas":
    render_gestion_cobranzas(st.session_state["API_URL"])
elif seccion == "🚚 Logística":
    render_logistica()
elif seccion == "📥 Compras":
    render_compras()
elif seccion == "🏭 Proveedores":
    render_proveedores()
elif seccion == "👥 Clientes":
    render_clientes()
elif seccion == "📊 Reportes":
    render_reportes()
elif seccion == "🌐 Panel Web":
    render_home_admin()