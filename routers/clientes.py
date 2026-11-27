import hashlib
import secrets
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import Cliente, get_db

router = APIRouter()

ESTADOS_MAYORISTA_VALIDOS = {"PENDIENTE", "APROBADO", "ACTIVO", "SUSPENDIDO", "RECHAZADO"}


def generar_hash_sha256(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


class ClienteSchema(BaseModel):
    ruc_cedula: str
    nombre: str
    direccion: Optional[str] = None
    ciudad: Optional[str] = None
    telefono: Optional[str] = None
    correo: Optional[str] = None
    password: Optional[str] = None
    cliente_web: Optional[bool] = None
    tipo_precio: Optional[str] = None
    descuento_porcentaje: float = Field(default=0.0, ge=0.0, le=90.0)
    estatus_mayorista: str = Field(default="PENDIENTE")
    codigo_mayorista: Optional[str] = None


class CambioEstatusMayoristaSchema(BaseModel):
    estatus_mayorista: str
    codigo_mayorista: Optional[str] = None
    descuento_porcentaje: Optional[float] = Field(default=None, ge=0.0, le=90.0)
    password: Optional[str] = None


def _aplicar_regla_estatus(
    cliente: Cliente,
    estatus_raw: str,
    codigo_raw: Optional[str],
    descuento_raw: Optional[float],
    password_raw: Optional[str],
) -> Optional[str]:
    estatus = (estatus_raw or "PENDIENTE").strip().upper()
    if estatus not in ESTADOS_MAYORISTA_VALIDOS:
        raise HTTPException(
            status_code=400,
            detail=f"Estatus inválido. Use uno de: {', '.join(sorted(ESTADOS_MAYORISTA_VALIDOS))}",
        )

    codigo = (codigo_raw or "").strip().upper() or None
    if estatus in {"APROBADO", "ACTIVO"} and not codigo:
        codigo = (
            (cliente.codigo_mayorista or "").strip().upper()
            or f"MAY-{cliente.id or secrets.randbelow(8999) + 1000}"
        )

    cliente.estatus_mayorista = estatus
    if codigo:
        cliente.codigo_mayorista = codigo

    clave_generada = None
    if password_raw and password_raw.strip():
        cliente.password = generar_hash_sha256(password_raw.strip())
        cliente.cliente_web = True
    elif estatus in {"APROBADO", "ACTIVO"} and not cliente.password:
        clave_generada = secrets.token_urlsafe(8)
        cliente.password = generar_hash_sha256(clave_generada)
        cliente.cliente_web = True

    if estatus == "ACTIVO":
        cliente.tipo_precio = "MAYORISTA"
        cliente.cliente_web = True
        cliente.descuento_porcentaje = float(
            descuento_raw if descuento_raw is not None else (cliente.descuento_porcentaje or 15.0)
        )
        if not cliente.fecha_alta_mayorista:
            cliente.fecha_alta_mayorista = datetime.now()
    elif estatus == "APROBADO":
        # Código y porcentaje asignados; queda listo para que el cliente lo active en su perfil web
        if descuento_raw is not None:
            cliente.descuento_porcentaje = float(descuento_raw)
        elif not cliente.descuento_porcentaje:
            cliente.descuento_porcentaje = 15.0
        cliente.tipo_precio = "REGULAR"
        if not cliente.fecha_alta_mayorista:
            cliente.fecha_alta_mayorista = datetime.now()
    else:
        cliente.tipo_precio = "REGULAR"
        cliente.descuento_porcentaje = 0.0

    return clave_generada


@router.get("/clientes")
def listar_clientes(estatus_mayorista: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Cliente)
    if estatus_mayorista and estatus_mayorista.strip().upper() != "TODOS":
        query = query.filter(Cliente.estatus_mayorista == estatus_mayorista.strip().upper())
    return query.order_by(Cliente.id.desc()).all()


@router.post("/clientes")
def guardar_cliente(data: ClienteSchema, db: Session = Depends(get_db)):
    ruc = data.ruc_cedula.strip()
    correo = data.correo.strip().lower() if data.correo and data.correo.strip() else None

    if data.codigo_mayorista and data.codigo_mayorista.strip():
        cod_buscar = data.codigo_mayorista.strip().upper()
        duplicado_cod = (
            db.query(Cliente)
            .filter(Cliente.codigo_mayorista == cod_buscar, Cliente.ruc_cedula != ruc)
            .first()
        )
        if duplicado_cod:
            raise HTTPException(status_code=409, detail="Ese código de mayorista ya está asignado a otro cliente.")

    db_cliente = db.query(Cliente).filter(Cliente.ruc_cedula == ruc).first()
    if not db_cliente:
        db_cliente = Cliente(ruc_cedula=ruc, nombre=data.nombre.strip())
        db.add(db_cliente)
        db.flush()

    db_cliente.nombre = data.nombre.strip()
    db_cliente.direccion = data.direccion
    db_cliente.ciudad = data.ciudad
    db_cliente.telefono = data.telefono
    if correo:
        db_cliente.correo = correo
    if data.cliente_web is not None:
        db_cliente.cliente_web = data.cliente_web

    clave_generada = _aplicar_regla_estatus(
        cliente=db_cliente,
        estatus_raw=data.estatus_mayorista,
        codigo_raw=data.codigo_mayorista,
        descuento_raw=data.descuento_porcentaje,
        password_raw=data.password,
    )

    db.commit()
    db.refresh(db_cliente)

    return {
        "status": "success",
        "message": "Cliente guardado.",
        "cliente_id": db_cliente.id,
        "estatus_mayorista": db_cliente.estatus_mayorista,
        "codigo_mayorista": db_cliente.codigo_mayorista,
        "tipo_precio": db_cliente.tipo_precio,
        "descuento_porcentaje": db_cliente.descuento_porcentaje,
        "fecha_alta_mayorista": db_cliente.fecha_alta_mayorista.isoformat() if db_cliente.fecha_alta_mayorista else None,
        "clave_temporal": clave_generada,
    }


@router.put("/clientes/{cliente_id}")
def actualizar_cliente(cliente_id: int, data: ClienteSchema, db: Session = Depends(get_db)):
    db_cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not db_cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    ruc = data.ruc_cedula.strip()
    duplicado_ruc = db.query(Cliente).filter(Cliente.ruc_cedula == ruc, Cliente.id != cliente_id).first()
    if duplicado_ruc:
        raise HTTPException(status_code=409, detail="Ese RUC/Cédula ya pertenece a otro cliente.")

    if data.codigo_mayorista and data.codigo_mayorista.strip():
        cod_buscar = data.codigo_mayorista.strip().upper()
        duplicado_cod = (
            db.query(Cliente)
            .filter(Cliente.codigo_mayorista == cod_buscar, Cliente.id != cliente_id)
            .first()
        )
        if duplicado_cod:
            raise HTTPException(status_code=409, detail="Ese código de mayorista ya pertenece a otro cliente.")

    db_cliente.ruc_cedula = ruc
    db_cliente.nombre = data.nombre.strip()
    db_cliente.direccion = data.direccion
    db_cliente.ciudad = data.ciudad
    db_cliente.telefono = data.telefono
    db_cliente.correo = data.correo.strip().lower() if data.correo and data.correo.strip() else None
    if data.cliente_web is not None:
        db_cliente.cliente_web = data.cliente_web

    clave_generada = _aplicar_regla_estatus(
        cliente=db_cliente,
        estatus_raw=data.estatus_mayorista,
        codigo_raw=data.codigo_mayorista,
        descuento_raw=data.descuento_porcentaje,
        password_raw=data.password,
    )

    db.commit()
    db.refresh(db_cliente)

    return {
        "status": "success",
        "message": "Cliente actualizado.",
        "cliente_id": db_cliente.id,
        "estatus_mayorista": db_cliente.estatus_mayorista,
        "codigo_mayorista": db_cliente.codigo_mayorista,
        "tipo_precio": db_cliente.tipo_precio,
        "descuento_porcentaje": db_cliente.descuento_porcentaje,
        "fecha_alta_mayorista": db_cliente.fecha_alta_mayorista.isoformat() if db_cliente.fecha_alta_mayorista else None,
        "clave_temporal": clave_generada,
    }


@router.patch("/clientes/{cliente_id}/estatus-mayorista")
def cambiar_estatus_mayorista(
    cliente_id: int,
    payload: CambioEstatusMayoristaSchema,
    db: Session = Depends(get_db),
):
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")

    if payload.codigo_mayorista and payload.codigo_mayorista.strip():
        cod_buscar = payload.codigo_mayorista.strip().upper()
        duplicado = (
            db.query(Cliente)
            .filter(Cliente.codigo_mayorista == cod_buscar, Cliente.id != cliente_id)
            .first()
        )
        if duplicado:
            raise HTTPException(status_code=409, detail="Ese código de mayorista ya pertenece a otro cliente.")

    clave_generada = _aplicar_regla_estatus(
        cliente=cliente,
        estatus_raw=payload.estatus_mayorista,
        codigo_raw=payload.codigo_mayorista,
        descuento_raw=payload.descuento_porcentaje,
        password_raw=payload.password,
    )

    db.commit()
    db.refresh(cliente)

    return {
        "status": "success",
        "message": f"Estatus actualizado a {cliente.estatus_mayorista}.",
        "cliente_id": cliente.id,
        "estatus_mayorista": cliente.estatus_mayorista,
        "codigo_mayorista": cliente.codigo_mayorista,
        "tipo_precio": cliente.tipo_precio,
        "descuento_porcentaje": cliente.descuento_porcentaje,
        "fecha_alta_mayorista": cliente.fecha_alta_mayorista.isoformat() if cliente.fecha_alta_mayorista else None,
        "clave_temporal": clave_generada,
    }


@router.delete("/clientes/{cliente_id}")
def eliminar_cliente(cliente_id: int, db: Session = Depends(get_db)):
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado.")
    db.delete(cliente)
    db.commit()
    return {"status": "success", "message": "Cliente eliminado."}