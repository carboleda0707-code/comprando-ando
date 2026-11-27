import json
import os
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from config import (
    CORREO_EMPRESA,
    DIRECCION_EMPRESA,
    FACEBOOK_URL,
    INSTAGRAM_URL,
    NOMBRE_EMPRESA,
    TELEFONO_WHATSAPP,
    TIKTOK_URL,
    WHATSAPP_LINK,
)
from database import Categoria, Cliente, Factura, Producto, get_db

router = APIRouter()

TIMEZONE_NAME = (os.getenv("TIMEZONE") or "America/Guayaquil").strip()


def _obtener_tz() -> ZoneInfo:
    try:
        return ZoneInfo(TIMEZONE_NAME)
    except Exception:
        return ZoneInfo("UTC")


def _parsear_fecha_local(fecha_str: str, tz_local: ZoneInfo) -> datetime:
    dt = datetime.fromisoformat(fecha_str)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz_local)
    return dt.astimezone(tz_local)


class WebConfigModel(BaseModel):
    seccion: str
    contenido: dict


# ==============================================================================
# GESTIÓN DE CAMPAÑA FESTIVA WEB
# ==============================================================================

def obtener_campana_festiva_activa(db: Session) -> Optional[dict]:
    """Verifica si existe una campaña festiva web activa y dentro del rango de fecha/hora actual."""
    try:
        row = db.execute(
            text("SELECT contenido FROM configuracion_web WHERE seccion = 'campana_festiva';")
        ).fetchone()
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
            inicio = _parsear_fecha_local(inicio_str, tz_local)
            fin = _parsear_fecha_local(fin_str, tz_local)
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
        db.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS configuracion_web (
                    id SERIAL PRIMARY KEY,
                    seccion VARCHAR(50) UNIQUE NOT NULL,
                    contenido JSONB NOT NULL,
                    actualizado_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
        )
        db.commit()

        nombre_marca = NOMBRE_EMPRESA or "Nuestra Tienda"

        default_data = [
            (
                "sec05",
                json.dumps(
                    {
                        "slide1": {
                            "tag": "Nueva Colección",
                            "titulo": "Calidad y Estilo en Cada Detalle",
                            "descripcion": "Descubre nuestra selección destacada con disponibilidad inmediata.",
                            "btn_texto": "Ver Colección →",
                            "imagen": "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=1200&q=80",
                        },
                        "slide2": {
                            "tag": "Línea Especializada",
                            "titulo": "Diseño Pensado para Tu Día a Día",
                            "descripcion": "Modelos seleccionados con acabados de alta durabilidad y confort.",
                            "btn_texto": "Explorar Modelos →",
                            "imagen": "https://images.unsplash.com/photo-1524504388940-b1c1722653e1?auto=format&fit=crop&w=1200&q=80",
                        },
                        "slide3": {
                            "tag": "Destacados",
                            "titulo": "Ajuste y Definición Superior",
                            "descripcion": "Opciones ideales para complementar tu estilo con comodidad.",
                            "btn_texto": "Ver Destacados →",
                            "imagen": "https://images.unsplash.com/photo-1509631179647-0177331693ae?auto=format&fit=crop&w=1200&q=80",
                        },
                        "slide4": {
                            "tag": "Envíos Seguros",
                            "titulo": "Envíos a Todo el País",
                            "descripcion": "Atención directa y seguimiento de tu orden hasta la puerta de tu hogar.",
                            "btn_texto": "Comprar Ahora →",
                            "imagen": "https://images.unsplash.com/photo-1534528741775-53994a69daeb?auto=format&fit=crop&w=1200&q=80",
                        },
                    }
                ),
            ),
            (
                "sec1",
                json.dumps(
                    {
                        "titulo": "HISTORIA",
                        "subtitulo": nombre_marca,
                        "parrafo1": f"{nombre_marca} nació con el compromiso de ofrecer productos confiables y una atención cercana a cada cliente.",
                        "parrafo2": "Con el tiempo ampliamos nuestro catálogo y procesos para atender ventas al por mayor y al por menor con trazabilidad.",
                        "parrafo3": f"En {nombre_marca} priorizamos la calidad, el cumplimiento y la confianza en cada entrega.",
                        "multimedia": "banner_historia.jpg",
                    }
                ),
            ),
            (
                "sec2",
                json.dumps(
                    {
                        "tiktok_url": "https://tiktok.com",
                    }
                ),
            ),
            (
                "sec3",
                json.dumps(
                    {
                        "card1": {
                            "tag": "PUBLICIDAD 1",
                            "titulo": "Colección Principal",
                            "descripcion": "Modelos destacados para uso diario.",
                            "link_texto": "Ver Colección →",
                            "multimedia": "publi_1.jpg",
                        },
                        "card2": {
                            "tag": "PUBLICIDAD 2",
                            "titulo": "Confort y Durabilidad",
                            "descripcion": "Diseñados para brindar el mejor rendimiento.",
                            "link_texto": "Ver Modelos →",
                            "multimedia": "publi_2.jpg",
                        },
                        "card3": {
                            "tag": "PUBLICIDAD 3",
                            "titulo": "Ofertas y Novedades",
                            "descripcion": "Aprovecha nuestras referencias seleccionadas.",
                            "link_texto": "Descubrir →",
                            "multimedia": "publi_3.jpg",
                        },
                    }
                ),
            ),
        ]

        for seccion, contenido in default_data:
            db.execute(
                text(
                    """
                    INSERT INTO configuracion_web (seccion, contenido)
                    VALUES (:seccion, CAST(:contenido AS jsonb))
                    ON CONFLICT (seccion) DO NOTHING;
                    """
                ),
                {"seccion": seccion, "contenido": contenido},
            )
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
        db.execute(
            text(
                """
                INSERT INTO configuracion_web (seccion, contenido, actualizado_at)
                VALUES (:seccion, CAST(:contenido AS jsonb), NOW())
                ON CONFLICT (seccion)
                DO UPDATE SET
                    contenido = EXCLUDED.contenido,
                    actualizado_at = NOW();
                """
            ),
            {"seccion": config.seccion, "contenido": json.dumps(config.contenido)},
        )
        db.commit()
        return {
            "status": "success",
            "message": f"Sección '{config.seccion}' actualizada exitosamente en PostgreSQL.",
        }
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al actualizar la sección: {str(e)}")


# ==============================================================================
# ENDPOINTS PÚBLICOS DE CONFIG, INVENTARIO Y CONSULTAS WEB
# ==============================================================================

@router.get("/config/empresa")
def obtener_info_empresa():
    r2_url = (os.getenv("R2_PUBLIC_URL") or os.getenv("CLOUDFLARE_R2_PUBLIC_URL") or "").strip()
    return {
        "nombre": NOMBRE_EMPRESA,
        "r2_public_url": r2_url,
        "telefono_whatsapp": TELEFONO_WHATSAPP,
        "correo": CORREO_EMPRESA,
        "direccion": DIRECCION_EMPRESA,
        "redes": {
            "instagram": INSTAGRAM_URL,
            "facebook": FACEBOOK_URL,
            "tiktok": TIKTOK_URL,
            "whatsapp": WHATSAPP_LINK,
        },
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
        variantes = [
            v
            for v in prod.variantes
            if (getattr(v, "stock_actual", 0) or getattr(v, "stock", 0)) >= 0
        ]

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
                    "descuento_oferta": (
                        porcentaje_festivo
                        if porcentaje_festivo > 0
                        else float(getattr(prod, "descuento_oferta", 0.0) or 0.0)
                    ),
                    "variantes": [],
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

                precio_final = (
                    precio_original * (1 - (porcentaje_aplicado / 100.0))
                    if porcentaje_aplicado > 0
                    else precio_original
                )

                sku_v = getattr(v, "sku", f"SKU-{getattr(v, 'id', prod.id)}")
                talla_v = str(getattr(v, "talla", "")).strip().upper()
                color_v = str(getattr(v, "color", "")).strip().upper()

                existentes_skus = [var["sku"] for var in productos_agrupados[nombre_base]["variantes"]]
                if sku_v not in existentes_skus:
                    productos_agrupados[nombre_base]["variantes"].append(
                        {
                            "id": getattr(v, "id", prod.id),
                            "sku": sku_v,
                            "talla": talla_v if talla_v else "ÚNICA",
                            "color": color_v if color_v else "ÚNICO",
                            "precio": precio_original,
                            "descuento_porcentaje": porcentaje_aplicado,
                            "precio_final": round(precio_final, 2),
                            "stock": stock_val,
                            "imagen_url": getattr(v, "imagen_url", "") or getattr(prod, "imagen_url", "") or "",
                        }
                    )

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

        precio_final = (
            precio_original * (1 - (porcentaje_aplicado / 100.0))
            if porcentaje_aplicado > 0
            else precio_original
        )

        variantes_data.append(
            {
                "id": v.id,
                "sku": v.sku,
                "talla": v.talla,
                "color": v.color,
                "precio": precio_original,
                "descuento_porcentaje": porcentaje_aplicado,
                "precio_final": round(precio_final, 2),
                "stock": v.stock_actual,
                "imagen_url": getattr(v, "imagen_url", "") or "",
            }
        )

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
        "descuento_oferta": (
            porcentaje_festivo
            if porcentaje_festivo > 0
            else float(getattr(prod, "descuento_oferta", 0.0) or 0.0)
        ),
        "variantes": variantes_data,
    }


@router.get("/api/web/categorias")
@router.get("/web/categorias")
def listar_categorias_publicas(db: Session = Depends(get_db)):
    try:
        categorias_db = db.query(Categoria).all()
        resultado = []
        for cat in categorias_db:
            img_clean = getattr(cat, "imagen_url", "") or ""
            resultado.append(
                {
                    "nombre": getattr(cat, "nombre", getattr(cat, "categoria", "")),
                    "imagen_url": img_clean,
                }
            )
        return resultado
    except Exception:
        return []


@router.get("/api/web/cliente/buscar/{ruccedula}")
def buscar_cliente_por_ruc(ruccedula: str, db: Session = Depends(get_db)):
    """Busca un cliente por su RUC o Cédula para autocompletar el formulario de pago."""
    cliente = db.query(Cliente).filter(Cliente.ruc_cedula == ruccedula.strip()).first()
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
        "referencia": getattr(cliente, "referencia", ""),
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
            "cliente": ultimo.entidad_nombre or "Cliente Web",
        }
    except Exception:
        return {"id": 0, "numero_factura": "0000", "total": 0.0, "cliente": "Error"}
