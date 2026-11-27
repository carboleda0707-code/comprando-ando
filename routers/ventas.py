import os
from datetime import datetime
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import (
    AbonoPlanAcumulativo,
    Cliente,
    Factura,
    MovimientoInventario,
    Pago,
    VarianteProducto,
    get_db,
)
from utils.email_sender import enviar_correo_orden_rechazada, enviar_correo_pago_aprobado

router = APIRouter(tags=["Ventas y Clientes"])

TZ_ECUADOR = ZoneInfo("America/Guayaquil")


def _mayorista_activo_y_valido(cliente: Optional[Cliente]) -> bool:
    if not cliente:
        return False
    estatus = (getattr(cliente, "estatus_mayorista", None) or "PENDIENTE").strip().upper()
    codigo = (getattr(cliente, "codigo_mayorista", None) or "").strip()
    return estatus == "ACTIVO" and bool(codigo)


def _descuento_mayorista_cliente(cliente: Optional[Cliente]) -> float:
    if not _mayorista_activo_y_valido(cliente):
        return 0.0
    return max(0.0, min(90.0, float(cliente.descuento_porcentaje or 0.0)))


def _descuento_promocion_producto(producto, variante) -> float:
    if not producto or not bool(producto.en_oferta or producto.en_liquidacion):
        return 0.0
    tipo_desc = getattr(producto, "tipo_descuento", "GENERAL") or "GENERAL"
    desc_general = max(0.0, min(90.0, float(getattr(producto, "descuento_oferta", 0.0) or 0.0)))
    desc_individual = max(0.0, min(90.0, float(getattr(variante, "descuento_porcentaje", 0.0) or 0.0)))
    if tipo_desc == "GENERAL" and desc_general > 0:
        return desc_general
    return desc_individual


def _serializar_cliente_venta(cliente: Cliente) -> dict:
    habilitado = _mayorista_activo_y_valido(cliente)
    return {
        "id": cliente.id,
        "ruc_cedula": cliente.ruc_cedula,
        "nombre": cliente.nombre,
        "ciudad": cliente.ciudad or "",
        "telefono": cliente.telefono or "",
        "correo": cliente.correo or "",
        "direccion": cliente.direccion or "",
        "tipo_precio": "MAYORISTA" if habilitado else "REGULAR",
        "estatus_mayorista": (getattr(cliente, "estatus_mayorista", None) or "PENDIENTE").strip().upper(),
        "codigo_mayorista": (getattr(cliente, "codigo_mayorista", None) or "").strip() if habilitado else None,
        "descuento_porcentaje": _descuento_mayorista_cliente(cliente),
    }


# --- ESQUEMAS PARA CLIENTES ---


class ClienteSchema(BaseModel):
    ruc_cedula: str
    nombre: str
    ciudad: Optional[str] = None
    telefono: Optional[str] = None
    correo: Optional[str] = None
    direccion: Optional[str] = None
    tipo_precio: Optional[str] = "REGULAR"
    descuento_porcentaje: Optional[float] = 0.0


# --- ESQUEMAS PARA VENTAS ---


class ItemVentaSchema(BaseModel):
    sku: str
    cantidad: int
    precio_unitario: Optional[float] = 0.0


class VentaFacturaSchema(BaseModel):
    numero_factura: str
    numero_autorizacion: Optional[str] = ""
    fecha_factura: str
    metodo_pago: str  # Incluye "Plan Acumulativo"
    codigo_transferencia: Optional[str] = ""
    url_pagofactura: Optional[str] = ""

    ruc_cliente: str
    nombre_cliente: str
    direccion_cliente: Optional[str] = ""
    telefono_cliente: Optional[str] = ""

    provincia: Optional[str] = "Guayas"
    ciudad: Optional[str] = "Guayaquil"
    direccion_entrega: Optional[str] = ""
    referencia_direccion: Optional[str] = ""
    courier_nombre: Optional[str] = "Servientrega"

    abono_inicial: Optional[float] = 0.0
    items: List[ItemVentaSchema]


class RechazarOrdenSchema(BaseModel):
    motivo: Optional[str] = "Comprobante incorrecto o no corresponde a la orden"


def _obtener_correo_cliente(db: Session, factura: Factura) -> str:
    if factura.cliente_id:
        cli = db.query(Cliente).filter(Cliente.id == factura.cliente_id).first()
        if cli and cli.correo:
            return cli.correo.strip()
    if factura.entidad_ruc:
        cli = db.query(Cliente).filter(Cliente.ruc_cedula == factura.entidad_ruc).first()
        if cli and cli.correo:
            return cli.correo.strip()
    return ""


# --- ENDPOINTS CRUD DE CLIENTES ---


@router.get("/clientes")
def obtener_clientes(db: Session = Depends(get_db)):
    clientes = db.query(Cliente).all()
    return [_serializar_cliente_venta(c) for c in clientes]


@router.post("/clientes")
def crear_cliente(data: ClienteSchema, db: Session = Depends(get_db)):
    existente = db.query(Cliente).filter(Cliente.ruc_cedula == data.ruc_cedula).first()
    if existente:
        raise HTTPException(status_code=400, detail="El RUC o Cédula ya se encuentra registrado.")

    nuevo_cliente = Cliente(
        ruc_cedula=data.ruc_cedula.strip(),
        nombre=data.nombre.strip(),
        ciudad=data.ciudad.strip().title() if data.ciudad else None,
        telefono=data.telefono.strip() if data.telefono else None,
        correo=data.correo.strip().lower() if data.correo else None,
        direccion=data.direccion.strip() if data.direccion else None,
        tipo_precio="REGULAR",
        descuento_porcentaje=0.0,
        estatus_mayorista="PENDIENTE",
        codigo_mayorista=None,
    )
    db.add(nuevo_cliente)
    db.commit()
    db.refresh(nuevo_cliente)
    return _serializar_cliente_venta(nuevo_cliente)


@router.put("/clientes/{cliente_id}")
def actualizar_cliente(cliente_id: int, data: ClienteSchema, db: Session = Depends(get_db)):
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    cliente.ruc_cedula = data.ruc_cedula.strip()
    cliente.nombre = data.nombre.strip()
    cliente.ciudad = data.ciudad.strip().title() if data.ciudad else None
    cliente.telefono = data.telefono.strip() if data.telefono else None
    cliente.correo = data.correo.strip().lower() if data.correo else None
    cliente.direccion = data.direccion.strip() if data.direccion else None

    if not _mayorista_activo_y_valido(cliente):
        cliente.tipo_precio = "REGULAR"
        cliente.descuento_porcentaje = 0.0

    db.commit()
    db.refresh(cliente)
    return {
        "status": "success",
        "mensaje": "Cliente actualizado correctamente.",
        "cliente_id": cliente.id,
        "cliente": _serializar_cliente_venta(cliente),
    }


@router.delete("/clientes/{cliente_id}")
def eliminar_cliente(cliente_id: int, db: Session = Depends(get_db)):
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    db.delete(cliente)
    db.commit()
    return {"status": "success", "mensaje": f"Cliente ID {cliente_id} eliminado correctamente."}


# --- ENDPOINTS DE REPORTE Y GESTIÓN DE VENTAS ---


@router.get("/ventas/reporte")
def obtener_reporte_ventas(db: Session = Depends(get_db)):
    facturas = (
        db.query(Factura)
        .filter(
            Factura.tipo_factura.in_(["VENTA", "VENTA WEB WHATSAPP", "VENTA WEB CORREO"]),
            Factura.estado_despacho != "RECHAZADO",
        )
        .all()
    )
    resultado = []
    for f in facturas:
        total_real = f.total_factura
        if not total_real or total_real == 0.0:
            total_real = sum(p.monto for p in f.pagos) if f.pagos else 0.0

        resultado.append({
            "id": f.id,
            "numero_factura": f.numero_factura,
            "fecha": str(f.fecha_factura),
            "ruc_cedula": f.entidad_ruc,
            "cliente": f.entidad_nombre,
            "total_factura": float(total_real),
            "provincia": f.provincia or "Guayas",
            "ciudad": f.ciudad or "Guayaquil",
            "direccion_entrega": f.direccion_entrega or "",
            "referencia_direccion": f.referencia_direccion or "",
            "courier": f.courier_nombre or "Servientrega",
            "numero_guia": f.numero_guia or "",
            "estado_despacho": f.estado_despacho or "PENDIENTE",
            "es_plan_acumulativo": bool(f.es_plan_acumulativo),
            "saldo_pendiente": float(f.saldo_pendiente or 0.0),
            "estado_acumulativo": f.estado_acumulativo or "COMPLETADO",
        })
    return resultado


@router.get("/ventas/por-aprobar")
def listar_ventas_por_aprobar(db: Session = Depends(get_db)):
    """Obtiene las ventas web en estado POR APROBAR junto con sus ítems y comprobante."""
    facturas = (
        db.query(Factura)
        .filter(
            Factura.tipo_factura.in_(["VENTA WEB WHATSAPP", "VENTA WEB CORREO"]),
            Factura.estado_despacho == "POR APROBAR",
        )
        .all()
    )

    resultado = []
    for f in facturas:
        items_orden = []

        detalles_items = getattr(f, "detalles", None) or getattr(f, "items", None) or []
        for item in detalles_items:
            items_orden.append({
                "sku": getattr(item, "sku", ""),
                "cantidad": int(getattr(item, "cantidad", 1) or 1),
                "precio_unitario": float(getattr(item, "precio_unitario", 0.0) or 0.0),
            })

        if not items_orden and f.numero_factura:
            movimientos = (
                db.query(MovimientoInventario)
                .filter(
                    (MovimientoInventario.referencia_factura.like(f"%{f.numero_factura}%"))
                    | (MovimientoInventario.referencia_factura.like(f"%Fact Venta: {f.numero_factura}%"))
                )
                .all()
            )

            for m in movimientos:
                cant = abs(int(m.cantidad or 1))
                neto_total = float(m.valor_neto or 0.0)
                p_unit = (neto_total / cant) if cant > 0 else neto_total
                items_orden.append({
                    "sku": m.sku or "N/D",
                    "cantidad": cant,
                    "precio_unitario": round(p_unit, 2),
                })

        resultado.append({
            "id": f.id,
            "numero_factura": f.numero_factura,
            "fecha": str(f.fecha_factura),
            "ruc_cedula": f.entidad_ruc,
            "cliente": f.entidad_nombre,
            "total_factura": float(f.total_factura or 0.0),
            "provincia": f.provincia or "Guayas",
            "ciudad": f.ciudad or "Guayaquil",
            "direccion_entrega": f.direccion_entrega or "",
            "referencia_direccion": f.referencia_direccion or "",
            "telefono": getattr(f, "telefono_cliente", "") or "",
            "comprobante_url": f.url_pagofactura or "",
            "items": items_orden,
        })
    return resultado


@router.get("/ventas/rechazadas")
def listar_ventas_rechazadas(db: Session = Depends(get_db)):
    """Obtiene el historial de órdenes web rechazadas para auditoría."""
    facturas = (
        db.query(Factura)
        .filter(Factura.estado_despacho == "RECHAZADO")
        .order_by(Factura.id.desc())
        .all()
    )

    resultado = []
    for f in facturas:
        ref_txt = str(f.referencia_direccion or "")
        motivo = "Sin motivo especificado"
        if "[RECHAZADA:" in ref_txt:
            parte = ref_txt.split("[RECHAZADA:", 1)[1]
            motivo = parte.split("]", 1)[0].strip()

        items_orden = []
        if f.numero_factura:
            movimientos = (
                db.query(MovimientoInventario)
                .filter(
                    MovimientoInventario.referencia_factura == f.numero_factura,
                    MovimientoInventario.tipo_movimiento == "VENTA",
                )
                .all()
            )
            for m in movimientos:
                cant = abs(int(m.cantidad or 1))
                neto_total = float(m.valor_neto or 0.0)
                p_unit = (neto_total / cant) if cant > 0 else neto_total
                items_orden.append({
                    "sku": m.sku or "N/D",
                    "cantidad": cant,
                    "precio_unitario": round(p_unit, 2),
                })

        resultado.append({
            "id": f.id,
            "numero_factura": f.numero_factura,
            "fecha": str(f.fecha_factura),
            "tipo_factura": f.tipo_factura or "VENTA WEB",
            "ruc_cedula": f.entidad_ruc,
            "cliente": f.entidad_nombre,
            "total_factura": float(f.total_factura or 0.0),
            "ciudad": f.ciudad or "",
            "provincia": f.provincia or "",
            "motivo_rechazo": motivo,
            "comprobante_url": f.url_pagofactura or "",
            "items": items_orden,
        })
    return resultado


@router.post("/ventas/{factura_id}/aprobar-pago")
def aprobar_pago_venta_web(factura_id: int, db: Session = Depends(get_db)):
    """Aprueba el pago de una venta web, pasa a PENDIENTE para despacho y notifica al cliente."""
    factura = db.query(Factura).filter(Factura.id == factura_id).first()
    if not factura:
        raise HTTPException(status_code=404, detail="Orden de venta no encontrada.")

    if factura.estado_despacho != "POR APROBAR":
        raise HTTPException(status_code=400, detail="La orden no se encuentra en estado 'POR APROBAR'.")

    factura.estado_despacho = "PENDIENTE"
    db.commit()
    db.refresh(factura)

    correo_cliente = _obtener_correo_cliente(db, factura)
    if correo_cliente:
        try:
            enviar_correo_pago_aprobado(
                correo_cliente=correo_cliente,
                nombre_cliente=factura.entidad_nombre or "Cliente",
                pedido_id=factura.numero_factura,
            )
        except Exception as err_mail:
            print(f"⚠️ Error al enviar correo de aprobación de orden #{factura.numero_factura}: {err_mail}")
    else:
        print(f"⚠️ Advertencia: La orden #{factura.numero_factura} no tiene un correo asociado para notificar.")

    return {
        "status": "success",
        "message": f"Orden Nº {factura.numero_factura} aprobada exitosamente y transferida a Logística.",
    }


@router.post("/ventas/{factura_id}/rechazar")
def rechazar_orden_venta_web(
    factura_id: int,
    data: Optional[RechazarOrdenSchema] = None,
    db: Session = Depends(get_db),
):
    """Rechaza una orden POR APROBAR, devuelve inventario, notifica al cliente y la oculta del listado."""
    try:
        factura = db.query(Factura).filter(Factura.id == factura_id).first()
        if not factura:
            raise HTTPException(status_code=404, detail="Orden de venta no encontrada.")

        if factura.estado_despacho != "POR APROBAR":
            raise HTTPException(
                status_code=400,
                detail=f"Solo se pueden rechazar órdenes en estado 'POR APROBAR' (actual: {factura.estado_despacho}).",
            )

        motivo_txt = (
            data.motivo if data and data.motivo else "Comprobante incorrecto o no corresponde a la orden"
        ).strip()
        factura.estado_despacho = "RECHAZADO"

        if motivo_txt:
            ref_actual = (factura.referencia_direccion or "").strip()
            nota_rechazo = f"[RECHAZADA: {motivo_txt}]"
            factura.referencia_direccion = f"{ref_actual} {nota_rechazo}".strip() if ref_actual else nota_rechazo

        if factura.numero_factura:
            movimientos_venta = (
                db.query(MovimientoInventario)
                .filter(
                    MovimientoInventario.referencia_factura == factura.numero_factura,
                    MovimientoInventario.tipo_movimiento == "VENTA",
                )
                .all()
            )

            fecha_ec = datetime.now(TZ_ECUADOR).date()
            for mov in movimientos_venta:
                cant_devolver = abs(int(mov.cantidad or 0))
                if cant_devolver > 0 and mov.sku:
                    variante = db.query(VarianteProducto).filter(VarianteProducto.sku == mov.sku).first()
                    if variante:
                        variante.stock_actual = int(variante.stock_actual or 0) + cant_devolver

                    db.add(
                        MovimientoInventario(
                            sku=mov.sku,
                            tipo_movimiento="DEVOLUCION_RECHAZO",
                            cantidad=cant_devolver,
                            referencia_factura=f"RECHAZO-{factura.numero_factura}",
                            valor_neto=0.0,
                            entidad_asociada=factura.entidad_nombre or "Orden Rechazada",
                            fecha_hora=fecha_ec,
                        )
                    )

        db.commit()
        db.refresh(factura)

        correo_cliente = _obtener_correo_cliente(db, factura)
        if correo_cliente:
            try:
                enviar_correo_orden_rechazada(
                    correo_cliente=correo_cliente,
                    nombre_cliente=factura.entidad_nombre or "Cliente",
                    pedido_id=factura.numero_factura,
                    motivo=motivo_txt,
                )
            except Exception as err_mail:
                print(f"⚠️ Error al enviar correo de rechazo de orden #{factura.numero_factura}: {err_mail}")
        else:
            print(f"⚠️ Advertencia: La orden #{factura.numero_factura} no tiene un correo asociado para notificar rechazo.")

        return {
            "status": "success",
            "message": f"Orden Nº {factura.numero_factura} rechazada y retirada del listado.",
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al rechazar la orden: {str(e)}")


# --- ENDPOINT REGISTRO DE VENTA MANUAL ---


@router.post("/ventas-factura")
def registrar_venta(venta: VentaFacturaSchema, db: Session = Depends(get_db)):
    try:
        existe = (
            db.query(Factura)
            .filter(
                Factura.numero_factura == venta.numero_factura,
                Factura.tipo_factura == "VENTA",
            )
            .first()
        )
        if existe:
            raise HTTPException(
                status_code=400,
                detail=f"La factura de venta Nº {venta.numero_factura} ya se encuentra registrada en el sistema.",
            )

        cliente = db.query(Cliente).filter(Cliente.ruc_cedula == venta.ruc_cliente).first()
        if not cliente:
            cliente = Cliente(
                ruc_cedula=venta.ruc_cliente.strip(),
                nombre=venta.nombre_cliente.strip(),
                direccion=venta.direccion_cliente or "",
                telefono=venta.telefono_cliente or "",
                ciudad=venta.ciudad or "Guayaquil",
                tipo_precio="REGULAR",
                descuento_porcentaje=0.0,
                estatus_mayorista="PENDIENTE",
                codigo_mayorista=None,
            )
            db.add(cliente)
            db.commit()
            db.refresh(cliente)
        elif venta.direccion_cliente and not cliente.direccion:
            cliente.direccion = venta.direccion_cliente
            db.commit()

        desc_mayorista = _descuento_mayorista_cliente(cliente)

        items_procesados = []
        for item in venta.items:
            variante = db.query(VarianteProducto).filter(VarianteProducto.sku == item.sku).first()
            if not variante:
                raise HTTPException(status_code=404, detail=f"SKU {item.sku} no existe.")
            if variante.stock_actual < item.cantidad:
                raise HTTPException(status_code=400, detail=f"Stock insuficiente para {item.sku}.")

            producto = variante.producto
            precio_base = float(variante.precio or 0.0)
            desc_promo = _descuento_promocion_producto(producto, variante)

            # Regla de no acumulación: se aplica el mayor beneficio entre promoción o mayorista
            descuento_final = max(desc_mayorista, desc_promo)
            if descuento_final > 0:
                precio_final_unitario = round(max(0.0, precio_base * (1 - (descuento_final / 100))), 2)
            elif float(item.precio_unitario or 0.0) > 0:
                precio_final_unitario = round(min(precio_base, float(item.precio_unitario)), 2)
            else:
                precio_final_unitario = round(precio_base, 2)

            items_procesados.append({
                "variante": variante,
                "cantidad": item.cantidad,
                "precio_unitario": precio_final_unitario,
            })

        total_calculado = round(sum(it["cantidad"] * it["precio_unitario"] for it in items_procesados), 2)

        es_acumulativo = venta.metodo_pago == "Plan Acumulativo"
        saldo_pendiente = 0.0
        estado_acumulativo = "COMPLETADO"

        if es_acumulativo:
            abono = float(venta.abono_inicial or 0.0)
            saldo_pendiente = round(total_calculado - abono, 2)
            if saldo_pendiente < 0:
                raise HTTPException(status_code=400, detail="El abono inicial no puede superar el total de la orden.")
            estado_acumulativo = "EN_PROCESO" if saldo_pendiente > 0 else "COMPLETADO"

        url_comprobante_recibida = venta.url_pagofactura.strip() if venta.url_pagofactura else ""
        fecha_factura_dt = (
            datetime.strptime(venta.fecha_factura, "%Y-%m-%d").date()
            if venta.fecha_factura
            else datetime.now(TZ_ECUADOR).date()
        )

        nueva_factura = Factura(
            tipo_factura="VENTA",
            numero_factura=venta.numero_factura,
            numero_autorizacion=venta.numero_autorizacion or "",
            fecha_factura=fecha_factura_dt,
            entidad_ruc=venta.ruc_cliente,
            entidad_nombre=venta.nombre_cliente,
            total_factura=total_calculado,
            provincia=venta.provincia.strip().title() if venta.provincia else "Guayas",
            ciudad=venta.ciudad.strip().title() if venta.ciudad else "Guayaquil",
            direccion_entrega=(
                venta.direccion_entrega.strip() if venta.direccion_entrega else (venta.direccion_cliente or "")
            ),
            referencia_direccion=venta.referencia_direccion.strip() if venta.referencia_direccion else "",
            courier_nombre=venta.courier_nombre.strip() if venta.courier_nombre else "Servientrega",
            estado_despacho="PENDIENTE",
            url_pagofactura=url_comprobante_recibida,
            es_plan_acumulativo=es_acumulativo,
            saldo_pendiente=saldo_pendiente,
            estado_acumulativo=estado_acumulativo,
            cliente_id=cliente.id,
        )

        db.add(nueva_factura)
        db.commit()
        db.refresh(nueva_factura)

        monto_pago = float(venta.abono_inicial or 0.0) if es_acumulativo else total_calculado
        if monto_pago > 0:
            db.add(
                Pago(
                    factura_id=nueva_factura.id,
                    metodo_pago=venta.metodo_pago,
                    codigo_transferencia=venta.codigo_transferencia if venta.metodo_pago == "Transferencia" else None,
                    monto=monto_pago,
                )
            )

        if es_acumulativo and float(venta.abono_inicial or 0.0) > 0:
            db.add(
                AbonoPlanAcumulativo(
                    factura_id=nueva_factura.id,
                    monto=float(venta.abono_inicial),
                    comprobante_url=url_comprobante_recibida,
                    referencia_bancaria=venta.codigo_transferencia or "",
                    observacion="Abono inicial registrado con comprobante de pago",
                )
            )

        fecha_ecuador = datetime.now(TZ_ECUADOR).date()
        for it in items_procesados:
            variante = it["variante"]
            variante.stock_actual -= it["cantidad"]
            subtotal_renglon = round(it["cantidad"] * it["precio_unitario"], 2)

            db.add(
                MovimientoInventario(
                    sku=variante.sku,
                    tipo_movimiento="VENTA_LOCAL",
                    cantidad=-it["cantidad"],
                    referencia_factura=f"Fact Venta: {venta.numero_factura}",
                    valor_neto=subtotal_renglon,
                    entidad_asociada=venta.nombre_cliente,
                    fecha_hora=fecha_ecuador,
                )
            )

        db.commit()
        return {
            "status": "success",
            "message": "Venta manual y plan acumulativo registrados exitosamente aplicando la mejor tarifa.",
            "factura_id": nueva_factura.id,
            "total_factura": total_calculado,
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=str(e))


# --- ENDPOINT PARA ACTUALIZAR GUÍA Y ESTADO DE COURIER ---


@router.put("/pedidos/{factura_id}/guia")
def actualizar_guia_logistica(
    factura_id: int,
    numero_guia: str,
    courier_nombre: Optional[str] = None,
    estado_despacho: str = "EN TRÁNSITO",
    db: Session = Depends(get_db),
):
    pedido = db.query(Factura).filter(Factura.id == factura_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido/Factura no encontrado.")

    pedido.numero_guia = numero_guia.strip()
    if courier_nombre:
        pedido.courier_nombre = courier_nombre.strip()
    pedido.estado_despacho = estado_despacho.strip().upper()

    db.commit()
    return {
        "status": "success",
        "message": f"Guía actualizada correctamente para la factura ID {factura_id}.",
        "numero_guia": pedido.numero_guia,
    }


# --- ENDPOINTS DE PAGOS Y PASARELA ---

PAYMENTEZ_APP_CODE = os.getenv("PAYMENTEZ_APP_CODE", "test_app_code")
PAYMENTEZ_APP_KEY = os.getenv("PAYMENTEZ_APP_KEY", "test_app_key")


@router.post("/pagos/iniciar-paymentez")
def iniciar_transaccion_paymentez(data: dict):
    try:
        items = data.get("items", [])
        if not items:
            raise HTTPException(status_code=400, detail="El carrito está vacío.")

        total_pedido = sum(item.get("cantidad", 1) * item.get("precio_unitario", 0.0) for item in items)

        if PAYMENTEZ_APP_CODE == "test_app_code":
            return {
                "status": "success",
                "mode": "sandbox_simulado",
                "total": total_pedido,
                "checkout_url": "#",
                "mensaje": f"Simulación de pago exitosa por ${total_pedido:.2f}.",
            }

        return {"status": "success", "checkout_url": "URL_OFICIAL_PAYMENTEZ"}

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error en pasarela de pagos: {str(e)}")


@router.get("/debug/db-info")
def debug_db_info(db: Session = Depends(get_db)):
    from database import DATABASE_URL

    total_facturas = db.query(Factura).count()
    facturas_lista = [f.numero_factura for f in db.query(Factura).all()]
    return {
        "database_url": DATABASE_URL,
        "total_facturas": total_facturas,
        "numeros_facturas": facturas_lista,
    }