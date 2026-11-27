import os
import socket
import pandas as pd
import requests
import streamlit as st
from dotenv import load_dotenv
from config import API_BASE_URL

load_dotenv()

ESTATUS_MAYORISTA_OPCIONES = ["PENDIENTE", "ACTIVO", "SUSPENDIDO", "RECHAZADO"]


def _resolver_api_base() -> str:
    if API_BASE_URL:
        return API_BASE_URL.strip()
    if os.getenv("API_BASE_URL"):
        return os.getenv("API_BASE_URL").strip()

    railway_domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip()
    if railway_domain:
        return railway_domain if railway_domain.startswith("http") else f"https://{railway_domain}"

    if os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("PORT"):
        return ""

    try:
        hostname = socket.gethostname().lower()
        if "localhost" in hostname or "desktop" in hostname or os.getenv("USERNAME") or os.getenv("USER"):
            return "http://localhost:8000"
    except Exception:
        pass

    return "http://localhost:8000"


API_BASE = _resolver_api_base().rstrip("/")
API_URL = f"{API_BASE}/api" if (API_BASE and not API_BASE.endswith("/api")) else (f"{API_BASE}/api" if API_BASE else "/api")


def render_clientes():
    st.markdown(
        "<p style='color: #f97316; font-weight: 800; font-size: 1.05rem;'>👥 Gestión de Datos de Clientes y Mayoristas</p>",
        unsafe_allow_html=True,
    )

    accion = st.radio(
        "Acción:",
        ("Registrar Nuevo Cliente", "Consultar y Modificar Clientes"),
        horizontal=True,
    )

    st.markdown("")

    if accion == "Registrar Nuevo Cliente":
        st.markdown("<p style='color: #f97316; font-weight: 700;'>➕ Registro de Nuevo Cliente / Mayorista</p>", unsafe_allow_html=True)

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
                m_descuento = st.number_input("Descuento Mayorista (%)", min_value=0.0, max_value=90.0, value=0.0, step=0.5)
            with col_c4:
                m_password = st.text_input("Clave Acceso Web", type="password", placeholder="Opcional / autogenera").strip()

            btn_guardar = st.form_submit_button("💾 Guardar Cliente", type="primary", use_container_width=True)

            if btn_guardar:
                if m_ruc and m_nom and m_ciudad:
                    payload = {
                        "ruc_cedula": m_ruc,
                        "nombre": m_nom,
                        "ciudad": m_ciudad,
                        "telefono": m_telf,
                        "correo": m_correo,
                        "direccion": m_dir,
                        "estatus_mayorista": m_estatus,
                        "codigo_mayorista": m_codigo if m_codigo else None,
                        "descuento_porcentaje": float(m_descuento),
                        "password": m_password if m_password else None,
                    }
                    res_post = requests.post(f"{API_URL}/clientes", json=payload)
                    if res_post.status_code in (200, 201):
                        data_res = res_post.json()
                        st.success("✅ Cliente registrado correctamente.")
                        if data_res.get("codigo_mayorista"):
                            st.info(f"Código asignado: **{data_res['codigo_mayorista']}** | Estatus: **{data_res.get('estatus_mayorista')}**")
                        if data_res.get("clave_temporal"):
                            st.warning(f"Clave temporal generada: `{data_res['clave_temporal']}` (cópiala y entrégala al cliente)")
                    else:
                        st.error(f"Error al registrar: {res_post.text}")
                else:
                    st.warning("Debe completar al menos el RUC/Cédula, el Nombre y la Ciudad.")

    elif accion == "Consultar y Modificar Clientes":
        st.markdown("<p style='color: #f97316; font-weight: 700;'>📋 Consulta, Estatus y Actualización de Clientes</p>", unsafe_allow_html=True)

        try:
            filtro_estatus = st.selectbox(
                "Filtrar por Estatus Mayorista:",
                ["TODOS"] + ESTATUS_MAYORISTA_OPCIONES,
                index=0,
            )
            params = {"estatus_mayorista": filtro_estatus} if filtro_estatus != "TODOS" else {}
            res = requests.get(f"{API_URL}/clientes", params=params)

            if res.status_code == 200:
                clientes_data = res.json()
                if clientes_data:
                    mapa_clientes = {c["id"]: c for c in clientes_data}

                    data_tabla = []
                    for c in clientes_data:
                        data_tabla.append({
                            "ID": c["id"],
                            "RUC / Cédula": c.get("ruc_cedula", ""),
                            "Nombre": c.get("nombre", ""),
                            "Correo": c.get("correo", "") or "",
                            "Ciudad": c.get("ciudad", "") or "",
                            "Teléfono": c.get("telefono", "") or "",
                            "Estatus": c.get("estatus_mayorista", "PENDIENTE"),
                            "Código": c.get("codigo_mayorista", "") or "",
                            "Tarifa": c.get("tipo_precio", "REGULAR"),
                            "Desc. (%)": f"{c.get('descuento_porcentaje', 0.0)}%",
                            "Dirección": c.get("direccion", "") or "",
                        })

                    df_clientes = pd.DataFrame(data_tabla)

                    filtro_busqueda = st.text_input("🔍 Buscar por RUC, Nombre o Código:", placeholder="Escribe para filtrar...")
                    if filtro_busqueda:
                        mask = (
                            df_clientes["RUC / Cédula"].str.contains(filtro_busqueda, case=False, na=False)
                            | df_clientes["Nombre"].str.contains(filtro_busqueda, case=False, na=False)
                            | df_clientes["Código"].str.contains(filtro_busqueda, case=False, na=False)
                        )
                        df_filtrado = df_clientes[mask]
                    else:
                        df_filtrado = df_clientes

                    st.dataframe(df_filtrado, use_container_width=True)

                    st.markdown("")
                    st.markdown("##### 🛠️ Modificar Estatus, Datos o Eliminar Cliente por ID")

                    c_id_input = st.number_input("ID del Cliente a Editar", min_value=1, step=1, key="select_cliente_id")
                    cli_encontrado = mapa_clientes.get(c_id_input)

                    val_ruc = str(cli_encontrado.get("ruc_cedula", "")) if cli_encontrado and cli_encontrado.get("ruc_cedula") else ""
                    val_nom = str(cli_encontrado.get("nombre", "")) if cli_encontrado and cli_encontrado.get("nombre") else ""
                    val_ciudad = str(cli_encontrado.get("ciudad", "")) if cli_encontrado and cli_encontrado.get("ciudad") else ""
                    val_telf = str(cli_encontrado.get("telefono", "")) if cli_encontrado and cli_encontrado.get("telefono") else ""
                    val_correo = str(cli_encontrado.get("correo", "")) if cli_encontrado and cli_encontrado.get("correo") else ""
                    val_dir = str(cli_encontrado.get("direccion", "")) if cli_encontrado and cli_encontrado.get("direccion") else ""
                    val_estatus = str(cli_encontrado.get("estatus_mayorista", "PENDIENTE")) if cli_encontrado else "PENDIENTE"
                    val_codigo = str(cli_encontrado.get("codigo_mayorista", "")) if cli_encontrado and cli_encontrado.get("codigo_mayorista") else ""
                    val_desc = float(cli_encontrado.get("descuento_porcentaje", 0.0)) if cli_encontrado else 0.0

                    with st.form("form_modificar_cliente"):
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
                                index=ESTATUS_MAYORISTA_OPCIONES.index(val_estatus) if val_estatus in ESTATUS_MAYORISTA_OPCIONES else 0,
                            )
                            mod_desc = st.number_input("Descuento Mayorista (%)", min_value=0.0, max_value=90.0, value=val_desc, step=0.5)
                            mod_password = st.text_input("Nueva Clave Acceso Web (opcional)", type="password").strip()

                        col_b1, col_b2 = st.columns(2)
                        btn_actualizar = col_b1.form_submit_button("🔄 Actualizar Estatus y Datos", type="primary", use_container_width=True)
                        btn_eliminar = col_b2.form_submit_button("🗑️ Eliminar Cliente", type="secondary", use_container_width=True)

                        if btn_actualizar:
                            if cli_encontrado and mod_ruc and mod_nom and mod_ciudad:
                                payload = {
                                    "ruc_cedula": mod_ruc,
                                    "nombre": mod_nom,
                                    "ciudad": mod_ciudad,
                                    "telefono": mod_telf,
                                    "correo": mod_correo,
                                    "direccion": mod_dir,
                                    "estatus_mayorista": mod_estatus,
                                    "codigo_mayorista": mod_codigo if mod_codigo else None,
                                    "descuento_porcentaje": float(mod_desc),
                                    "password": mod_password if mod_password else None,
                                }
                                res_upd = requests.put(f"{API_URL}/clientes/{c_id_input}", json=payload)
                                if res_upd.status_code == 200:
                                    data_upd = res_upd.json()
                                    st.success(f"✅ Cliente ID {c_id_input} actualizado con éxito.")
                                    if data_upd.get("clave_temporal"):
                                        st.warning(f"Clave temporal generada: `{data_upd['clave_temporal']}`")
                                    st.rerun()
                                else:
                                    st.error(f"Error al actualizar: {res_upd.text}")
                            else:
                                st.warning("Selecciona un ID válido y completa los campos obligatorios (*).")

                        if btn_eliminar:
                            if cli_encontrado:
                                res_del = requests.delete(f"{API_URL}/clientes/{c_id_input}")
                                if res_del.status_code == 200:
                                    st.success(f"🗑️ Cliente ID {c_id_input} eliminado correctamente.")
                                    st.rerun()
                                else:
                                    st.error("No se pudo eliminar el cliente.")
                            else:
                                st.warning("El ID ingresado no existe en los registros.")
                else:
                    st.info("No hay clientes registrados en el sistema todavía.")
            else:
                st.error("Error al conectar con el servidor para consultar clientes.")
        except Exception as e:
            st.warning(f"Error de conexión: {e}")