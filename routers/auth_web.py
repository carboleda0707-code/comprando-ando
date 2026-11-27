import hashlib
import json
import traceback
import urllib.parse
import uuid
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

from config import NOMBRE_EMPRESA, TELEFONO_WHATSAPP
from database import Cliente, Factura, MovimientoInventario, Pago, get_db
from utils.email_sender import enviar_correo_nueva_venta
from utils.r2_uploader import subir_archivo_a_nube

router = APIRouter(prefix="/api/web/auth", tags=["Autenticación Clientes Web"])


def generar_hash_sha256(password: str) -> str:
    """Genera el hash SHA-256 estricto para las contraseñas."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


class RegistroWebSchema(BaseModel):
    nombre: str
    correo: EmailStr
    password: str
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    ruc_cedula: Optional[str] = None
    ciudad: Optional[str] = None


class LoginWebSchema(BaseModel):
    correo: str
    password: str


class SetPasswordSchema(BaseModel):
    correo: EmailStr
    password: str
    password_confirm: str


class SolicitudMayoristaSchema(BaseModel):
    cliente_id: Optional[int] = None
    nombre: Optional[str] = None
    correo: Optional[str] = None
    telefono: Optional[str] = None
    ruc_cedula: Optional[str] = None
    ciudad: Optional[str] = None


class ActivarCodigoMayoristaSchema(BaseModel):
    cliente_id: Optional[int] = None
    correo: Optional[str] = None
    codigo_mayorista: str


class ItemCarritoCalculoSchema(BaseModel):
    sku: str
    cantidad: int = 1
    precio_base: float = 0.0
    precio_promo: Optional[float] = None
    descuento_promo_pct: float = 0.0


class CalcularCarritoSchema(BaseModel):
    cliente_id: Optional[int] = None
    regla_descuento: str = "MAX_NO_ACUMULABLE"
    items: List[ItemCarritoCalculoSchema]


def _generar_ruc_web_fallback() -> str:
    return f"WEB-{uuid.uuid4().hex[:12].upper()}"


def _serializar_cliente(cliente: Cliente) -> dict:
    codigo = getattr(cliente, "codigo_mayorista", None)
    tipo_precio_raw = getattr(cliente, "tipo_precio", None) or "REGULAR"
    pct_raw = float(getattr(cliente, "descuento_porcentaje", 0) or 0)
    estatus_raw = getattr(cliente, "estatus_mayorista", None)

    es_mayorista_activo = bool(codigo) and tipo_precio_raw.upper() == "MAYORISTA" and pct_raw > 0
    tipo_precio_efectivo = "MAYORISTA" if es_mayorista_activo else "REGULAR"
    pct_efectivo = pct_raw if es_mayorista_activo else 0.0
    estatus_efectivo = "ACTIVO" if es_mayorista_activo else (estatus_raw or "NO_SOLICITADO")

    return {
        "id": cliente.id,
        "nombre": cliente.nombre,
        "correo": cliente.correo,
        "telefono": cliente.telefono,
        "direccion": cliente.direccion,
        "ciudad": getattr(cliente, "ciudad", None),
        "ruc_cedula": getattr(cliente, "ruc_cedula", None),
        "tipo_precio": tipo_precio_efectivo,
        "descuento_porcentaje": pct_efectivo,
        "codigo_mayorista": codigo if es_mayorista_activo else None,
        "estatus_mayorista": estatus_efectivo,
    }


def _calcular_precio_unitario_efectivo(
    precio_base: float,
    precio_promo: Optional[float],
    descuento_mayorista_pct: float,
    regla: str = "MAX_NO_ACUMULABLE",
) -> tuple[float, float]:
    base = max(0.0, float(precio_base or 0.0))
    promo = max(0.0, float(precio_promo if precio_promo is not None else base))
    pct_mayor = max(0.0, float(descuento_mayorista_pct or 0.0))

    precio_mayor = round(base * (1.0 - pct_mayor / 100.0), 2) if (pct_mayor > 0 and base > 0) else promo
    efectivo = round(min(promo, precio_mayor), 2) if regla == "MAX_NO_ACUMULABLE" else round(min(promo, precio_mayor), 2)
    ahorro_sobre_promo = round(max(0.0, promo - efectivo), 2)
    return efectivo, ahorro_sobre_promo


def _obtener_o_crear_cliente(
    db: Session,
    nombre: str,
    telefono: str,
    correo: Optional[str],
    ruc_cedula: str,
    razon_social: str,
    ciudad: str,
    direccion: str,
) -> Cliente:
    cliente = None
    correo_limpio = correo.lower().strip() if correo else None
    ruc_limpio = (ruc_cedula or "").strip()

    if correo_limpio:
        cliente = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()
    if not cliente and ruc_limpio:
        cliente = db.query(Cliente).filter(Cliente.ruc_cedula == ruc_limpio).first()

    if cliente:
        cliente.nombre = razon_social or nombre
        cliente.telefono = telefono
        cliente.direccion = direccion
        if hasattr(cliente, "ciudad"):
            cliente.ciudad = ciudad
        cliente.cliente_web = True
        if correo_limpio and not cliente.correo:
            cliente.correo = correo_limpio
        if ruc_limpio and (not cliente.ruc_cedula or cliente.ruc_cedula.startswith("WEB-")):
            cliente.ruc_cedula = ruc_limpio
        db.commit()
        db.refresh(cliente)
    else:
        cliente = Cliente(
            ruc_cedula=ruc_limpio or _generar_ruc_web_fallback(),
            nombre=razon_social or nombre,
            correo=correo_limpio,
            telefono=telefono,
            direccion=direccion,
            ciudad=ciudad,
            tipo_precio="REGULAR",
            estatus_mayorista="NO_SOLICITADO",
            cliente_web=True,
            password=None,
        )
        db.add(cliente)
        db.commit()
        db.refresh(cliente)
    return cliente


async def _registrar_orden_y_comprobante(
    db: Session,
    cliente: Cliente,
    ruc_cedula: str,
    razon_social: str,
    provincia: str,
    ciudad: str,
    direccion: str,
    referencia: Optional[str],
    items: str,
    comprobante: Optional[UploadFile],
    metodo_pago: Optional[str] = "TRANSFERENCIA",
    abono_inicial: Optional[float] = 0.0,
):
    url_comprobante = None
    comprobante_bytes = None
    comprobante_nombre = None

    if comprobante and comprobante.filename:
        comprobante_nombre = comprobante.filename
        comprobante_bytes = await comprobante.read()
        await comprobante.seek(0)
        url_comprobante = await subir_archivo_a_nube(comprobante, folder="comprobantes")

    cliente_data = _serializar_cliente(cliente)
    pct_mayor = float(cliente_data["descuento_porcentaje"] or 0.0)

    lista_items = json.loads(items)
    items_calculados = []
    total_pedido = 0.0

    for item in lista_items:
        cant_p = max(1, int(item.get("cantidad", 1)))
        p_base = float(item.get("precio_base") if item.get("precio_base") is not None else item.get("precio", 0))
        p_promo = float(item.get("precio_promo") if item.get("precio_promo") is not None else item.get("precio", p_base))
        prec_efectivo, _ = _calcular_precio_unitario_efectivo(p_base, p_promo, pct_mayor)
        subtotal_p = round(cant_p * prec_efectivo, 2)
        total_pedido = round(total_pedido + subtotal_p, 2)

        item_copia = dict(item)
        item_copia["precio"] = prec_efectivo
        items_calculados.append(item_copia)

    prefijo_orden = datetime.now().strftime("%y%m")
    conteo = db.query(Factura).count() + 1
    numero_orden = f"{prefijo_orden}{conteo:03d}"

    es_acumulativo = (metodo_pago or "").strip().lower() == "plan acumulativo"
    abono_val = float(abono_inicial or 0.0)
    monto_pago = abono_val if (es_acumulativo and abono_val > 0) else total_pedido
    saldo_restante = round(max(0.0, total_pedido - monto_pago), 2) if es_acumulativo else 0.0
    estado_acum = ("ABONADO" if monto_pago > 0 else "PENDIENTE") if es_acumulativo else "NO_APLICA"

    nueva_factura = Factura(
        tipo_factura="VENTA",
        numero_factura=numero_orden,
        fecha_factura=date.today(),
        entidad_ruc=ruc_cedula,
        entidad_nombre=razon_social,
        total_factura=total_pedido,
        cliente_id=cliente.id,
        provincia=provincia,
        ciudad=ciudad,
        direccion_entrega=direccion,
        referencia_direccion=referencia,
        estado_despacho="POR APROBAR",
        url_pagofactura=url_comprobante or None,
        es_plan_acumulativo=es_acumulativo,
        saldo_pendiente=saldo_restante,
        estado_acumulativo=estado_acum,
    )
    db.add(nueva_factura)
    db.commit()
    db.refresh(nueva_factura)

    for item in items_calculados:
        sku_p = item.get("sku") or item.get("codigo") or item.get("name") or "ITEM-WEB"
        cant_p = int(item.get("cantidad", 1))
        prec_p = float(item.get("precio", 0))
        subtotal_p = round(cant_p * prec_p, 2)

        nuevo_mov = MovimientoInventario(
            sku=sku_p,
            tipo_movimiento="VENTA",
            cantidad=-cant_p,
            referencia_factura=numero_orden,
            valor_neto=subtotal_p,
            entidad_asociada=razon_social,
            fecha_hora=datetime.now(),
        )
        db.add(nuevo_mov)
    db.commit()

    nuevo_pago = Pago(
        factura_id=nueva_factura.id,
        metodo_pago=(metodo_pago or "TRANSFERENCIA").upper(),
        codigo_transferencia=url_comprobante or "Sin comprobante adjunto",
        monto=monto_pago,
    )
    db.add(nuevo_pago)
    db.commit()

    return nueva_factura, numero_orden, total_pedido, items_calculados, url_comprobante, comprobante_bytes, comprobante_nombre


@router.post("/registro")
def registrar_cliente_web(data: RegistroWebSchema, db: Session = Depends(get_db)):
    try:
        correo_limpio = data.correo.lower().strip()
        existente = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()

        if existente:
            if existente.password:
                raise HTTPException(status_code=400, detail="Este correo ya se encuentra registrado.")
            existente.nombre = data.nombre
            existente.password = generar_hash_sha256(data.password)
            existente.telefono = data.telefono or existente.telefono
            existente.direccion = data.direccion or existente.direccion
            if data.ruc_cedula and data.ruc_cedula.strip():
                existente.ruc_cedula = data.ruc_cedula.strip()
            if data.ciudad and hasattr(existente, "ciudad"):
                existente.ciudad = data.ciudad.strip()
            existente.cliente_web = True
            db.commit()
            db.refresh(existente)
            return {
                "status": "success",
                "mensaje": "¡Cuenta activada y registrada exitosamente!",
                "cliente": _serializar_cliente(existente),
            }

        hashed_password = generar_hash_sha256(data.password)
        ruc_valor = (data.ruc_cedula or "").strip() or _generar_ruc_web_fallback()

        nuevo_cliente = Cliente(
            ruc_cedula=ruc_valor,
            nombre=data.nombre,
            correo=correo_limpio,
            password=hashed_password,
            telefono=data.telefono,
            direccion=data.direccion,
            tipo_precio="REGULAR",
            estatus_mayorista="NO_SOLICITADO",
            cliente_web=True,
        )
        if data.ciudad and hasattr(nuevo_cliente, "ciudad"):
            nuevo_cliente.ciudad = data.ciudad.strip()

        db.add(nuevo_cliente)
        db.commit()
        db.refresh(nuevo_cliente)

        return {
            "status": "success",
            "mensaje": "¡Cuenta creada exitosamente!",
            "cliente": _serializar_cliente(nuevo_cliente),
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Error en registro: {str(e)}")


@router.post("/login")
def login_cliente_web(data: LoginWebSchema, db: Session = Depends(get_db)):
    try:
        identificador = data.correo.lower().strip()
        cliente = (
            db.query(Cliente)
            .filter((Cliente.correo == identificador) | (Cliente.ruc_cedula == data.correo.strip()))
            .first()
        )

        if not cliente:
            raise HTTPException(status_code=401, detail="Credenciales no registradas en el sistema.")

        if not cliente.password:
            return {
                "status": "requiere_password",
                "mensaje": "Detectamos una compra previa por transferencia. Por favor configure su contraseña.",
                "correo": cliente.correo,
            }

        password_hash = generar_hash_sha256(data.password)
        if cliente.password != password_hash:
            raise HTTPException(status_code=401, detail="Contraseña incorrecta.")

        return {
            "status": "success",
            "mensaje": f"¡Bienvenido de nuevo, {cliente.nombre}!",
            "cliente": _serializar_cliente(cliente),
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error en login: {str(e)}")


@router.post("/configurar-password")
def configurar_password_inicial(data: SetPasswordSchema, db: Session = Depends(get_db)):
    try:
        if data.password != data.password_confirm:
            raise HTTPException(status_code=400, detail="Las contraseñas no coinciden.")

        correo_limpio = data.correo.lower().strip()
        cliente = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()
        if not cliente:
            raise HTTPException(status_code=404, detail="Cliente no encontrado.")

        cliente.password = generar_hash_sha256(data.password)
        cliente.cliente_web = True
        db.commit()

        return {
            "status": "success",
            "mensaje": "Contraseña configurada exitosamente. Ya puede iniciar sesión.",
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al configurar contraseña: {str(e)}")


@router.post("/solicitar-mayorista")
def solicitar_mayorista(data: SolicitudMayoristaSchema, db: Session = Depends(get_db)):
    try:
        cliente = None
        if data.cliente_id:
            cliente = db.query(Cliente).filter(Cliente.id == data.cliente_id).first()
        if not cliente and data.correo:
            cliente = db.query(Cliente).filter(Cliente.correo == data.correo.lower().strip()).first()

        if cliente:
            if hasattr(cliente, "estatus_mayorista") and not getattr(cliente, "codigo_mayorista", None):
                cliente.estatus_mayorista = "PENDIENTE_VALIDACION"
            if data.telefono and not cliente.telefono:
                cliente.telefono = data.telefono.strip()
            if data.ruc_cedula and (not cliente.ruc_cedula or cliente.ruc_cedula.startswith("WEB-")):
                cliente.ruc_cedula = data.ruc_cedula.strip()
            if data.ciudad and hasattr(cliente, "ciudad"):
                cliente.ciudad = data.ciudad.strip()
            db.commit()
            db.refresh(cliente)

        return {
            "status": "success",
            "mensaje": "Solicitud de cuenta mayorista registrada. Será validada por administración antes de asignar su código.",
            "cliente": _serializar_cliente(cliente) if cliente else None,
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Error al registrar solicitud mayorista: {str(e)}")


@router.post("/activar-codigo-mayorista")
def activar_codigo_mayorista(data: ActivarCodigoMayoristaSchema, db: Session = Depends(get_db)):
    try:
        codigo_ingresado = (data.codigo_mayorista or "").strip().upper()
        if not codigo_ingresado:
            raise HTTPException(status_code=400, detail="Debe ingresar un código mayorista.")

        cliente = None
        if data.cliente_id:
            cliente = db.query(Cliente).filter(Cliente.id == data.cliente_id).first()
        if not cliente and data.correo:
            cliente = db.query(Cliente).filter(Cliente.correo == data.correo.lower().strip()).first()

        if not cliente:
            raise HTTPException(status_code=404, detail="Debe iniciar sesión para activar su código mayorista.")

        codigo_asignado = (getattr(cliente, "codigo_mayorista", None) or "").strip().upper()
        pct_asignado = float(getattr(cliente, "descuento_porcentaje", 0) or 0)

        if not codigo_asignado or codigo_asignado != codigo_ingresado or pct_asignado <= 0:
            raise HTTPException(
                status_code=400,
                detail="Código mayorista inválido o pendiente de validación administrativa.",
            )

        cliente.tipo_precio = "MAYORISTA"
        if hasattr(cliente, "estatus_mayorista"):
            cliente.estatus_mayorista = "ACTIVO"
        db.commit()
        db.refresh(cliente)

        return {
            "status": "success",
            "mensaje": f"¡Código mayorista {codigo_asignado} activado! Descuento asignado: {pct_asignado:g}%.",
            "cliente": _serializar_cliente(cliente),
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Error al activar código mayorista: {str(e)}")


@router.post("/calcular-carrito")
def calcular_carrito(data: CalcularCarritoSchema, db: Session = Depends(get_db)):
    try:
        pct_mayor = 0.0
        if data.cliente_id:
            cliente = db.query(Cliente).filter(Cliente.id == data.cliente_id).first()
            if cliente:
                info = _serializar_cliente(cliente)
                pct_mayor = float(info["descuento_porcentaje"] or 0.0)

        subtotal_promo = 0.0
        total_final = 0.0
        ahorro_mayorista = 0.0
        items_out = []

        for it in data.items:
            cant = max(1, int(it.cantidad or 1))
            p_base = float(it.precio_base or 0.0)
            p_promo = float(it.precio_promo if it.precio_promo is not None else p_base)
            p_efectivo, ahorro_unit = _calcular_precio_unitario_efectivo(
                p_base, p_promo, pct_mayor, data.regla_descuento
            )

            sub_promo_item = round(p_promo * cant, 2)
            sub_final_item = round(p_efectivo * cant, 2)
            ahorro_item = round(ahorro_unit * cant, 2)

            subtotal_promo = round(subtotal_promo + sub_promo_item, 2)
            total_final = round(total_final + sub_final_item, 2)
            ahorro_mayorista = round(ahorro_mayorista + ahorro_item, 2)

            items_out.append({
                "sku": it.sku,
                "cantidad": cant,
                "precio_base": p_base,
                "precio_promo": p_promo,
                "precio_efectivo": p_efectivo,
                "subtotal_final": sub_final_item,
            })

        return {
            "status": "success",
            "regla_descuento": data.regla_descuento,
            "descuento_mayorista_pct": pct_mayor,
            "subtotal_promo": subtotal_promo,
            "ahorro_mayorista": ahorro_mayorista,
            "total_final": total_final,
            "items": items_out,
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error al calcular carrito: {str(e)}")


@router.get("/pedidos/{cliente_id}")
def obtener_historial_pedidos(cliente_id: int, db: Session = Depends(get_db)):
    facturas = db.query(Factura).filter(Factura.cliente_id == cliente_id).all()
    resultado = []
    for f in facturas:
        val_nc = f.numero_control
        ctrl_str = (
            str(val_nc).strip()
            if (val_nc is not None and str(val_nc).strip() not in ["None", "null", "", "SIN CONTROL", "nan", "NaN"])
            else "SIN CONTROL"
        )

        resultado.append({
            "factura_id": f.id,
            "numero_factura": f.numero_factura,
            "fecha": str(f.fecha_factura),
            "total": f.total_factura,
            "estado_despacho": f.estado_despacho or "PENDIENTE",
            "courier": f.courier_nombre or "Pendiente",
            "numero_guia": f.numero_guia or "SIN GUÍA",
            "numero_control": ctrl_str,
            "es_plan_acumulativo": bool(getattr(f, "es_plan_acumulativo", False)),
            "saldo_pendiente": float(getattr(f, "saldo_pendiente", 0.0) or 0.0),
            "estado_acumulativo": getattr(f, "estado_acumulativo", None) or "PENDIENTE",
        })
    return resultado


@router.post("/checkout-whatsapp")
async def checkout_whatsapp(
    nombre: str = Form(...),
    telefono: str = Form(...),
    correo: Optional[str] = Form(None),
    ruc_cedula: str = Form(...),
    razon_social: str = Form(...),
    provincia: str = Form(...),
    ciudad: str = Form(...),
    direccion: str = Form(...),
    referencia: Optional[str] = Form(None),
    items: str = Form(...),
    comprobante: Optional[UploadFile] = File(None),
    accept_lopdp: Optional[bool] = Form(False),
    metodo_pago: Optional[str] = Form("TRANSFERENCIA"),
    abono_inicial: Optional[float] = Form(0.0),
    db: Session = Depends(get_db),
):
    try:
        cliente = _obtener_o_crear_cliente(
            db=db,
            nombre=nombre,
            telefono=telefono,
            correo=correo,
            ruc_cedula=ruc_cedula,
            razon_social=razon_social,
            ciudad=ciudad,
            direccion=direccion,
        )

        (
            _,
            numero_orden,
            total_pedido,
            lista_items,
            url_comprobante,
            _,
            _,
        ) = await _registrar_orden_y_comprobante(
            db=db,
            cliente=cliente,
            ruc_cedula=ruc_cedula,
            razon_social=razon_social,
            provincia=provincia,
            ciudad=ciudad,
            direccion=direccion,
            referencia=referencia,
            items=items,
            comprobante=comprobante,
            metodo_pago=metodo_pago,
            abono_inicial=abono_inicial,
        )

        mensaje = f"¡Hola! 👋 Acabo de realizar un pedido en {NOMBRE_EMPRESA}:\n\n"
        mensaje += f"📦 *Orden N°:* {numero_orden} (Por Aprobar)\n"
        mensaje += f"👤 *Cliente:* {nombre} ({razon_social})\n"
        mensaje += f"🆔 *RUC/Cédula:* {ruc_cedula}\n"
        mensaje += f"📍 *Envío:* {provincia} - {ciudad}\n"
        mensaje += f"🏠 *Dirección:* {direccion} ({referencia})\n\n"
        mensaje += "🛍️ *Detalle de Productos:*\n"
        for item in lista_items:
            p_nombre = item.get("name") or item.get("nombre") or "Producto"
            mensaje += f"- {p_nombre} (Talla: {item.get('talla')}, Color: {item.get('color')}) x{item.get('cantidad')} - ${float(item.get('precio', 0)):.2f}\n"

        mensaje += f"\n💰 *Total Cancelado:* ${total_pedido:.2f}\n"
        if url_comprobante:
            mensaje += f"📎 *Comprobante:* {url_comprobante}"

        encoded_mensaje = urllib.parse.quote(mensaje)
        whatsapp_url = f"https://wa.me/{TELEFONO_WHATSAPP}?text={encoded_mensaje}"

        return {
            "status": "success",
            "mensaje": "Pedido registrado en estado 'Por Aprobar' exitosamente.",
            "whatsapp_url": whatsapp_url,
            "url_comprobante": url_comprobante,
        }
    except Exception as e:
        db.rollback()
        error_det = traceback.format_exc()
        print("ERROR EN CHECKOUT WHATSAPP:", error_det)
        raise HTTPException(status_code=500, detail=f"Error interno: {str(e)}")


@router.post("/checkout-correo")
async def checkout_correo(
    nombre: str = Form(...),
    telefono: str = Form(...),
    correo: Optional[str] = Form(None),
    ruc_cedula: str = Form(...),
    razon_social: str = Form(...),
    provincia: str = Form(...),
    ciudad: str = Form(...),
    direccion: str = Form(...),
    referencia: Optional[str] = Form(None),
    items: str = Form(...),
    comprobante: Optional[UploadFile] = File(None),
    accept_lopdp: Optional[bool] = Form(False),
    metodo_pago: Optional[str] = Form("TRANSFERENCIA"),
    abono_inicial: Optional[float] = Form(0.0),
    db: Session = Depends(get_db),
):
    try:
        cliente = _obtener_o_crear_cliente(
            db=db,
            nombre=nombre,
            telefono=telefono,
            correo=correo,
            ruc_cedula=ruc_cedula,
            razon_social=razon_social,
            ciudad=ciudad,
            direccion=direccion,
        )

        (
            _,
            numero_orden,
            total_pedido,
            _,
            url_comprobante,
            comprobante_bytes,
            comprobante_nombre,
        ) = await _registrar_orden_y_comprobante(
            db=db,
            cliente=cliente,
            ruc_cedula=ruc_cedula,
            razon_social=razon_social,
            provincia=provincia,
            ciudad=ciudad,
            direccion=direccion,
            referencia=referencia,
            items=items,
            comprobante=comprobante,
            metodo_pago=metodo_pago,
            abono_inicial=abono_inicial,
        )

        datos_pedido = {
            "num_factura": numero_orden,
            "razon_social": razon_social,
            "ruc_cedula": ruc_cedula,
            "telefono": telefono,
            "ciudad": ciudad,
            "provincia": provincia,
            "direccion": direccion,
            "total": total_pedido,
        }

        enviar_correo_nueva_venta(
            datos_pedido=datos_pedido,
            comprobante_bytes=comprobante_bytes,
            comprobante_nombre=comprobante_nombre,
            url_comprobante=url_comprobante,
        )

        return {
            "status": "success",
            "mensaje": "Pedido registrado y notificado por correo exitosamente.",
            "url_comprobante": url_comprobante,
        }
    except Exception as e:
        db.rollback()
        error_det = traceback.format_exc()
        print("ERROR EN CHECKOUT CORREO:", error_det)
        raise HTTPException(status_code=500, detail=f"Error interno: {str(e)}")
