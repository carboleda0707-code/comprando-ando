import os
import socket
import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv

try:
    from config import API_BASE_URL
except Exception:
    API_BASE_URL = ""

load_dotenv()

ESTATUS_MAYORISTA_OPCIONES = ["PENDIENTE", "ACTIVO", "SUSPENDIDO", "RECHAZADO"]


def _resolver_api_url() -> str:
    if "API_URL" in st.session_state and st.session_state["API_URL"]:
        url_sesion = str(st.session_state["API_URL"]).strip().rstrip("/")
        return url_sesion if url_sesion.endswith("/api") else f"{url_sesion}/api"

    base = (API_BASE_URL or os.getenv("API_BASE_URL") or "").strip()
    if not base:
        railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
        if railway_domain:
            base = railway_domain if railway_domain.startswith("http") else f"https://{railway_domain}"

    if not base and not (os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("PORT")):
        try:
            hostname = socket.gethostname().lower()
            if "localhost" in hostname or "desktop" in hostname or os.getenv("USERNAME") or os.getenv("USER"):
                base = "http://localhost:8000"
        except Exception:
            base = "http://localhost:8000"

    if not base:
        base = "http://localhost:8000"

    base_limpia = base.rstrip("/")
    if base_limpia.endswith("/api"):
        return base_limpia
    return f"{base_limpia}/api"


def _obtener_clientes_filtrados(api_url: str, estatus_filtro: str, busqueda: str) -> list:
    params = {}
    if estatus_filtro != "SIN FILTRO":
        params["estatus_mayorista"] = estatus_filtro
    if busqueda.strip():
        params["q"] = busqueda.strip()

    res = requests.get(f"{api_url}/clientes", params=params, timeout=10)
    if res.status_code != 200:
        raise RuntimeError(f"Error {res.status_code}: {res.text}")

    clientes = res.json() or []
    termino = busqueda.strip().lower()
    if termino:
        clientes = [
            c for c in clientes
            if termino in str(c.get("ruc_cedula") or "").lower()
            or termino in str(c.get("nombre") or "").lower()
            or termino in str(c.get("codigo_mayorista") or "").lower()
            or termino in str(c.get("correo") or "").lower()
        ]
    return clientes


def render_clientes():
    api_url = _resolver_api_url()

    st.markdown(
        "<p style='color: #f97316; font-weight: 800; font-size: 1.05rem;'>👥 Gestión de Datos de Clientes y Mayoristas</p>",
        unsafe_allow_html=True,
    )
    st.caption(f"🌐 API conectada: `{api_url}`")

    accion = st.radio(
        "Acción:",
        ("Registrar Nuevo Cliente", "Consultar y Modificar Clientes"),
        horizontal=True,
    )

    st.markdown("")

    if accion == "Registrar Nuevo Cliente":
        st.markdown(
            "<p style='color: #f97316; font-weight: 700;'>➕ Registro de Nuevo Cliente / Mayorista</p>",
            unsafe_allow_html=True,
        )

        with st.form("form_crear_cliente", clear_on_submit=True):
            col1, col2, col3 = st.columns(3)
            with col1:
                m_ruc = st.text_input("RUC / Cédula *", placeholder="Ej: 0999999999001").strip()
                m_nom = st.text_input("Nombre / Razón Social *", placeholder="Ej: Cliente Ejemplo").strip()
            with col2:
                m_ciudad = st.text_input("Ciudad *", placeholder="Ej: Guayaquil").strip()
                m_telf = st.text_input("Teléfono", placeholder="Ej: 0990000000").strip()
            with col3:
                m_correo = st.text_input("Correo Electrónico", placeholder="Ej: cliente@dominio.com").strip()
                m_dir = st.text_input("Dirección Fiscal / Entrega", placeholder="Ej: Av. Principal y Calle 1").strip()

            st.markdown("##### 🏷️ Estatus Mayorista y Acceso Web")
            col_c1, col_c2, col_c3, col_c4 = st.columns(4)
            with col_c1:
                m_estatus = st.selectbox("Estatus Mayorista", ESTATUS_MAYORISTA_OPCIONES, index=0)
            with col_c2:
                m_codigo = st.text_input("Código Mayorista", placeholder="Ej: MAY-001").strip()
            with col_c3:
                m_descuento = st.number_input(
                    "Descuento Mayorista (%)", min_value=0.0, max_value=90.0, value=0.0, step=0.5
                )
            with col_c4:
                m_password = st.text_input(
                    "Clave Acceso Web", type="password", placeholder="Opcional / autogenera"
                ).strip()

            btn_guardar = st.form_submit_button("💾 Guardar Cliente", type="primary", use_container_width=True)

            if btn_guardar:
                if m_ruc and m_nom and m_ciudad:
                    payload = {
                        "ruc_cedula": m_ruc,
                        "nombre": m_nom,
                        "ciudad": m_ciudad,
                        "telefono": m_telf or None,
                        "correo": m_correo or None,
                        "direccion": m_dir or None,
                        "estatus_mayorista": m_estatus,
                        "codigo_mayorista": m_codigo or None,
                        "descuento_porcentaje": float(m_descuento),
                        "password": m_password or None,
                    }
                    try:
                        res_post = requests.post(f"{api_url}/clientes", json=payload, timeout=10)
                        if res_post.status_code in (200, 201):
                            data_res = res_post.json()
                            st.success("✅ Cliente registrado correctamente.")
                            if data_res.get("codigo_mayorista"):
                                st.info(
                                    f"Código asignado: **{data_res['codigo_mayorista']}** | "
                                    f"Estatus: **{data_res.get('estatus_mayorista')}**"
                                )
                            if data_res.get("clave_temporal"):
                                st.warning(
                                    f"Clave temporal generada: `{data_res['clave_temporal']}` "
                                    "(cópiala y entrégala al cliente)"
                                )
                        else:
                            st.error(f"❌ Error al registrar ({res_post.status_code}): {res_post.text}")
                    except Exception as e:
                        st.error(f"❌ Error de conexión al registrar: {e}")
                else:
                    st.warning("Debe completar al menos el RUC/Cédula, el Nombre y la Ciudad.")

    elif accion == "Consultar y Modificar Clientes":
        st.markdown(
            "<p style='color: #f97316; font-weight: 700;'>📋 Consulta, Estatus y Actualización de Clientes</p>",
            unsafe_allow_html=True,
        )

        col_f1, col_f2 = st.columns([1, 2])
        with col_f1:
            filtro_estatus = st.selectbox(
                "Filtrar por Estatus Mayorista:",
                ["SIN FILTRO"] + ESTATUS_MAYORISTA_OPCIONES,
                index=0,
            )
        with col_f2:
            filtro_busqueda = st.text_input(
                "🔍 Buscar por RUC, Nombre o Código:",
                placeholder="Escribe cédula/RUC, nombre o código mayorista...",
            )

        hay_criterio = bool(filtro_busqueda.strip()) or (filtro_estatus != "SIN FILTRO")

        if not hay_criterio:
            st.info(
                "Escribe un **RUC/Cédula, Nombre o Código** en el buscador o selecciona un **Estatus Mayorista** "
                "para consultar registros."
            )
            return

        try:
            clientes_data = _obtener_clientes_filtrados(api_url, filtro_estatus, filtro_busqueda)
        except Exception as e:
            st.error(f"❌ Error al consultar clientes: {e}")
            return

        if not clientes_data:
            st.warning("No se encontraron clientes con ese criterio de búsqueda o filtro.")
            return

        data_tabla = [
            {
                "ID": c["id"],
                "RUC / Cédula": c.get("ruc_cedula", ""),
                "Nombre": c.get("nombre", ""),
                "Correo": c.get("correo", "") or "",
                "Ciudad": c.get("ciudad", "") or "",
                "Teléfono": c.get("telefono", "") or "",
                "Estatus": c.get("estatus_mayorista", "PENDIENTE"),
                "Código": c.get("codigo_mayorista", "") or "",
                "Tarifa": c.get("tipo_precio", "REGULAR"),
                "Desc. (%)": f"{float(c.get('descuento_porcentaje') or 0.0):g}%",
                "Dirección": c.get("direccion", "") or "",
            }
            for c in clientes_data
        ]
        st.dataframe(pd.DataFrame(data_tabla), use_container_width=True, hide_index=True)

        if len(clientes_data) == 1:
            cli_sel = clientes_data[0]
        else:
            opciones_match = {
                f"{c.get('ruc_cedula', '')} - {c.get('nombre', '')} (ID {c['id']})": c
                for c in clientes_data
            }
            seleccion_label = st.selectbox(
                "Coincidencias encontradas — selecciona cuál editar:",
                options=list(opciones_match.keys()),
            )
            cli_sel = opciones_match[seleccion_label]

        cliente_id = int(cli_sel["id"])
        val_ruc = str(cli_sel.get("ruc_cedula") or "")
        val_nom = str(cli_sel.get("nombre") or "")
        val_ciudad = str(cli_sel.get("ciudad") or "")
        val_telf = str(cli_sel.get("telefono") or "")
        val_correo = str(cli_sel.get("correo") or "")
        val_dir = str(cli_sel.get("direccion") or "")
        val_estatus = str(cli_sel.get("estatus_mayorista") or "PENDIENTE").strip().upper()
        val_codigo = str(cli_sel.get("codigo_mayorista") or "")
        val_desc = float(cli_sel.get("descuento_porcentaje") or 0.0)

        st.markdown("")
        st.markdown(
            f"##### 🛠️ Editar Cliente: **{val_nom}** (`{val_ruc}` | ID `{cliente_id}`)"
        )

        with st.form(key=f"form_modificar_cliente_{cliente_id}"):
            col_m_1, col_m_2 = st.columns(2)
            with col_m_1:
                mod_ruc = st.text_input("RUC / Cédula *", value=val_ruc).strip()
                mod_nom = st.text_input("Nombre / Razón Social *", value=val_nom).strip()
                mod_ciudad = st.text_input("Ciudad *", value=val_ciudad).strip()
                mod_telf = st.text_input("Teléfono", value=val_telf).strip()
                mod_codigo = st.text_input("Código Mayorista", value=val_codigo).strip()
            with col_m_2:
                mod_correo = st.text_input("Correo Electrónico", value=val_correo).strip()
                mod_dir = st.text_input("Dirección Fiscal", value=val_dir).strip()
                mod_estatus = st.selectbox(
                    "Estatus Mayorista",
                    ESTATUS_MAYORISTA_OPCIONES,
                    index=(
                        ESTATUS_MAYORISTA_OPCIONES.index(val_estatus)
                        if val_estatus in ESTATUS_MAYORISTA_OPCIONES
                        else 0
                    ),
                )
                mod_desc = st.number_input(
                    "Descuento Mayorista (%)", min_value=0.0, max_value=90.0, value=val_desc, step=0.5
                )
                mod_password = st.text_input("Nueva Clave Acceso Web (opcional)", type="password").strip()

            col_b1, col_b2 = st.columns(2)
            btn_actualizar = col_b1.form_submit_button(
                "🔄 Actualizar Estatus y Datos", type="primary", use_container_width=True
            )
            btn_eliminar = col_b2.form_submit_button(
                "🗑️ Eliminar Cliente", type="secondary", use_container_width=True
            )

            if btn_actualizar:
                if mod_ruc and mod_nom and mod_ciudad:
                    payload = {
                        "ruc_cedula": mod_ruc,
                        "nombre": mod_nom,
                        "ciudad": mod_ciudad,
                        "telefono": mod_telf or None,
                        "correo": mod_correo or None,
                        "direccion": mod_dir or None,
                        "estatus_mayorista": mod_estatus,
                        "codigo_mayorista": mod_codigo or None,
                        "descuento_porcentaje": float(mod_desc),
                        "password": mod_password or None,
                    }
                    try:
                        res_upd = requests.put(f"{api_url}/clientes/{cliente_id}", json=payload, timeout=10)
                        if res_upd.status_code == 200:
                            data_upd = res_upd.json()
                            st.success(f"✅ Cliente `{mod_nom}` (ID {cliente_id}) actualizado en `{api_url}`.")
                            if data_upd.get("clave_temporal"):
                                st.warning(f"Clave temporal generada: `{data_upd['clave_temporal']}`")
                            st.rerun()
                        else:
                            st.error(f"❌ Error {res_upd.status_code} al actualizar: {res_upd.text}")
                    except Exception as e:
                        st.error(f"❌ Error de conexión al actualizar: {e}")
                else:
                    st.warning("Completa los campos obligatorios (*): RUC/Cédula, Nombre y Ciudad.")

            if btn_eliminar:
                try:
                    res_del = requests.delete(f"{api_url}/clientes/{cliente_id}", timeout=10)
                    if res_del.status_code == 200:
                        st.success(f"🗑️ Cliente `{val_nom}` (ID {cliente_id}) eliminado correctamente.")
                        st.rerun()
                    else:
                        st.error(f"❌ Error {res_del.status_code} al eliminar: {res_del.text}")
                except Exception as e:
                    st.error(f"❌ Error de conexión al eliminar: {e}")
