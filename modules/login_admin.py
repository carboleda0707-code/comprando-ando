import os
import hmac
import hashlib
from datetime import datetime
import streamlit as st
from config import NOMBRE_EMPRESA, CORREO_EMPRESA
from database import SessionLocal, Usuario

PBKDF2_ITERATIONS = 200_000


def _decodificar_error_bd(err: Exception) -> str:
    """Extrae un mensaje legible sin fallar por codificación local de Windows en psycopg2."""
    if isinstance(err, UnicodeDecodeError) and isinstance(err.object, (bytes, bytearray)):
        texto = err.object.decode("latin-1", errors="replace").strip()
        return texto or "Error de codificación al comunicar con la base de datos."
    orig = getattr(err, "orig", None)
    if isinstance(orig, UnicodeDecodeError) and isinstance(orig.object, (bytes, bytearray)):
        texto = orig.object.decode("latin-1", errors="replace").strip()
        return texto or "Error de codificación al comunicar con la base de datos."
    return str(err).strip() or "Error de comunicación con la base de datos."


def cifrar_password(password: str) -> str:
    """Genera un hash PBKDF2-HMAC-SHA256 con salt aleatorio por usuario."""
    if not password:
        return ""
    salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk}"


def verificar_password(password_plano: str, hash_almacenado: str) -> tuple[bool, bool]:
    """
    Verifica una contraseña contra un hash PBKDF2 o SHA-256 heredado.
    Retorna (es_valida, necesita_actualizar_hash).
    """
    if not password_plano or not hash_almacenado:
        return False, False

    if hash_almacenado.startswith("pbkdf2_sha256$"):
        partes = hash_almacenado.split("$")
        if len(partes) != 4:
            return False, False
        _, iter_str, salt, esperado_hex = partes
        try:
            iteraciones = int(iter_str)
        except ValueError:
            return False, False
        calculado_hex = hashlib.pbkdf2_hmac(
            "sha256",
            password_plano.encode("utf-8"),
            salt.encode("utf-8"),
            iteraciones,
        ).hex()
        return hmac.compare_digest(calculado_hex, esperado_hex), False

    sha256_hex = hashlib.sha256(password_plano.encode("utf-8")).hexdigest()
    if hmac.compare_digest(sha256_hex, hash_almacenado):
        return True, True
    return False, False


def _crear_admin_en_bd(db, username: str, email: str, password_plano: str) -> tuple[bool, str]:
    """Crea el usuario administrador inicial en PostgreSQL."""
    try:
        admin_nuevo = Usuario(
            username=username.strip(),
            email=email.strip(),
            password=cifrar_password(password_plano),
            rol="Administrador",
            activo=True,
            fecha_creacion=datetime.now(),
            fecha_actualizacion=datetime.now(),
        )
        db.add(admin_nuevo)
        db.commit()
        return True, ""
    except Exception as e:
        db.rollback()
        return False, _decodificar_error_bd(e)


def _render_asistente_primera_instalacion(db, usuario_defecto: str) -> bool:
    """
    Muestra el formulario de primera instalación para establecer la clave de `admin`
    cuando la tabla de usuarios está vacía y no hay clave definida por entorno.
    Retorna True si se debe detener el login normal hasta completar la instalación.
    """
    st.warning(
        f"⚙️ **Primera instalación detectada:** Configure la contraseña inicial para el usuario **`{usuario_defecto}`**."
    )

    col_i1, col_i2, col_i3 = st.columns([1, 2.4, 1])
    with col_i2:
        with st.form("form_setup_inicial_admin"):
            st.markdown("#### 🔐 Configuración Inicial del Administrador")
            st.caption(
                "🔒 *Protección de datos:* El correo se utiliza únicamente para identificación administrativa "
                "y notificación del sistema; la contraseña se almacena cifrada con salt."
            )
            st.text_input("Usuario Administrador", value=usuario_defecto, disabled=True)
            correo_init = st.text_input(
                "Correo Administrativo (opcional)",
                value=(os.getenv("ADMIN_INIT_EMAIL") or CORREO_EMPRESA or "").strip(),
                placeholder="admin@empresa.com",
            ).strip()
            pass_init_1 = st.text_input("Definir Contraseña (mín. 8 caracteres)", type="password").strip()
            pass_init_2 = st.text_input("Confirmar Contraseña", type="password").strip()
            btn_crear_init = st.form_submit_button("✅ Crear Usuario Administrador", type="primary", use_container_width=True)

            if btn_crear_init:
                if not pass_init_1 or not pass_init_2:
                    st.error("⚠️ Debe ingresar y confirmar la contraseña.")
                elif len(pass_init_1) < 8:
                    st.error("⚠️ La contraseña debe tener al menos 8 caracteres.")
                elif pass_init_1 != pass_init_2:
                    st.error("⚠️ Las contraseñas no coinciden.")
                else:
                    correo_final = correo_init or f"{usuario_defecto}@sistema.local"
                    ok, err_msg = _crear_admin_en_bd(db, usuario_defecto, correo_final, pass_init_1)
                    if ok:
                        st.success(f"✅ Usuario **`{usuario_defecto}`** configurado. Ya puede iniciar sesión.")
                        st.rerun()
                    else:
                        st.error(f"❌ No se pudo completar la instalación inicial: {err_msg}")

    return True


def inicializar_o_verificar_primera_instalacion(db) -> bool:
    """
    Verifica si la tabla de usuarios está vacía:
    - Si hay `ADMIN_INIT_PASSWORD` en entorno, crea `admin` automáticamente.
    - Si no hay clave en entorno, muestra el formulario para que el usuario la defina.
    Retorna True si se debe pausar el renderizado del login normal.
    """
    usuario_defecto = (os.getenv("ADMIN_INIT_USER") or "admin").strip() or "admin"
    try:
        total_usuarios = db.query(Usuario).count()
        if total_usuarios > 0:
            return False

        env_pass = (os.getenv("ADMIN_INIT_PASSWORD") or "").strip()
        if env_pass:
            correo_env = (os.getenv("ADMIN_INIT_EMAIL") or CORREO_EMPRESA or f"{usuario_defecto}@sistema.local").strip()
            ok, err_msg = _crear_admin_en_bd(db, usuario_defecto, correo_env, env_pass)
            if ok:
                st.toast(f"⚙️ Usuario `{usuario_defecto}` inicializado desde entorno.", icon="🔐")
                return False
            st.error(f"Error al inicializar usuario administrador: {err_msg}")
            return False

        return _render_asistente_primera_instalacion(db, usuario_defecto)
    except Exception as e:
        db.rollback()
        st.error(f"Error al inicializar usuario administrador: {_decodificar_error_bd(e)}")
        return False


def render_login_admin():
    st.markdown(f"<h2 style='text-align: center; color: #0f172a;'>🛍️ {NOMBRE_EMPRESA}</h2>", unsafe_allow_html=True)
    st.markdown("<h4 style='text-align: center; color: #f97316;'>Acceso al Panel Administrativo</h4>", unsafe_allow_html=True)

    db = SessionLocal()
    try:
        if inicializar_o_verificar_primera_instalacion(db):
            return

        col1, col2, col3 = st.columns([1, 2.5, 1])
        with col2:
            opcion = st.radio(
                "Seleccione una opción:",
                ["Iniciar Sesión", "Registrar Usuario", "🔑 Cambiar Contraseña", "⚙️ Administrar Roles"],
                horizontal=True,
                label_visibility="collapsed",
            )

            st.markdown("<hr style='border-color: #f97316;'>", unsafe_allow_html=True)

            if opcion == "Iniciar Sesión":
                with st.form("form_login_admin"):
                    usuario_input = st.text_input("Usuario o Correo").strip()
                    password_input = st.text_input("Contraseña", type="password").strip()
                    submit = st.form_submit_button("Ingresar al Panel", type="primary", use_container_width=True)

                    if submit:
                        if not usuario_input or not password_input:
                            st.warning("Ingrese su usuario/correo y contraseña.")
                        else:
                            try:
                                user = db.query(Usuario).filter(
                                    ((Usuario.username == usuario_input) | (Usuario.email == usuario_input)),
                                    Usuario.activo == True,
                                ).first()

                                valida, actualizar_hash = verificar_password(
                                    password_input,
                                    user.password if user else "",
                                )

                                if user and valida:
                                    if actualizar_hash:
                                        user.password = cifrar_password(password_input)
                                        user.fecha_actualizacion = datetime.now()
                                        db.commit()

                                    roles_str = str(user.rol or "").strip().upper()
                                    if roles_str == "PENDIENTE":
                                        st.warning("⏳ Tu cuenta se encuentra **PENDIENTE** de aprobación por un Administrador.")
                                    else:
                                        st.session_state["autenticado"] = True
                                        st.session_state["usuario_actual"] = user.username
                                        st.session_state["rol_actual"] = user.rol
                                        st.success(f"¡Bienvenido {user.username} ({user.rol})!")
                                        st.rerun()
                                else:
                                    st.error("Credenciales inválidas, usuario desactivado o no registrado.")
                            except Exception as e:
                                db.rollback()
                                st.error(f"Error de conexión o consulta: {_decodificar_error_bd(e)}")

            elif opcion == "Registrar Usuario":
                with st.form("form_registro_admin"):
                    nuevo_user = st.text_input("Nombre de Usuario").strip()
                    nuevo_email = st.text_input("Correo Electrónico Corporativo").strip()
                    nuevo_pass = st.text_input("Contraseña (mín. 8 caracteres)", type="password").strip()
                    st.caption(
                        "🔒 *Protección de datos:* Su correo y usuario se emplean exclusivamente para control de acceso interno. "
                        "La cuenta inicia en estado **PENDIENTE** hasta que un Administrador asigne sus roles."
                    )
                    submit_reg = st.form_submit_button("Registrar Usuario Panel", type="primary", use_container_width=True)

                    if submit_reg:
                        if not nuevo_user or not nuevo_email or not nuevo_pass:
                            st.warning("Por favor completa todos los campos.")
                        elif len(nuevo_pass) < 8:
                            st.warning("La contraseña debe tener al menos 8 caracteres.")
                        else:
                            try:
                                user_existente = db.query(Usuario).filter(
                                    (Usuario.username == nuevo_user) | (Usuario.email == nuevo_email)
                                ).first()

                                if user_existente:
                                    st.warning("El nombre de usuario o correo ya se encuentra registrado.")
                                else:
                                    nuevo_usuario = Usuario(
                                        username=nuevo_user,
                                        email=nuevo_email,
                                        password=cifrar_password(nuevo_pass),
                                        rol="PENDIENTE",
                                        activo=True,
                                        fecha_creacion=datetime.now(),
                                        fecha_actualizacion=datetime.now(),
                                    )
                                    db.add(nuevo_usuario)
                                    db.commit()
                                    st.success(
                                        f"¡Usuario `{nuevo_user}` registrado con éxito! Su cuenta quedó en estado **PENDIENTE** "
                                        "hasta que un Administrador asigne sus roles."
                                    )
                            except Exception as e:
                                db.rollback()
                                st.error(f"Error al registrar usuario: {_decodificar_error_bd(e)}")

            elif opcion == "🔑 Cambiar Contraseña":
                st.subheader("🔑 Renovación de Credenciales")
                st.caption("Actualiza tu contraseña ingresando tus datos actuales y la nueva clave.")

                with st.form("form_renovar_pass"):
                    user_renova = st.text_input("Usuario o Correo").strip()
                    pass_actual = st.text_input("Contraseña Actual", type="password").strip()
                    pass_nueva1 = st.text_input("Nueva Contraseña (mín. 8 caracteres)", type="password").strip()
                    pass_nueva2 = st.text_input("Confirmar Nueva Contraseña", type="password").strip()
                    submit_renova = st.form_submit_button("Actualizar Contraseña", type="primary", use_container_width=True)

                    if submit_renova:
                        if not user_renova or not pass_actual or not pass_nueva1 or not pass_nueva2:
                            st.warning("⚠️ Por favor completa todos los campos.")
                        elif len(pass_nueva1) < 8:
                            st.warning("⚠️ La nueva contraseña debe tener al menos 8 caracteres.")
                        elif pass_nueva1 != pass_nueva2:
                            st.error("❌ Las nuevas contraseñas no coinciden.")
                        else:
                            try:
                                usuario_db = db.query(Usuario).filter(
                                    ((Usuario.username == user_renova) | (Usuario.email == user_renova)),
                                    Usuario.activo == True,
                                ).first()

                                valida_actual, _ = verificar_password(
                                    pass_actual,
                                    usuario_db.password if usuario_db else "",
                                )

                                if usuario_db and valida_actual:
                                    usuario_db.password = cifrar_password(pass_nueva1)
                                    usuario_db.fecha_actualizacion = datetime.now()
                                    db.commit()
                                    st.success("🎉 ¡Contraseña actualizada exitosamente! Ya puedes iniciar sesión con tu nueva clave.")
                                else:
                                    st.error("⛔ Usuario, correo o contraseña actual incorrectos.")
                            except Exception as e:
                                db.rollback()
                                st.error(f"Error al actualizar contraseña: {_decodificar_error_bd(e)}")

            elif opcion == "⚙️ Administrar Roles":
                st.subheader("👥 Gestión de Usuarios y Permisos")
                st.caption("Aprueba usuarios nuevos, asigna roles operativos y renueva credenciales bajo principio de mínimo privilegio.")

                es_admin = False
                usuario_admin_logueado = None

                if st.session_state.get("autenticado") and str(st.session_state.get("rol_actual")).upper() == "ADMINISTRADOR":
                    es_admin = True
                    usuario_admin_logueado = st.session_state.get("usuario_actual")
                else:
                    st.info("🔐 Ingrese credenciales de **Administrador** para gestionar los usuarios:")
                    admin_user_input = st.text_input("Usuario / Correo Administrador", key="auth_admin_user").strip()
                    admin_pass_input = st.text_input("Contraseña Administrador", type="password", key="auth_admin_pass").strip()

                    if admin_user_input and admin_pass_input:
                        try:
                            admin_check = db.query(Usuario).filter(
                                ((Usuario.username == admin_user_input) | (Usuario.email == admin_user_input)),
                                Usuario.activo == True,
                            ).first()
                            valida_admin, _ = verificar_password(
                                admin_pass_input,
                                admin_check.password if admin_check else "",
                            )

                            if admin_check and valida_admin and str(admin_check.rol).upper() == "ADMINISTRADOR":
                                es_admin = True
                                usuario_admin_logueado = admin_check.username
                            else:
                                st.error("⛔ Credenciales incorrectas o el usuario no posee rol de Administrador.")
                        except Exception as e:
                            st.error(f"Error de validación: {_decodificar_error_bd(e)}")

                if es_admin:
                    st.success("🔓 Sesión de Administrador verificada con éxito.")
                    st.markdown("---")

                    try:
                        usuarios_lista = db.query(Usuario).filter(Usuario.username != usuario_admin_logueado).order_by(Usuario.id.asc()).all()
                    except Exception as e:
                        st.error(f"Error al listar usuarios: {_decodificar_error_bd(e)}")
                        usuarios_lista = []

                    if not usuarios_lista:
                        st.info("No hay otros usuarios registrados en el sistema para administrar.")
                    else:
                        roles_disponibles = ["Administrador", "Inventario", "Ventas", "Logística", "Compras"]

                        st.markdown("##### 📋 Listado de Colaboradores y Permisos")
                        for u in usuarios_lista:
                            with st.container():
                                c_u1, c_u2, c_u3, c_u4 = st.columns([2, 2.2, 1, 1.2])

                                with c_u1:
                                    st.markdown(f"👤 **{u.username}**")
                                    st.caption(f"Correo: {u.email}")
                                    if hasattr(u, "fecha_creacion") and u.fecha_creacion:
                                        st.caption(f"Creado: {u.fecha_creacion.strftime('%Y-%m-%d %H:%M')}")

                                with c_u2:
                                    roles_actuales = [r.strip() for r in str(u.rol).split(",")] if u.rol and u.rol != "PENDIENTE" else []
                                    roles_actuales = [r for r in roles_actuales if r in roles_disponibles]

                                    nuevos_roles = st.multiselect(
                                        "Módulos Asignados",
                                        options=roles_disponibles,
                                        default=roles_actuales,
                                        key=f"multi_rol_{u.id}",
                                    )

                                with c_u3:
                                    st.markdown("<br>", unsafe_allow_html=True)
                                    esta_activo = st.checkbox("Activo", value=bool(u.activo), key=f"chk_act_{u.id}")

                                with c_u4:
                                    st.markdown("<br>", unsafe_allow_html=True)
                                    if st.button("💾 Guardar", key=f"btn_save_u_{u.id}", type="primary"):
                                        try:
                                            rol_final = ",".join(nuevos_roles) if nuevos_roles else "PENDIENTE"
                                            u.rol = rol_final
                                            u.activo = esta_activo
                                            u.fecha_actualizacion = datetime.now()
                                            db.commit()
                                            st.success(f"¡Permisos de {u.username} actualizados!")

                                            st.session_state.pop("autenticado", None)
                                            st.session_state.pop("rol_actual", None)
                                            st.session_state.pop("usuario_actual", None)
                                            st.rerun()
                                        except Exception as e:
                                            db.rollback()
                                            st.error(f"Error al guardar permisos: {_decodificar_error_bd(e)}")

                                with st.expander(f"🔑 Renovar Clave para {u.username}"):
                                    nueva_clave_admin = st.text_input(
                                        f"Nueva Clave para {u.username} (mín. 8 caracteres)",
                                        type="password",
                                        key=f"new_p_{u.id}",
                                    )
                                    if st.button("🔄 Forzar Cambio de Clave", key=f"btn_pass_{u.id}"):
                                        clave_limpia = nueva_clave_admin.strip()
                                        if len(clave_limpia) >= 8:
                                            try:
                                                u.password = cifrar_password(clave_limpia)
                                                u.fecha_actualizacion = datetime.now()
                                                db.commit()
                                                st.success(f"✅ ¡Contraseña de {u.username} renovada de forma segura!")

                                                st.session_state.pop("autenticado", None)
                                                st.session_state.pop("rol_actual", None)
                                                st.session_state.pop("usuario_actual", None)
                                                st.rerun()
                                            except Exception as e:
                                                db.rollback()
                                                st.error(f"Error al renovar clave: {_decodificar_error_bd(e)}")
                                        else:
                                            st.warning("⚠️ Ingresa una contraseña válida de al menos 8 caracteres.")

                                st.divider()
    finally:
        db.close()
