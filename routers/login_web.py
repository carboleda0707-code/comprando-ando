import hashlib
import hmac
import re
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Deque, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from database import Cliente, Factura, VarianteProducto, get_db

router = APIRouter(prefix="/api/web", tags=["Login y Cuenta Web"])

# --- CONSTANTES DE SEGURIDAD ---

PBKDF2_ITERATIONS = 310_000
MAX_LOGIN_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 300       # Ventana de 5 minutos
LOCKOUT_BASE_SECONDS = 300       # Bloqueo inicial de 5 minutos

PASSWORDS_PROHIBIDAS = {
    "123456",
    "1234567",
    "12345678",
    "123456789",
    "1234567890",
    "password",
    "password123",
    "qwerty",
    "qwerty123",
    "abc12345",
    "admin123",
    "admin1234",
    "11111111",
    "00000000",
    "letmein",
    "iloveyou",
}

_intentos_fallidos: Dict[str, Deque[float]] = defaultdict(deque)
_bloqueos_activos: Dict[str, tuple[float, int]] = {}


# --- UTILIDADES DE CONTRASEÑA SEGURA Y DEFENSA ---


def validar_fortaleza_password(password: str) -> None:
    """Exige contraseña robusta: >= 8 chars, mayúscula, minúscula, número, símbolo y no común."""
    pwd = password or ""
    if len(pwd) < 8 or len(pwd) > 128:
        raise HTTPException(
            status_code=400,
            detail="La contraseña debe tener entre 8 y 128 caracteres.",
        )
    if pwd.lower() in PASSWORDS_PROHIBIDAS or len(set(pwd)) < 4:
        raise HTTPException(
            status_code=400,
            detail="La contraseña es muy débil o común. Elige una combinación más segura.",
        )
    if not re.search(r"[A-Z]", pwd):
        raise HTTPException(
            status_code=400,
            detail="La contraseña debe incluir al menos una letra mayúscula.",
        )
    if not re.search(r"[a-z]", pwd):
        raise HTTPException(
            status_code=400,
            detail="La contraseña debe incluir al menos una letra minúscula.",
        )
    if not re.search(r"\d", pwd):
        raise HTTPException(
            status_code=400,
            detail="La contraseña debe incluir al menos un número.",
        )
    if not re.search(r"[^A-Za-z0-9]", pwd):
        raise HTTPException(
            status_code=400,
            detail="La contraseña debe incluir al menos un carácter especial (ej: !@#$%*).",
        )


def hashear_password(password_plano: str) -> str:
    """Genera hash PBKDF2-HMAC-SHA256 con salt criptográfico aleatorio."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password_plano.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verificar_password(password_plano: str, password_guardada: Optional[str]) -> bool:
    """Verifica contraseña en tiempo constante (soporta formatos nuevos y heredados)."""
    if not password_plano or not password_guardada:
        return False

    if password_guardada.startswith("pbkdf2_sha256$"):
        partes = password_guardada.split("$")
        if len(partes) == 4:
            try:
                iters = int(partes[1])
                salt = partes[2]
                hash_hex = partes[3]
                dk = hashlib.pbkdf2_hmac(
                    "sha256",
                    password_plano.encode("utf-8"),
                    salt.encode("utf-8"),
                    iters,
                )
                return hmac.compare_digest(dk.hex(), hash_hex)
            except (ValueError, TypeError):
                return False
        if len(partes) == 3:
            try:
                salt = partes[1]
                hash_hex = partes[2]
                dk = hashlib.pbkdf2_hmac(
                    "sha256",
                    password_plano.encode("utf-8"),
                    salt.encode("utf-8"),
                    120_000,
                )
                return hmac.compare_digest(dk.hex(), hash_hex)
            except ValueError:
                return False
        return False

    return hmac.compare_digest(password_plano, password_guardada)


def _necesita_rehash(password_guardada: Optional[str]) -> bool:
    if not password_guardada:
        return True
    if not password_guardada.startswith("pbkdf2_sha256$"):
        return True
    partes = password_guardada.split("$")
    if len(partes) != 4:
        return True
    try:
        return int(partes[1]) < PBKDF2_ITERATIONS
    except ValueError:
        return True


def _obtener_ip_cliente(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "unknown")[:64]


def _clave_rate_limit(ip: str, identificador: str) -> str:
    return f"{ip}|{identificador.lower().strip()}"


def _verificar_bloqueo_login(clave: str) -> None:
    ahora = time.monotonic()
    bloqueo = _bloqueos_activos.get(clave)
    if bloqueo:
        expira_en, _ = bloqueo
        if ahora < expira_en:
            restante = int(expira_en - ahora) + 1
            raise HTTPException(
                status_code=429,
                detail=f"Demasiados intentos fallidos. Intenta de nuevo en {restante} segundos.",
            )
        _bloqueos_activos.pop(clave, None)


def _registrar_fallo_login(clave: str) -> None:
    ahora = time.monotonic()
    ventana = _intentos_fallidos[clave]
    while ventana and (ahora - ventana[0]) > LOGIN_WINDOW_SECONDS:
        ventana.popleft()
    ventana.append(ahora)

    if len(ventana) >= MAX_LOGIN_ATTEMPTS:
        ventana.clear()
        _, nivel_previo = _bloqueos_activos.get(clave, (0.0, 0))
        nuevo_nivel = min(nivel_previo + 1, 5)
        duracion = LOCKOUT_BASE_SECONDS * (2 ** (nuevo_nivel - 1))
        _bloqueos_activos[clave] = (ahora + duracion, nuevo_nivel)


def _limpiar_fallos_login(clave: str) -> None:
    _intentos_fallidos.pop(clave, None)
    _bloqueos_activos.pop(clave, None)


def _limpiar_texto(valor: Optional[str], max_len: int = 200) -> str:
    if not valor:
        return ""
    limpio = re.sub(r"[\x00-\x1f\x7f]", "", str(valor)).strip()
    return limpio[:max_len]


def _validar_email_basico(correo: str) -> bool:
    return bool(re.match(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", correo))


def _mayorista_habilitado(cliente: Optional[Cliente]) -> bool:
    if not cliente:
        return False
    estatus = (getattr(cliente, "estatus_mayorista", None) or "PENDIENTE").strip().upper()
    codigo = (getattr(cliente, "codigo_mayorista", None) or "").strip()
    return estatus == "ACTIVO" and bool(codigo)


def _descuento_mayorista_efectivo(cliente: Optional[Cliente]) -> float:
    if not _mayorista_habilitado(cliente):
        return 0.0
    return max(0.0, min(90.0, float(cliente.descuento_porcentaje or 0.0)))


def serializar_cliente_web(cliente: Cliente) -> dict:
    estatus_may = (getattr(cliente, "estatus_mayorista", None) or "PENDIENTE").strip().upper()
    codigo_may = (getattr(cliente, "codigo_mayorista", None) or "").strip()
    habilitado = _mayorista_habilitado(cliente)
    tipo_precio = "MAYORISTA" if habilitado else "REGULAR"
    descuento_pct = _descuento_mayorista_efectivo(cliente)

    return {
        "id": cliente.id,
        "ruc_cedula": cliente.ruc_cedula or "",
        "nombre": cliente.nombre or "",
        "correo": cliente.correo or "",
        "telefono": cliente.telefono or "",
        "ciudad": cliente.ciudad or "",
        "direccion": cliente.direccion or "",
        "cliente_web": bool(cliente.cliente_web),
        "tipo_precio": tipo_precio,
        "estatus_mayorista": estatus_may,
        "codigo_mayorista": codigo_may if habilitado else None,
        "descuento_porcentaje": descuento_pct,
    }


# --- ESQUEMAS PYDANTIC ---


class LoginWebSchema(BaseModel):
    correo: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)


class RegistroWebSchema(BaseModel):
    nombre: str = Field(..., min_length=2, max_length=150)
    correo: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    ruc_cedula: Optional[str] = Field(default=None, max_length=20)
    telefono: Optional[str] = Field(default="", max_length=30)
    ciudad: Optional[str] = Field(default="", max_length=100)
    direccion: Optional[str] = Field(default="", max_length=250)


class SolicitarMayoristaSchema(BaseModel):
    cliente_id: Optional[int] = Field(default=None, ge=1)
    nombre: Optional[str] = Field(default=None, max_length=150)
    correo: Optional[str] = Field(default=None, max_length=120)
    ruc_cedula: Optional[str] = Field(default=None, max_length=20)
    telefono: Optional[str] = Field(default=None, max_length=30)
    ciudad: Optional[str] = Field(default=None, max_length=100)
    direccion: Optional[str] = Field(default=None, max_length=250)


class ActivarCodigoMayoristaSchema(BaseModel):
    cliente_id: Optional[int] = Field(default=None, ge=1)
    correo: Optional[str] = Field(default=None, max_length=120)
    codigo_mayorista: str = Field(..., min_length=2, max_length=50)


class ItemCarritoCotizarSchema(BaseModel):
    sku: str = Field(..., min_length=1, max_length=80)
    cantidad: int = Field(default=1, ge=1, le=9999)


class CotizarCarritoClienteSchema(BaseModel):
    cliente_id: Optional[int] = Field(default=None, ge=1)
    items: List[ItemCarritoCotizarSchema] = Field(..., max_length=200)


# --- ENDPOINTS DE AUTENTICACIÓN Y CUENTA WEB ---


@router.post("/auth/login")
def login_cliente_web(
    data: LoginWebSchema,
    request: Request,
    db: Session = Depends(get_db),
):
    identificador = _limpiar_texto(data.correo, max_len=120)
    password_plano = data.password or ""

    ip = _obtener_ip_cliente(request)
    clave_rl = _clave_rate_limit(ip, identificador)
    _verificar_bloqueo_login(clave_rl)

    if not identificador or not password_plano:
        _registrar_fallo_login(clave_rl)
        raise HTTPException(status_code=401, detail="Credenciales inválidas.")

    try:
        cliente = (
            db.query(Cliente)
            .filter(
                or_(
                    Cliente.correo == identificador.lower(),
                    Cliente.ruc_cedula == identificador,
                )
            )
            .first()
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Error interno al validar credenciales.")

    if not cliente or not verificar_password(password_plano, cliente.password):
        _registrar_fallo_login(clave_rl)
        time.sleep(0.15)
        raise HTTPException(status_code=401, detail="Credenciales inválidas.")

    _limpiar_fallos_login(clave_rl)

    try:
        actualizado = False
        if _necesita_rehash(cliente.password):
            cliente.password = hashear_password(password_plano)
            actualizado = True
        if not cliente.cliente_web:
            cliente.cliente_web = True
            actualizado = True
        if not _mayorista_habilitado(cliente):
            if cliente.tipo_precio != "REGULAR":
                cliente.tipo_precio = "REGULAR"
                actualizado = True
            if float(cliente.descuento_porcentaje or 0.0) != 0.0:
                cliente.descuento_porcentaje = 0.0
                actualizado = True
        if actualizado:
            db.commit()
            db.refresh(cliente)
    except SQLAlchemyError:
        db.rollback()

    return {
        "status": "success",
        "mensaje": f"¡Bienvenido de nuevo, {cliente.nombre}!",
        "cliente": serializar_cliente_web(cliente),
    }


@router.post("/auth/registro")
def registrar_cliente_web(data: RegistroWebSchema, db: Session = Depends(get_db)):
    nombre_limpio = _limpiar_texto(data.nombre, max_len=150)
    correo_limpio = _limpiar_texto(data.correo, max_len=120).lower()
    ruc_limpio = re.sub(r"[^0-9A-Za-z-]", "", _limpiar_texto(data.ruc_cedula, max_len=20))
    telefono_limpio = _limpiar_texto(data.telefono, max_len=30)
    ciudad_limpia = _limpiar_texto(data.ciudad, max_len=100).title()
    direccion_limpia = _limpiar_texto(data.direccion, max_len=250)

    if len(nombre_limpio) < 2:
        raise HTTPException(status_code=400, detail="Ingresa un nombre válido.")

    if not _validar_email_basico(correo_limpio):
        raise HTTPException(status_code=400, detail="Ingresa un correo electrónico válido.")

    validar_fortaleza_password(data.password)

    try:
        cliente_por_correo = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()
        if cliente_por_correo and cliente_por_correo.password:
            raise HTTPException(
                status_code=400,
                detail="No fue posible completar el registro con los datos proporcionados.",
            )

        cliente_por_ruc = (
            db.query(Cliente).filter(Cliente.ruc_cedula == ruc_limpio).first()
            if ruc_limpio
            else None
        )
        if cliente_por_ruc and cliente_por_ruc.password and cliente_por_ruc.correo != correo_limpio:
            raise HTTPException(
                status_code=400,
                detail="No fue posible completar el registro con los datos proporcionados.",
            )

        cliente_existente = cliente_por_correo or cliente_por_ruc
        password_hash = hashear_password(data.password)

        if cliente_existente:
            cliente_existente.nombre = nombre_limpio
            cliente_existente.correo = correo_limpio
            if ruc_limpio:
                cliente_existente.ruc_cedula = ruc_limpio
            if telefono_limpio:
                cliente_existente.telefono = telefono_limpio
            if ciudad_limpia:
                cliente_existente.ciudad = ciudad_limpia
            if direccion_limpia:
                cliente_existente.direccion = direccion_limpia
            cliente_existente.password = password_hash
            cliente_existente.cliente_web = True

            # Si aún no tiene mayorista activo con código válido, queda como REGULAR
            if not _mayorista_habilitado(cliente_existente):
                cliente_existente.tipo_precio = "REGULAR"
                cliente_existente.descuento_porcentaje = 0.0
                if not getattr(cliente_existente, "estatus_mayorista", None):
                    cliente_existente.estatus_mayorista = "PENDIENTE"

            db.commit()
            db.refresh(cliente_existente)
            return {
                "status": "success",
                "mensaje": "¡Cuenta web activada y vinculada a tu historial!",
                "cliente": serializar_cliente_web(cliente_existente),
            }

        ruc_final = ruc_limpio or f"WEB-{int(datetime.now().timestamp())}-{secrets.randbelow(900) + 100}"

        nuevo_cliente = Cliente(
            ruc_cedula=ruc_final,
            nombre=nombre_limpio,
            correo=correo_limpio,
            password=password_hash,
            telefono=telefono_limpio or None,
            ciudad=ciudad_limpia or None,
            direccion=direccion_limpia or None,
            cliente_web=True,
            tipo_precio="REGULAR",
            descuento_porcentaje=0.0,
            estatus_mayorista="PENDIENTE",
            codigo_mayorista=None,
        )
        db.add(nuevo_cliente)
        db.commit()
        db.refresh(nuevo_cliente)

        return {
            "status": "success",
            "mensaje": "¡Cuenta creada exitosamente!",
            "cliente": serializar_cliente_web(nuevo_cliente),
        }
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=400,
            detail="No fue posible completar el registro con los datos proporcionados.",
        )
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Error interno al registrar la cuenta.")


@router.post("/auth/solicitar-mayorista")
def solicitar_cuenta_mayorista(data: SolicitarMayoristaSchema, db: Session = Depends(get_db)):
    correo_limpio = _limpiar_texto(data.correo, max_len=120).lower()
    ruc_limpio = re.sub(r"[^0-9A-Za-z-]", "", _limpiar_texto(data.ruc_cedula, max_len=20))
    nombre_limpio = _limpiar_texto(data.nombre, max_len=150)
    telefono_limpio = _limpiar_texto(data.telefono, max_len=30)
    ciudad_limpia = _limpiar_texto(data.ciudad, max_len=100).title()
    direccion_limpia = _limpiar_texto(data.direccion, max_len=250)

    if not data.cliente_id and not correo_limpio and not ruc_limpio:
        raise HTTPException(status_code=400, detail="Indica tu correo, RUC/cédula o sesión iniciada.")

    cliente = None
    if data.cliente_id:
        cliente = db.query(Cliente).filter(Cliente.id == data.cliente_id).first()
    if not cliente and correo_limpio:
        cliente = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()
    if not cliente and ruc_limpio:
        cliente = db.query(Cliente).filter(Cliente.ruc_cedula == ruc_limpio).first()

    try:
        if cliente:
            if nombre_limpio:
                cliente.nombre = nombre_limpio
            if correo_limpio and not cliente.correo:
                cliente.correo = correo_limpio
            if ruc_limpio and (not cliente.ruc_cedula or cliente.ruc_cedula.startswith("WEB-")):
                cliente.ruc_cedula = ruc_limpio
            if telefono_limpio:
                cliente.telefono = telefono_limpio
            if ciudad_limpia:
                cliente.ciudad = ciudad_limpia
            if direccion_limpia:
                cliente.direccion = direccion_limpia

            if not _mayorista_habilitado(cliente):
                cliente.estatus_mayorista = "PENDIENTE"
                cliente.tipo_precio = "REGULAR"
                cliente.descuento_porcentaje = 0.0

            db.commit()
            db.refresh(cliente)
        else:
            if len(nombre_limpio) < 2:
                raise HTTPException(status_code=400, detail="Ingresa tu nombre o razón social.")
            ruc_final = ruc_limpio or f"SOL-{int(datetime.now().timestamp())}-{secrets.randbelow(900) + 100}"
            cliente = Cliente(
                ruc_cedula=ruc_final,
                nombre=nombre_limpio,
                correo=correo_limpio or None,
                telefono=telefono_limpio or None,
                ciudad=ciudad_limpia or None,
                direccion=direccion_limpia or None,
                cliente_web=True,
                tipo_precio="REGULAR",
                descuento_porcentaje=0.0,
                estatus_mayorista="PENDIENTE",
                codigo_mayorista=None,
            )
            db.add(cliente)
            db.commit()
            db.refresh(cliente)

        return {
            "status": "success",
            "mensaje": "Solicitud de mayorista registrada en estado PENDIENTE de validación.",
            "cliente": serializar_cliente_web(cliente),
        }
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        raise HTTPException(status_code=500, detail="Error interno al registrar la solicitud.")


@router.post("/auth/activar-codigo-mayorista")
def activar_codigo_mayorista(data: ActivarCodigoMayoristaSchema, db: Session = Depends(get_db)):
    codigo_limpio = _limpiar_texto(data.codigo_mayorista, max_len=50).upper()
    if not codigo_limpio:
        raise HTTPException(status_code=400, detail="Ingresa un código de mayorista válido.")

    cliente_por_codigo = db.query(Cliente).filter(Cliente.codigo_mayorista == codigo_limpio).first()
    if not cliente_por_codigo:
        raise HTTPException(status_code=404, detail="El código de mayorista no existe.")

    estatus = (getattr(cliente_por_codigo, "estatus_mayorista", None) or "PENDIENTE").strip().upper()
    if estatus != "ACTIVO":
        raise HTTPException(
            status_code=403,
            detail=f"El código se encuentra en estado {estatus} y no está habilitado.",
        )

    cliente_objetivo = None
    if data.cliente_id:
        cliente_objetivo = db.query(Cliente).filter(Cliente.id == data.cliente_id).first()
    elif data.correo:
        correo_limpio = _limpiar_texto(data.correo, max_len=120).lower()
        cliente_objetivo = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()

    if cliente_objetivo and cliente_objetivo.id != cliente_por_codigo.id:
        raise HTTPException(
            status_code=403,
            detail="Este código de mayorista pertenece a otra cuenta registrada.",
        )

    cliente_por_codigo.tipo_precio = "MAYORISTA"
    cliente_por_codigo.cliente_web = True
    if not cliente_por_codigo.fecha_alta_mayorista:
        cliente_por_codigo.fecha_alta_mayorista = datetime.now()

    db.commit()
    db.refresh(cliente_por_codigo)

    return {
        "status": "success",
        "mensaje": f"Código {codigo_limpio} validado. Tarifa mayorista activa ({cliente_por_codigo.descuento_porcentaje}%).",
        "cliente": serializar_cliente_web(cliente_por_codigo),
    }


@router.get("/auth/perfil/{cliente_id}")
def obtener_perfil_cliente_web(cliente_id: int, db: Session = Depends(get_db)):
    if cliente_id < 1:
        raise HTTPException(status_code=400, detail="ID de cliente no válido.")
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")
    return {"status": "success", "cliente": serializar_cliente_web(cliente)}


@router.get("/auth/pedidos/{cliente_id}")
def listar_pedidos_cliente_web(
    cliente_id: int,
    verificacion: Optional[str] = Query(default=None, max_length=120),
    db: Session = Depends(get_db),
):
    if cliente_id < 1:
        raise HTTPException(status_code=400, detail="ID de cliente no válido.")

    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    if verificacion:
        verif_limpia = _limpiar_texto(verificacion, max_len=120).lower()
        coincide_correo = bool(cliente.correo and cliente.correo.lower() == verif_limpia)
        coincide_ruc = bool(cliente.ruc_cedula and cliente.ruc_cedula.lower() == verif_limpia)
        if not (coincide_correo or coincide_ruc):
            raise HTTPException(status_code=403, detail="Verificación de titularidad no válida.")

    condiciones = [Factura.cliente_id == cliente.id]
    if cliente.ruc_cedula and not cliente.ruc_cedula.startswith(("WEB-", "SOL-")):
        condiciones.append(Factura.entidad_ruc == cliente.ruc_cedula)

    facturas = (
        db.query(Factura)
        .filter(or_(*condiciones))
        .order_by(Factura.id.desc())
        .all()
    )

    return [
        {
            "id": f.id,
            "numero_factura": f.numero_factura,
            "fecha": str(f.fecha_factura),
            "total": float(f.total_factura or 0.0),
            "estado_despacho": f.estado_despacho or "PENDIENTE",
            "courier": f.courier_nombre or "Por asignar",
            "numero_guia": f.numero_guia or "Pendiente",
            "es_plan_acumulativo": bool(f.es_plan_acumulativo),
            "saldo_pendiente": float(f.saldo_pendiente or 0.0),
            "estado_acumulativo": f.estado_acumulativo or "COMPLETADO",
        }
        for f in facturas
    ]


@router.get("/cliente/buscar/{ruc_cedula}")
def buscar_cliente_checkout_visitante(ruc_cedula: str, db: Session = Depends(get_db)):
    """Autocompletado en checkout por RUC/Cédula."""
    doc = re.sub(r"[^0-9A-Za-z-]", "", _limpiar_texto(ruc_cedula, max_len=20))
    if len(doc) < 6:
        return {"encontrado": False}

    cliente = db.query(Cliente).filter(Cliente.ruc_cedula == doc).first()
    if not cliente:
        return {"encontrado": False}

    ultima_factura = (
        db.query(Factura)
        .filter(or_(Factura.cliente_id == cliente.id, Factura.entidad_ruc == doc))
        .order_by(Factura.id.desc())
        .first()
    )

    serializado = serializar_cliente_web(cliente)

    return {
        "encontrado": True,
        "id": cliente.id,
        "nombre": cliente.nombre or "",
        "telefono": cliente.telefono or "",
        "correo": cliente.correo or "",
        "provincia": (ultima_factura.provincia if ultima_factura and ultima_factura.provincia else ""),
        "ciudad": cliente.ciudad or (ultima_factura.ciudad if ultima_factura else ""),
        "direccion": cliente.direccion or (ultima_factura.direccion_entrega if ultima_factura else ""),
        "referencia": (ultima_factura.referencia_direccion if ultima_factura else ""),
        "tipo_precio": serializado["tipo_precio"],
        "estatus_mayorista": serializado["estatus_mayorista"],
        "codigo_mayorista": serializado["codigo_mayorista"],
        "descuento_porcentaje": serializado["descuento_porcentaje"],
    }


@router.post("/auth/calcular-carrito")
def calcular_precios_cliente_web(data: CotizarCarritoClienteSchema, db: Session = Depends(get_db)):
    """
    Recalcula en backend los precios del carrito aplicando el descuento mayorista solo si
    el cliente está ACTIVO y tiene código de mayorista asignado, o la promoción vigente (el mayor beneficio).
    """
    desc_cliente = 0.0
    tipo_precio = "REGULAR"
    estatus_mayorista = "PENDIENTE"

    if data.cliente_id:
        cliente = db.query(Cliente).filter(Cliente.id == data.cliente_id).first()
        if cliente:
            estatus_mayorista = (getattr(cliente, "estatus_mayorista", None) or "PENDIENTE").strip().upper()
            desc_cliente = _descuento_mayorista_efectivo(cliente)
            tipo_precio = "MAYORISTA" if _mayorista_habilitado(cliente) else "REGULAR"

    detalle = []
    total_final = 0.0
    ahorro_mayorista = 0.0

    for item in data.items:
        sku_limpio = _limpiar_texto(item.sku, max_len=80)
        if not sku_limpio:
            continue
        variante = db.query(VarianteProducto).filter(VarianteProducto.sku == sku_limpio).first()
        if not variante:
            continue

        producto = variante.producto
        precio_base = max(0.0, float(variante.precio or 0.0))

        tipo_desc_prod = getattr(producto, "tipo_descuento", "GENERAL") or "GENERAL"
        desc_general = max(0.0, min(100.0, float(getattr(producto, "descuento_oferta", 0.0) or 0.0)))
        desc_var = max(0.0, min(100.0, float(getattr(variante, "descuento_porcentaje", 0.0) or 0.0)))
        en_promo = bool(producto and (producto.en_oferta or producto.en_liquidacion))

        desc_producto = 0.0
        if en_promo:
            desc_producto = desc_general if (tipo_desc_prod == "GENERAL" and desc_general > 0) else desc_var

        precio_promo_unit = round(max(0.0, precio_base * (1 - (desc_producto / 100))), 2)
        descuento_aplicado = max(desc_cliente, desc_producto)
        precio_unitario_final = round(max(0.0, precio_base * (1 - (descuento_aplicado / 100))), 2)
        subtotal = round(precio_unitario_final * item.cantidad, 2)
        total_final += subtotal

        if precio_unitario_final < precio_promo_unit:
            ahorro_mayorista += round((precio_promo_unit - precio_unitario_final) * item.cantidad, 2)

        detalle.append({
            "sku": variante.sku,
            "cantidad": item.cantidad,
            "precio_base": precio_base,
            "precio_promo": precio_promo_unit,
            "descuento_aplicado": descuento_aplicado,
            "precio_final": precio_unitario_final,
            "subtotal": subtotal,
        })

    return {
        "status": "success",
        "tipo_precio": tipo_precio,
        "estatus_mayorista": estatus_mayorista,
        "descuento_cliente": desc_cliente,
        "ahorro_mayorista": round(ahorro_mayorista, 2),
        "total_final": round(total_final, 2),
        "total": round(total_final, 2),
        "items": detalle,
    }
