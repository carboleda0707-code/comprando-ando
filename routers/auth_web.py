from fastapi import APIRouter, Depends, HTTPException, File, UploadFile, Form
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from database import get_db, Cliente, Factura, Pago, MovimientoInventario
from typing import Optional
import json
import urllib.parse
from datetime import date, datetime
import traceback
import hashlib
from config import NOMBRE_EMPRESA, TELEFONO_WHATSAPP
from utils.r2_uploader import subir_archivo_a_nube
from utils.email_sender import enviar_correo_nueva_venta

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


class LoginWebSchema(BaseModel):
    correo: EmailStr
    password: str


class SetPasswordSchema(BaseModel):
    correo: EmailStr
    password: str
    password_confirm: str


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
    if correo:
        cliente = db.query(Cliente).filter(Cliente.correo == correo.lower().strip()).first()
    if not cliente:
        cliente = db.query(Cliente).filter(Cliente.ruc_cedula == ruc_cedula).first()

    if cliente:
        cliente.nombre = razon_social or nombre
        cliente.telefono = telefono
        cliente.direccion = direccion
        cliente.ciudad = ciudad
        cliente.cliente_web = True
        if correo and not cliente.correo:
            cliente.correo = correo.lower().strip()
        db.commit()
    else:
        cliente = Cliente(
            ruc_cedula=ruc_cedula,
            nombre=razon_social or nombre,
            correo=correo.lower().strip() if correo else None,
            telefono=telefono,
            direccion=direccion,
            ciudad=ciudad,
            tipo_precio="REGULAR",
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

    lista_items = json.loads(items)
    total_pedido = sum(
        float(item.get("precio", 0)) * int(item.get("cantidad", 1))
        for item in lista_items
    )

    prefijo_orden = datetime.now().strftime("%y%m")
    conteo = db.query(Factura).count() + 1
    numero_orden = f"{prefijo_orden}{conteo:03d}"

    es_acumulativo = (metodo_pago or "").strip().lower() == "plan acumulativo"
    abono_val = float(abono_inicial or 0.0)
    monto_pago = abono_val if (es_acumulativo and abono_val > 0) else total_pedido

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
    )
    db.add(nueva_factura)
    db.commit()
    db.refresh(nueva_factura)

    for item in lista_items:
        sku_p = item.get("sku") or item.get("codigo") or item.get("name") or "ITEM-WEB"
        cant_p = int(item.get("cantidad", 1))
        prec_p = float(item.get("precio", 0))
        subtotal_p = cant_p * prec_p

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

    return nueva_factura, numero_orden, total_pedido, lista_items, url_comprobante, comprobante_bytes, comprobante_nombre


@router.post("/registro")
def registrar_cliente_web(data: RegistroWebSchema, db: Session = Depends(get_db)):
    try:
        correo_limpio = data.correo.lower().strip()
        existente = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()

        if existente:
            if existente.password:
                raise HTTPException(status_code=400, detail="Este correo ya se encuentra registrado.")
            else:
                existente.nombre = data.nombre
                existente.password = generar_hash_sha256(data.password)
                existente.telefono = data.telefono or existente.telefono
                existente.direccion = data.direccion or existente.direccion
                existente.cliente_web = True
                db.commit()
                db.refresh(existente)
                return {
                    "status": "success",
                    "mensaje": "¡Cuenta activada y registrada exitosamente!",
                    "cliente": {
                        "id": existente.id,
                        "nombre": existente.nombre,
                        "correo": existente.correo,
                        "telefono": existente.telefono,
                        "direccion": existente.direccion,
                    },
                }

        hashed_password = generar_hash_sha256(data.password)

        nuevo_cliente = Cliente(
            ruc_cedula=correo_limpio[:20],
            nombre=data.nombre,
            correo=correo_limpio,
            password=hashed_password,
            telefono=data.telefono,
            direccion=data.direccion,
            cliente_web=True,
        )
        db.add(nuevo_cliente)
        db.commit()
        db.refresh(nuevo_cliente)

        return {
            "status": "success",
            "mensaje": "¡Cuenta creada exitosamente!",
            "cliente": {
                "id": nuevo_cliente.id,
                "nombre": nuevo_cliente.nombre,
                "correo": nuevo_cliente.correo,
                "telefono": nuevo_cliente.telefono,
                "direccion": nuevo_cliente.direccion,
            },
        }
    except HTTPException as he:
        raise he
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Error en registro: {str(e)}")


@router.post("/login")
def login_cliente_web(data: LoginWebSchema, db: Session = Depends(get_db)):
    try:
        correo_limpio = data.correo.lower().strip()
        cliente = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()

        if not cliente:
            raise HTTPException(status_code=401, detail="Correo no registrado en el sistema.")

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
            "cliente": {
                "id": cliente.id,
                "nombre": cliente.nombre,
                "correo": cliente.correo,
                "telefono": cliente.telefono,
                "direccion": cliente.direccion,
            },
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
            mensaje += f"- {p_nombre} (Talla: {item.get('talla')}, Color: {item.get('color')}) x{item.get('cantidad')} - ${item.get('precio')}\n"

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