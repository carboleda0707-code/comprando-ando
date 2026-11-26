import hashlib
import urllib.parse
from datetime import datetime, date
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, Query, HTTPException, UploadFile, File, Form, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import text
from database import get_db, Producto, Categoria, Cliente, Factura, Pago, VarianteProducto, MovimientoInventario, AbonoPlanAcumulativo
from typing import Optional
from pydantic import BaseModel
import json
import os
import re
import secrets
import string
from utils.r2_uploader import subir_archivo_a_nube
from config import (
    NOMBRE_EMPRESA, TELEFONO_WHATSAPP, CORREO_EMPRESA, DIRECCION_EMPRESA,
    INSTAGRAM_URL, FACEBOOK_URL, TIKTOK_URL, WHATSAPP_LINK
)
from utils.email_sender import enviar_correo_nueva_venta

router = APIRouter()

TIMEZONE_NAME = (os.getenv("TIMEZONE") or "America/Guayaquil").strip()
_slug_empresa = re.sub(r"[^a-z0-9]+", "_", (NOMBRE_EMPRESA or "tienda").lower()).strip("_") or "tienda"
_carpeta_base_r2 = (os.getenv("R2_FOLDER_PREFIX") or _slug_empresa).strip("/")


def _obtener_tz() -> ZoneInfo:
    try:
        return ZoneInfo(TIMEZONE_NAME)
    except Exception:
        return ZoneInfo("UTC")


def generar_hash_sha256(password: str) -> str:
    """Genera el hash SHA-256 estricto para las contraseñas."""
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


class LoginSchema(BaseModel):
    correo: str
    password: str


class SetPasswordSchema(BaseModel):
    correo: str
    password: str
    password_confirm: str


class WebConfigModel(BaseModel):
    seccion: str
    contenido: dict


# ==============================================================================
# GESTIÓN DE CAMPAÑA FESTIVA WEB
# ==============================================================================

def obtener_campana_festiva_activa(db: Session) -> Optional[dict]:
    """Verifica si existe una campaña festiva web activa y dentro del rango de fecha/hora actual."""
    try:
        row = db.execute(text("SELECT contenido FROM configuracion_web WHERE seccion = 'campana_festiva';")).fetchone()
        if not row:
            return None
        contenido = row[0]
        if isinstance(contenido, str):
            contenido = json.loads(contenido)

        if not contenido.get("activo", False):
            return None

        tz_local = _obtener_tz()
        now_local = datetime.now(tz_local)
        inicio_str = contenido.get("fecha_inicio")
        fin_str = contenido.get("fecha_fin")

        if inicio_str and fin_str:
            inicio = datetime.fromisoformat(inicio_str).replace(tzinfo=tz_local)
            fin = datetime.fromisoformat(fin_str).replace(tzinfo=tz_local)

            if inicio <= now_local <= fin:
                return contenido
    except Exception as e:
        print(f"Error al verificar campaña festiva web: {e}")
    return None


# ==============================================================================
# GESTIÓN DINÁMICA DEL HOME (POSTGRESQL + JSONB)
# ==============================================================================

def init_web_db_table(db: Session):
    """Crea la tabla configuracion_web e inserta valores por defecto si no existen."""
    try:
        db.execute(text("""
        CREATE TABLE IF NOT EXISTS configuracion_web (
            id SERIAL PRIMARY KEY,
            seccion VARCHAR(50) UNIQUE NOT NULL,
            contenido JSONB NOT NULL,
            actualizado_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        """))
        db.commit()

        nombre_marca = NOMBRE_EMPRESA or "Nuestra Tienda"

        default_data = [
            (
                "sec05",
                json.dumps({
                    "slide1": {
                        "tag": "Nueva Colección",
                        "titulo": "Calidad y Estilo en Cada Detalle",
                        "descripcion": "Descubre nuestra selección destacada con disponibilidad inmediata.",
                        "btn_texto": "Ver Colección →",
                        "imagen": "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=1200&q=80"
                    },
                    "slide2": {
                        "tag": "Línea Especializada",
                        "titulo": "Diseño Pensado para Tu Día a Día",
                        "descripcion": "Modelos seleccionados con acabados de alta durabilidad y confort.",
                        "btn_texto": "Explorar Modelos →",
                        "imagen": "https://images.unsplash.com/photo-1524504388940-b1c1722653e1?auto=format&fit=crop&w=1200&q=80"
                    },
                    "slide3": {
                        "tag": "Destacados",
                        "titulo": "Ajuste y Definición Superior",
                        "descripcion": "Opciones ideales para complementar tu estilo con comodidad.",
                        "btn_texto": "Ver Destacados →",
                        "imagen": "https://images.unsplash.com/photo-1509631179647-0177331693ae?auto=format&fit=crop&w=1200&q=80"
                    },
                    "slide4": {
                        "tag": "Envíos Seguros",
                        "titulo": "Envíos a Todo el País",
                        "descripcion": "Atención directa y seguimiento de tu orden hasta la puerta de tu hogar.",
                        "btn_texto": "Comprar Ahora →",
                        "imagen": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=1200&q=80"
                    }
                })
            ),
            (
                "sec1",
                json.dumps({
                    "titulo": "HISTORIA",
                    "subtitulo": nombre_marca,
                    "parrafo1": f"{nombre_marca} nació con el compromiso de ofrecer productos confiables y una atención cercana a cada cliente.",
                    "parrafo2": "Con el tiempo ampliamos nuestro catálogo y procesos para atender ventas al por mayor y al por menor con trazabilidad.",
                    "parrafo3": f"En {nombre_marca} priorizamos la calidad, el cumplimiento y la confianza en cada entrega.",
                    "multimedia": "banner_historia.jpg"
                })
            ),
            (
                "sec2",
                json.dumps({
                    "tiktok_url": "https://tiktok.com"
                })
            ),
            (
                "sec3",
                json.dumps({
                    "card1": {
                        "tag": "PUBLICIDAD 1",
                        "titulo": "Colección Principal",
                        "descripcion": "Modelos destacados para uso diario.",
                        "link_texto": "Ver Colección →",
                        "multimedia": "publi_1.jpg"
                    },
                    "card2": {
                        "tag": "PUBLICIDAD 2",
                        "titulo": "Confort y Durabilidad",
                        "descripcion": "Diseñados para brindar el mejor rendimiento.",
                        "link_texto": "Ver Modelos →",
                        "multimedia": "publi_2.jpg"
                    },
                    "card3": {
                        "tag": "PUBLICIDAD 3",
                        "titulo": "Ofertas y Novedades",
                        "descripcion": "Aprovecha nuestras referencias seleccionadas.",
                        "link_texto": "Descubrir →",
                        "multimedia": "publi_3.jpg"
                    }
                })
            )
        ]

        for seccion, contenido in default_data:
            db.execute(text("""
                INSERT INTO configuracion_web (seccion, contenido)
                VALUES (:seccion, CAST(:contenido AS jsonb))
                ON CONFLICT (seccion) DO NOTHING;
            """), {"seccion": seccion, "contenido": contenido})
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"Error al inicializar tabla web: {e}")


@router.get("/api/web/home-config")
@router.get("/web/home-config")
@router.get("/web/home")
def get_web_home(db: Session = Depends(get_db)):
    """Obtiene la configuración completa del Home almacenada en PostgreSQL."""
    init_web_db_table(db)
    try:
        result = db.execute(text("SELECT seccion, contenido FROM configuracion_web;")).fetchall()
        resultado = {}
        for row in result:
            seccion_name = row[0]
            seccion_content = row[1]
            if isinstance(seccion_content, str):
                seccion_content = json.loads(seccion_content)
            resultado[seccion_name] = seccion_content
        return resultado
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error al obtener configuración web: {str(e)}")


@router.post("/api/web/home-config")
@router.post("/web/home-config")
@router.post("/web/home")
def update_web_home(config: WebConfigModel, db: Session = Depends(get_db)):
    """Actualiza o guarda una sección de la web en PostgreSQL (UPSERT)."""
    init_web_db_table(db)
    try:
        db.execute(text("""
            INSERT INTO configuracion_web (seccion, contenido, actualizado_at)
            VALUES (:seccion, CAST(:contenido AS jsonb), NOW())
            ON CONFLICT (seccion)
            DO UPDATE SET
                contenido = EXCLUDED.contenido,
                actualizado_at = NOW();
        """), {"seccion": config.seccion, "contenido": json.dumps(config.contenido)})
        db.commit()
        return {
            "status": "success",
            "message": f"Sección '{config.seccion}' actualizada exitosamente en PostgreSQL."
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al actualizar la sección: {str(e)}")


# ==============================================================================
# ENDPOINTS PÚBLICOS DE CONFIG, INVENTARIO Y AUTENTICACIÓN
# ==============================================================================

@router.get("/config/empresa")
def obtener_info_empresa():
    return {
        "nombre": NOMBRE_EMPRESA,
        "telefono_whatsapp": TELEFONO_WHATSAPP,
        "correo": CORREO_EMPRESA,
        "direccion": DIRECCION_EMPRESA,
        "redes": {
            "instagram": INSTAGRAM_URL,
            "facebook": FACEBOOK_URL,
            "tiktok": TIKTOK_URL,
            "whatsapp": WHATSAPP_LINK
        }
    }


@router.get("/api/web/inventario")
@router.get("/web/inventario")
def listar_inventario_publico(categoria: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(Producto)

    if categoria and categoria.upper() != "TODAS":
        query = query.filter(Producto.categoria.ilike(f"%{categoria}%"))

    productos_db = query.all()

    campana_festiva = obtener_campana_festiva_activa(db)
    porcentaje_festivo = float(campana_festiva.get("porcentaje", 0.0)) if campana_festiva else 0.0

    productos_agrupados = {}

    for prod in productos_db:
        nombre_base = prod.nombre.strip() if prod.nombre else "Sin Nombre"
        variantes = [v for v in prod.variantes if (getattr(v, "stock_actual", 0) or getattr(v, "stock", 0)) >= 0]

        if not variantes and hasattr(prod, "precio"):
            variantes = [prod]

        if variantes:
            if nombre_base not in productos_agrupados:
                productos_agrupados[nombre_base] = {
                    "id": prod.id,
                    "nombre": nombre_base,
                    "modelo": getattr(prod, "modelo", nombre_base),
                    "categoria": prod.categoria,
                    "imagen_url": getattr(prod, "imagen_url", "") or "",
                    "imagen_1": getattr(prod, "imagen_1", "") or "",
                    "imagen_2": getattr(prod, "imagen_2", "") or "",
                    "imagen_3": getattr(prod, "imagen_3", "") or "",
                    "imagen_4": getattr(prod, "imagen_4", "") or "",
                    "video_url": getattr(prod, "video_url", "") or "",
                    "cartilla_url": getattr(prod, "cartilla_url", "") or "",
                    "en_liquidacion": bool(getattr(prod, "en_liquidacion", False)),
                    "es_nuevo": bool(getattr(prod, "es_nuevo", False)),
                    "en_oferta": bool(getattr(prod, "en_oferta", False)) or (porcentaje_festivo > 0),
                    "descuento_oferta": porcentaje_festivo if porcentaje_festivo > 0 else float(getattr(prod, "descuento_oferta", 0.0) or 0.0),
                    "variantes": []
                }

            for v in variantes:
                stock_val = getattr(v, "stock_actual", 0) or getattr(v, "stock", 0) or 10
                precio_original = float(getattr(v, "precio", 0) or getattr(prod, "precio", 0) or 0)
                desc_var = float(getattr(v, "descuento_porcentaje", 0.0) or 0.0)
                en_oferta_prod = bool(getattr(prod, "en_oferta", False))
                desc_oferta_prod = float(getattr(prod, "descuento_oferta", 0.0) or 0.0)

                if porcentaje_festivo > 0:
                    porcentaje_aplicado = porcentaje_festivo
                else:
                    porcentaje_aplicado = desc_var if desc_var > 0 else (desc_oferta_prod if en_oferta_prod else 0.0)

                precio_final = precio_original * (1 - (porcentaje_aplicado / 100.0)) if porcentaje_aplicado > 0 else precio_original

                sku_v = getattr(v, "sku", f"SKU-{getattr(v, 'id', prod.id)}")
                talla_v = str(getattr(v, "talla", "")).strip().upper()
                color_v = str(getattr(v, "color", "")).strip().upper()

                existentes_skus = [var["sku"] for var in productos_agrupados[nombre_base]["variantes"]]
                if sku_v not in existentes_skus:
                    productos_agrupados[nombre_base]["variantes"].append({
                        "id": getattr(v, "id", prod.id),
                        "sku": sku_v,
                        "talla": talla_v if talla_v else "ÚNICA",
                        "color": color_v if color_v else "ÚNICO",
                        "precio": precio_original,
                        "descuento_porcentaje": porcentaje_aplicado,
                        "precio_final": round(precio_final, 2),
                        "stock": stock_val,
                        "imagen_url": getattr(v, "imagen_url", "") or getattr(prod, "imagen_url", "") or ""
                    })

    return list(productos_agrupados.values())


@router.get("/api/web/producto/{producto_id}")
@router.get("/web/producto/{producto_id}")
def obtener_producto_dinamico(producto_id: int, db: Session = Depends(get_db)):
    prod = db.query(Producto).filter(Producto.id == producto_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    variantes_activas = [v for v in prod.variantes if v.stock_actual > 0]

    campana_festiva = obtener_campana_festiva_activa(db)
    porcentaje_festivo = float(campana_festiva.get("porcentaje", 0.0)) if campana_festiva else 0.0

    variantes_data = []
    for v in variantes_activas:
        precio_original = float(v.precio)
        desc_var = float(getattr(v, "descuento_porcentaje", 0.0) or 0.0)
        en_oferta_prod = bool(getattr(prod, "en_oferta", False))
        desc_oferta_prod = float(getattr(prod, "descuento_oferta", 0.0) or 0.0)

        if porcentaje_festivo > 0:
            porcentaje_aplicado = porcentaje_festivo
        else:
            porcentaje_aplicado = desc_var if desc_var > 0 else (desc_oferta_prod if en_oferta_prod else 0.0)

        precio_final = precio_original * (1 - (porcentaje_aplicado / 100.0)) if porcentaje_aplicado > 0 else precio_original

        variantes_data.append({
            "id": v.id,
            "sku": v.sku,
            "talla": v.talla,
            "color": v.color,
            "precio": precio_original,
            "descuento_porcentaje": porcentaje_aplicado,
            "precio_final": round(precio_final, 2),
            "stock": v.stock_actual,
            "imagen_url": getattr(v, "imagen_url", "") or ""
        })

    return {
        "status": "success",
        "id": prod.id,
        "nombre": prod.nombre,
        "categoria": prod.categoria,
        "imagen_url": getattr(prod, "imagen_url", "") or "",
        "imagen_1": getattr(prod, "imagen_1", "") or "",
        "imagen_2": getattr(prod, "imagen_2", "") or "",
        "imagen_3": getattr(prod, "imagen_3", "") or "",
        "imagen_4": getattr(prod, "imagen_4", "") or "",
        "video_url": getattr(prod, "video_url", "") or "",
        "cartilla_url": getattr(prod, "cartilla_url", "") or "",
        "en_liquidacion": bool(getattr(prod, "en_liquidacion", False)),
        "es_nuevo": bool(getattr(prod, "es_nuevo", False)),
        "en_oferta": bool(getattr(prod, "en_oferta", False)) or (porcentaje_festivo > 0),
        "descuento_oferta": porcentaje_festivo if porcentaje_festivo > 0 else float(getattr(prod, "descuento_oferta", 0.0) or 0.0),
        "variantes": variantes_data
    }


@router.get("/api/web/categorias")
@router.get("/web/categorias")
def listar_categorias_publicas(db: Session = Depends(get_db)):
    try:
        categorias_db = db.query(Categoria).all()
        resultado = []
        for cat in categorias_db:
            img_clean = getattr(cat, "imagen_url", "") or ""
            resultado.append({
                "nombre": getattr(cat, "nombre", getattr(cat, "categoria", "")),
                "imagen_url": img_clean
            })
        return resultado
    except Exception:
        return []


# --- AUTENTICACIÓN Y GESTIÓN DE CLIENTES UNIFICADA ---

@router.post("/api/web/auth/login")
def login_cliente(datos: LoginSchema, db: Session = Depends(get_db)):
    correo = datos.correo.lower().strip()
    cliente = db.query(Cliente).filter(Cliente.correo == correo).first()

    if not cliente:
        raise HTTPException(status_code=400, detail="Correo no registrado en el sistema.")

    password_hash = generar_hash_sha256(datos.password)
    if cliente.password != password_hash:
        raise HTTPException(status_code=400, detail="Contraseña incorrecta.")

    return {
        "status": "success",
        "mensaje": "Inicio de sesión exitoso",
        "cliente": {
            "id": cliente.id,
            "nombre": cliente.nombre,
            "correo": cliente.correo
        }
    }


@router.post("/api/web/auth/configurar-password")
def configurar_password_inicial(datos: SetPasswordSchema, db: Session = Depends(get_db)):
    if datos.password != datos.password_confirm:
        raise HTTPException(status_code=400, detail="Las contraseñas no coinciden.")

    correo = datos.correo.lower().strip()
    cliente = db.query(Cliente).filter(Cliente.correo == correo).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    cliente.password = generar_hash_sha256(datos.password)
    cliente.cliente_web = True
    db.commit()

    return {
        "status": "success",
        "mensaje": "Contraseña configurada exitosamente. Ya puede iniciar sesión."
    }


@router.post("/api/web/auth/registro")
def registrar_cliente_web(
    nombre: str = Form(...),
    correo: str = Form(...),
    password: str = Form(...),
    telefono: Optional[str] = Form(None),
    direccion: Optional[str] = Form(None),
    ruc_cedula: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    correo_limpio = correo.lower().strip()

    query_filtro = (Cliente.correo == correo_limpio)
    if ruc_cedula:
        query_filtro = (query_filtro) | (Cliente.ruc_cedula == ruc_cedula)

    existente = db.query(Cliente).filter(query_filtro).first()

    if existente:
        existente.nombre = nombre
        existente.correo = correo_limpio
        existente.password = generar_hash_sha256(password)
        existente.telefono = telefono or existente.telefono
        existente.direccion = direccion or existente.direccion
        if ruc_cedula:
            existente.ruc_cedula = ruc_cedula
        existente.cliente_web = True
        db.commit()
        db.refresh(existente)
        return {
            "status": "success",
            "mensaje": "¡Cuenta activada y registrada exitosamente!",
            "cliente": {"id": existente.id, "nombre": existente.nombre, "correo": existente.correo}
        }

    nuevo_cliente = Cliente(
        ruc_cedula=ruc_cedula or correo_limpio[:20],
        nombre=nombre,
        correo=correo_limpio,
        password=generar_hash_sha256(password),
        telefono=telefono,
        direccion=direccion,
        cliente_web=True
    )
    db.add(nuevo_cliente)
    db.commit()
    db.refresh(nuevo_cliente)

    return {
        "status": "success",
        "mensaje": "¡Registro exitoso!",
        "cliente": {"id": nuevo_cliente.id, "nombre": nuevo_cliente.nombre, "correo": nuevo_cliente.correo}
    }


@router.get("/api/web/cliente/buscar/{ruccedula}")
def buscar_cliente_por_ruc(ruccedula: str, db: Session = Depends(get_db)):
    """Busca un cliente por su RUC o Cédula para autocompletar el formulario de pago."""
    cliente = db.query(Cliente).filter(Cliente.ruc_cedula == ruccedula).first()

    if not cliente:
        return {"encontrado": False}

    return {
        "encontrado": True,
        "nombre": getattr(cliente, "nombre", ""),
        "telefono": getattr(cliente, "telefono", ""),
        "correo": getattr(cliente, "correo", ""),
        "provincia": getattr(cliente, "provincia", ""),
        "ciudad": getattr(cliente, "ciudad", ""),
        "direccion": getattr(cliente, "direccion", ""),
        "referencia": getattr(cliente, "referencia", "")
    }


# ==============================================================================
# FUNCIÓN AUXILIAR COMÚN PARA PROCESAR PEDIDOS (CON VALIDACIÓN ESTRICTA)
# ==============================================================================

async def _procesar_checkout_comun(
    nombre: str,
    telefono: str,
    correo: Optional[str],
    ruc_cedula: str,
    razon_social: str,
    provincia: str,
    ciudad: str,
    direccion: str,
    referencia: Optional[str],
    items: str,
    comprobante: Optional[UploadFile],
    tipo_venta: str,
    metodo_pago: str,
    abono_inicial: float,
    accept_lopdp: Optional[bool],
    db: Session
):
    if not accept_lopdp:
        raise HTTPException(
            status_code=400,
            detail="Debe aceptar los Términos y la Ley de Protección de Datos Personales (LOPDP) para procesar el pedido."
        )

    if not ruc_cedula or not ruc_cedula.strip():
        raise HTTPException(status_code=400, detail="El RUC o Cédula es obligatorio.")
    if not razon_social or not razon_social.strip():
        raise HTTPException(status_code=400, detail="El Nombre o Razón Social es obligatorio.")
    if not telefono or not telefono.strip():
        raise HTTPException(status_code=400, detail="El número de teléfono es obligatorio.")
    if not direccion or not direccion.strip():
        raise HTTPException(status_code=400, detail="La dirección de entrega es obligatoria.")
    if not correo or not correo.strip() or "@" not in correo:
        raise HTTPException(status_code=400, detail="Debe ingresar un correo electrónico válido.")

    correo_limpio = correo.lower().strip()

    cliente_db = db.query(Cliente).filter(Cliente.correo == correo_limpio).first()
    if not cliente_db and ruc_cedula:
        cliente_db = db.query(Cliente).filter(Cliente.ruc_cedula == ruc_cedula).first()

    password_temporal = None
    if cliente_db:
        cliente_db.nombre = razon_social
        cliente_db.telefono = telefono
        cliente_db.direccion = direccion
        cliente_db.ciudad = ciudad
        cliente_db.cliente_web = True
        cliente_db.correo = correo_limpio

        if not cliente_db.password:
            password_temporal = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(8))
            cliente_db.password = generar_hash_sha256(password_temporal)
        db.commit()
    else:
        password_temporal = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(8))
        password_hash_temp = generar_hash_sha256(password_temporal)

        cliente_db = Cliente(
            ruc_cedula=ruc_cedula,
            nombre=razon_social,
            correo=correo_limpio,
            password=password_hash_temp,
            telefono=telefono,
            direccion=direccion,
            ciudad=ciudad,
            cliente_web=True
        )
        db.add(cliente_db)
        db.commit()
        db.refresh(cliente_db)

    try:
        lista_items = json.loads(items) if items else []
    except Exception:
        raise HTTPException(status_code=400, detail="El formato de los ítems del carrito es inválido.")

    if not lista_items:
        raise HTTPException(status_code=400, detail="El carrito está vacío.")

    campana_festiva = obtener_campana_festiva_activa(db)
    porcentaje_festivo = float(campana_festiva.get("porcentaje", 0.0)) if campana_festiva else 0.0

    total_pedido = 0.0
    items_validados = []
    for item in lista_items:
        sku_p = item.get("sku") or item.get("codigo") or item.get("name") or "ITEM-WEB"
        cant_p = int(item.get("cantidad", 1))

        variante_db = db.query(VarianteProducto).filter(VarianteProducto.sku == sku_p).first()
        if variante_db:
            precio_base = float(variante_db.precio)
            desc_var = float(getattr(variante_db, "descuento_porcentaje", 0.0) or 0.0)
            prod_db = variante_db.producto
            en_oferta_prod = bool(getattr(prod_db, "en_oferta", False))
            desc_oferta_prod = float(getattr(prod_db, "descuento_oferta", 0.0) or 0.0)

            if porcentaje_festivo > 0:
                p_aplicado = porcentaje_festivo
            else:
                p_aplicado = desc_var if desc_var > 0 else (desc_oferta_prod if en_oferta_prod else 0.0)

            prec_p = precio_base * (1 - (p_aplicado / 100.0)) if p_aplicado > 0 else precio_base
        else:
            prec_p = float(item.get("precio", 0))

        subtotal_item = cant_p * prec_p
        total_pedido += subtotal_item

        item_copia = dict(item)
        item_copia["precio"] = round(prec_p, 2)
        item_copia["sku"] = sku_p
        items_validados.append(item_copia)

    file_url = ""
    comprobante_bytes = None
    comprobante_nombre = None

    if comprobante and comprobante.filename:
        try:
            comprobante_bytes = await comprobante.read()
            comprobante_nombre = comprobante.filename

            file_url = await subir_archivo_a_nube(comprobante, folder=f"{_carpeta_base_r2}/comprobantes")
            await comprobante.seek(0)
        except Exception as e:
            print(f"⚠️ Advertencia al subir comprobante a R2: {e}")
            file_url = comprobante_nombre if comprobante_nombre else "comprobante_adjunto"

    es_acumulativo = (metodo_pago == "Plan Acumulativo")
    saldo_pendiente = 0.0
    estado_acumulativo = "COMPLETADO"

    if es_acumulativo:
        saldo_pendiente = total_pedido - abono_inicial
        if saldo_pendiente < 0:
            raise HTTPException(status_code=400, detail="El abono inicial no puede superar el total de la orden.")
        estado_acumulativo = "EN_PROCESO" if saldo_pendiente > 0 else "COMPLETADO"

    fecha_local = datetime.now(_obtener_tz()).date()
    prefijo_ym = fecha_local.strftime("%y%m")

    facturas_mes_count = db.query(Factura).filter(Factura.numero_factura.like(f"{prefijo_ym}%")).count()
    siguiente_consecutivo = facturas_mes_count + 1
    num_factura_str = f"{prefijo_ym}{siguiente_consecutivo:03d}"

    tipo_factura_str = f"VENTA WEB {tipo_venta.upper()}"

    nueva_factura = Factura(
        tipo_factura=tipo_factura_str,
        numero_factura=num_factura_str,
        fecha_factura=fecha_local,
        entidad_ruc=ruc_cedula,
        entidad_nombre=razon_social,
        total_factura=total_pedido,
        cliente_id=cliente_db.id,
        provincia=provincia,
        ciudad=ciudad,
        direccion_entrega=direccion,
        referencia_direccion=referencia,
        estado_despacho="POR APROBAR",
        url_pagofactura=file_url,
        es_plan_acumulativo=es_acumulativo,
        saldo_pendiente=saldo_pendiente,
        estado_acumulativo=estado_acumulativo
    )
    db.add(nueva_factura)
    db.commit()
    db.refresh(nueva_factura)

    monto_pago = abono_inicial if es_acumulativo else total_pedido
    if monto_pago > 0:
        pago = Pago(
            factura_id=nueva_factura.id,
            metodo_pago=metodo_pago,
            codigo_transferencia=file_url if metodo_pago == "Transferencia" else None,
            monto=monto_pago
        )
        db.add(pago)

    if es_acumulativo and abono_inicial > 0:
        nuevo_abono = AbonoPlanAcumulativo(
            factura_id=nueva_factura.id,
            monto=abono_inicial,
            comprobante_url=file_url,
            referencia_bancaria="",
            observacion="Abono inicial registrado desde la Tienda Web"
        )
        db.add(nuevo_abono)

    for item in items_validados:
        sku_p = item.get("sku")
        cant_p = int(item.get("cantidad", 1))
        prec_p = float(item.get("precio", 0))
        subtotal_p = cant_p * prec_p

        nuevo_mov = MovimientoInventario(
            sku=sku_p,
            tipo_movimiento="VENTA",
            cantidad=-cant_p,
            referencia_factura=num_factura_str,
            valor_neto=subtotal_p,
            entidad_asociada=razon_social,
            fecha_hora=fecha_local
        )
        db.add(nuevo_mov)

    db.commit()

    return {
        "cliente_db": cliente_db,
        "lista_items": items_validados,
        "total_pedido": total_pedido,
        "num_factura_str": num_factura_str,
        "password_temporal": password_temporal,
        "comprobante_bytes": comprobante_bytes,
        "comprobante_nombre": comprobante_nombre
    }


@router.get("/api/web/pedidos/ultimo-reciente")
def obtener_ultimo_pedido_reciente(db: Session = Depends(get_db)):
    """Devuelve el ID y el total del último pedido registrado para la alerta en vivo."""
    try:
        ultimo = db.query(Factura).order_by(Factura.id.desc()).first()
        if not ultimo:
            return {"id": 0, "numero_factura": "0000", "total": 0.0, "cliente": "Ninguno"}
        return {
            "id": ultimo.id,
            "numero_factura": ultimo.numero_factura,
            "total": float(ultimo.total_factura or 0.0),
            "cliente": ultimo.entidad_nombre or "Cliente Web"
        }
    except Exception:
        return {"id": 0, "numero_factura": "0000", "total": 0.0, "cliente": "Error"}


# ==============================================================================
# ENDPOINTS DE CHECKOUT (WHATSAPP Y CORREO)
# ==============================================================================

@router.post("/api/web/auth/checkout-whatsapp")
async def checkout_whatsapp(
    nombre: str = Form(...),
    telefono: str = Form(...),
    correo: str = Form(...),
    ruc_cedula: str = Form(...),
    razon_social: str = Form(...),
    provincia: str = Form(...),
    ciudad: str = Form(...),
    direccion: str = Form(...),
    referencia: Optional[str] = Form(None),
    items: str = Form(...),
    metodo_pago: Optional[str] = Form("Transferencia"),
    abono_inicial: Optional[float] = Form(0.0),
    accept_lopdp: bool = Form(...),
    comprobante: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    try:
        res = await _procesar_checkout_comun(
            nombre, telefono, correo, ruc_cedula, razon_social,
            provincia, ciudad, direccion, referencia, items, comprobante, "WHATSAPP",
            metodo_pago, abono_inicial, accept_lopdp, db
        )

        nombre_marca = NOMBRE_EMPRESA or "nuestra tienda"
        detalle_texto = ""
        for idx, item in enumerate(res["lista_items"], 1):
            p_precio = float(item.get("precio", 0))
            p_cant = int(item.get("cantidad", 1))
            subtotal = p_precio * p_cant
            detalle_texto += f"{idx}. *{item.get('nombre', 'Ítem')}*\n   - Talla: {item.get('talla', 'N/D')} | Color: {item.get('color', 'N/D')}\n   - SKU: {item.get('sku', 'N/D')}\n   - Cantidad: {p_cant} x ${p_precio:.2f} = ${subtotal:.2f}\n\n"

        mensaje_plano = f"¡Hola {nombre_marca}! 👋 Acabo de realizar un pedido y transferencia:\n\n*Factura:* #{res['num_factura_str']}\n*Cliente:* {nombre}\n*RUC/Cédula:* {ruc_cedula}\n*Destino:* {provincia}, {ciudad} - {direccion}\n\n{detalle_texto}💰 *Total Pagado:* ${res['total_pedido']:.2f}\n\n"

        if res["password_temporal"]:
            mensaje_plano += f"🔐 *Acceso Web Temporal:*\n- Usuario: {res['cliente_db'].correo}\n- Clave Temporal: *{res['password_temporal']}*\n*(Por seguridad se te pedirá cambiarla al iniciar sesión)*\n\n"

        mensaje_plano += "Adjunto mi comprobante para la verificación."

        phone_clean = str(TELEFONO_WHATSAPP).replace("+", "").replace(" ", "").strip()
        mensaje_encoded = urllib.parse.quote(mensaje_plano)
        whatsapp_url = f"https://wa.me/{phone_clean}?text={mensaje_encoded}"

        return {
            "status": "success",
            "whatsapp_url": whatsapp_url,
            "mensaje": "Pedido registrado correctamente."
        }

    except Exception as db_err:
        if isinstance(db_err, HTTPException):
            raise db_err
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error en servidor/BD: {str(db_err)}")


@router.post("/api/web/auth/checkout-correo")
async def checkout_correo(
    background_tasks: BackgroundTasks,
    nombre: str = Form(...),
    telefono: str = Form(...),
    correo: str = Form(...),
    ruc_cedula: str = Form(...),
    razon_social: str = Form(...),
    provincia: str = Form(...),
    ciudad: str = Form(...),
    direccion: str = Form(...),
    referencia: Optional[str] = Form(None),
    codigo_sucursal: Optional[str] = Form("principal"),
    items: str = Form(...),
    metodo_pago: Optional[str] = Form("Transferencia"),
    abono_inicial: Optional[float] = Form(0.0),
    accept_lopdp: bool = Form(...),
    comprobante: Optional[UploadFile] = File(None),
    db: Session = Depends(get_db)
):
    try:
        res = await _procesar_checkout_comun(
            nombre, telefono, correo, ruc_cedula, razon_social,
            provincia, ciudad, direccion, referencia, items, comprobante, "CORREO",
            metodo_pago, abono_inicial, accept_lopdp, db
        )

        datos_pedido = {
            "num_factura": res["num_factura_str"],
            "razon_social": razon_social,
            "ruc_cedula": ruc_cedula,
            "telefono": telefono,
            "ciudad": ciudad,
            "provincia": provincia,
            "direccion": direccion,
            "total": res["total_pedido"]
        }

        if os.getenv("BREVO_VENTAS_API_KEY"):
            background_tasks.add_task(
                enviar_correo_nueva_venta,
                datos_pedido=datos_pedido,
                comprobante_bytes=res["comprobante_bytes"],
                comprobante_nombre=res["comprobante_nombre"]
            )
        else:
            print("⚠️ Advertencia: BREVO_VENTAS_API_KEY no está definida en las variables de entorno.")

        return {
            "status": "success",
            "mensaje": "Pedido registrado y notificación enviada al equipo de ventas."
        }

    except Exception as db_err:
        if isinstance(db_err, HTTPException):
            raise db_err
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error en servidor/BD: {str(db_err)}")


@router.get("/api/web/auth/pedidos/{cliente_id}")
def obtener_pedidos_cliente(cliente_id: int, db: Session = Depends(get_db)):
    facturas = db.query(Factura).filter(Factura.cliente_id == cliente_id).all()
    resultado = []
    for f in facturas:
        resultado.append({
            "id": f.id,
            "numero_factura": f.numero_factura,
            "fecha": str(f.fecha_factura),
            "total": f.total_factura,
            "estado_despacho": f.estado_despacho,
            "courier": f.courier_nombre or "Pendiente",
            "numero_guia": f.numero_guia or "Por emitir"
        })
    return resultado
