import hashlib
import secrets
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from database import Cliente, get_db

router = APIRouter(tags=["Clientes"])

TZ_ECUADOR = ZoneInfo("America/Guayaquil")
ESTADOS_MAYORISTA_VALIDOS = {"PENDIENTE", "APROBADO", "ACTIVO", "SUSPENDIDO", "RECHAZADO"}


def _hash_password_sha256(password: str) -> str:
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
    tipo_precio: Optional[str] = "REGULAR"
    descuento_porcentaje: float = Field(default=0.0, ge=0.0, le=90.0)
    estatus_mayorista: str = Field(default="PENDIENTE")
    codigo_mayorista: Optional[str] = None


class CambioEstatusMayoristaSchema(BaseModel):
    estatus_mayorista: str
    codigo_mayorista: Optional[str] = None
    descuento_porcentaje: Optional[float] = Field(default=None, ge=0.0, le=90.0)
    password: Optional[str] = None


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


def _serializar_cliente(cliente: Cliente) -> dict:
    habilitado = _mayorista_activo_y_valido(cliente)
    estatus_actual = (getattr(cliente, "estatus_mayorista", None) or "PENDIENTE").strip().upper()
    codigo_raw = (getattr(cliente, "codigo_mayorista", None) or "").strip()
    return {
        "id": cliente.id,
        "ruc_cedula": cliente.ruc_cedula,
        "nombre": cliente.nombre,
        "ciudad": cliente.ciudad or "",
        "telefono": cliente.telefono or "",
        "correo": cliente.correo or "",
        "direccion": cliente.direccion or "",
        "tipo_precio": "MAYORISTA" if habilitado else "REGULAR",
        "estatus_mayorista": estatus_actual,
        "codigo_mayorista": codigo_raw or None,
        "descuento_porcentaje": _descuento_mayorista_cliente(cliente),
        "cliente_web": bool(getattr(cliente, "cliente_web", False)),
    }


def _validar_unicidad_cliente(
    db: Session,
    ruc: str,
    correo: Optional[str],
    codigo: Optional[str],
    excluir_id: Optional[int] = None,
) -> None:
    q_ruc = db.query(Cliente).filter(Cliente.ruc_cedula == ruc)
    if excluir_id is not None:
        q_ruc = q_ruc.filter(Cliente.id != excluir_id)
    if q_ruc.first():
        raise HTTPException(status_code=409, detail="El RUC o Cédula ya pertenece a otro cliente.")

    if correo:
        q_correo = db.query(Cliente).filter(Cliente.correo == correo)
        if excluir_id is not None:
            q_correo = q_correo.filter(Cliente.id != excluir_id)
        if q_correo.first():
            raise HTTPException(status_code=409, detail="El correo electrónico ya pertenece a otro cliente.")

    if codigo:
        q_cod = db.query(Cliente).filter(Cliente.codigo_mayorista == codigo)
        if excluir_id is not None:
            q_cod = q_cod.filter(Cliente.id != excluir_id)
        if q_cod.first():
            raise HTTPException(status_code=409, detail=f"El código mayorista '{codigo}' ya pertenece a otro cliente.")


def _aplicar_regla_estatus(
    cliente: Cliente,
    estatus_raw: str,
    codigo_raw: Optional[str],
    descuento_raw: Optional[float],
    password_raw: Optional[str],
    cliente_web_raw: Optional[bool] = None,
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
    cliente.codigo_mayorista = codigo

    clave_generada = None
    if password_raw and password_raw.strip():
        cliente.password = _hash_password_sha256(password_raw.strip())
        cliente.cliente_web = True
    elif cliente_web_raw is not None:
        cliente.cliente_web = bool(cliente_web_raw)
    elif estatus in {"APROBADO", "ACTIVO"} and not cliente.password:
        clave_generada = secrets.token_urlsafe(8)
        cliente.password = _hash_password_sha256(clave_generada)
        cliente.cliente_web = True

    if estatus == "ACTIVO":
        cliente.tipo_precio = "MAYORISTA"
        cliente.cliente_web = True
        cliente.descuento_porcentaje = max(
            0.0,
            min(
                90.0,
                float(descuento_raw if descuento_raw is not None else (cliente.descuento_porcentaje or 15.0)),
            ),
        )
        if hasattr(cliente, "fecha_alta_mayorista") and not cliente.fecha_alta_mayorista:
            cliente.fecha_alta_mayorista = datetime.now(TZ_ECUADOR)
    elif estatus == "APROBADO":
        pct_aprobado = descuento_raw if descuento_raw is not None else (cliente.descuento_porcentaje or 15.0)
        cliente.descuento_porcentaje = max(0.0, min(90.0, float(pct_aprobado)))
        cliente.tipo_precio = "REGULAR"
        if hasattr(cliente, "fecha_alta_mayorista") and not cliente.fecha_alta_mayorista:
            cliente.fecha_alta_mayorista = datetime.now(TZ_ECUADOR)
    else:
        cliente.tipo_precio = "REGULAR"
        cliente.descuento_porcentaje = 0.0

    return clave_generada


@router.get("/clientes")
def listar_clientes(estatus_mayorista: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Cliente)
    if estatus_mayorista and estatus_mayorista.strip().upper() != "TODOS":
        query = query.filter(Cliente.estatus_mayorista == estatus_mayorista.strip().upper())
    clientes = query.order_by(Cliente.id.desc()).all()
    return [_serializar_cliente(c) for c in clientes]


@router.post("/clientes")
def crear_cliente(data: ClienteSchema, db: Session = Depends(get_db)):
    try:
        ruc = data.ruc_cedula.strip()
        correo = data.correo.strip().lower() if data.correo and data.correo.strip() else None
        codigo = data.codigo_mayorista.strip().upper() if data.codigo_mayorista and data.codigo_mayorista.strip() else None

        _validar_unicidad_cliente(db=db, ruc=ruc, correo=correo, codigo=codigo)

        cliente = Cliente(
            ruc_cedula=ruc,
            nombre=data.nombre.strip(),
            ciudad=data.ciudad.strip().title() if data.ciudad and data.ciudad.strip() else None,
            telefono=data.telefono.strip() if data.telefono and data.telefono.strip() else None,
            correo=correo,
            direccion=data.direccion.strip() if data.direccion and data.direccion.strip() else None,
            tipo_precio="REGULAR",
            descuento_porcentaje=0.0,
            estatus_mayorista="PENDIENTE",
            codigo_mayorista=None,
        )
        db.add(cliente)
        db.flush()

        clave_generada = _aplicar_regla_estatus(
            cliente=cliente,
            estatus_raw=data.estatus_mayorista,
            codigo_raw=codigo,
            descuento_raw=data.descuento_porcentaje,
            password_raw=data.password,
            cliente_web_raw=data.cliente_web,
        )

        db.commit()
        db.refresh(cliente)
        return {
            "status": "success",
            "message": "Cliente guardado correctamente.",
            "cliente_id": cliente.id,
            "estatus_mayorista": cliente.estatus_mayorista,
            "codigo_mayorista": cliente.codigo_mayorista,
            "tipo_precio": cliente.tipo_precio,
            "descuento_porcentaje": cliente.descuento_porcentaje,
            "clave_temporal": clave_generada,
            "cliente": _serializar_cliente(cliente),
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al crear cliente: {str(e)}")


@router.put("/clientes/{cliente_id}")
def actualizar_cliente(cliente_id: int, data: ClienteSchema, db: Session = Depends(get_db)):
    try:
        cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
        if not cliente:
            raise HTTPException(status_code=404, detail="Cliente no encontrado.")

        ruc = data.ruc_cedula.strip()
        correo = data.correo.strip().lower() if data.correo and data.correo.strip() else None
        codigo = data.codigo_mayorista.strip().upper() if data.codigo_mayorista and data.codigo_mayorista.strip() else None

        _validar_unicidad_cliente(db=db, ruc=ruc, correo=correo, codigo=codigo, excluir_id=cliente_id)

        cliente.ruc_cedula = ruc
        cliente.nombre = data.nombre.strip()
        cliente.ciudad = data.ciudad.strip().title() if data.ciudad and data.ciudad.strip() else None
        cliente.telefono = data.telefono.strip() if data.telefono and data.telefono.strip() else None
        cliente.correo = correo
        cliente.direccion = data.direccion.strip() if data.direccion and data.direccion.strip() else None

        clave_generada = _aplicar_regla_estatus(
            cliente=cliente,
            estatus_raw=data.estatus_mayorista,
            codigo_raw=codigo,
            descuento_raw=data.descuento_porcentaje,
            password_raw=data.password,
            cliente_web_raw=data.cliente_web,
        )

        db.commit()
        db.refresh(cliente)
        return {
            "status": "success",
            "message": "Cliente actualizado correctamente.",
            "cliente_id": cliente.id,
            "estatus_mayorista": cliente.estatus_mayorista,
            "codigo_mayorista": cliente.codigo_mayorista,
            "tipo_precio": cliente.tipo_precio,
            "descuento_porcentaje": cliente.descuento_porcentaje,
            "clave_temporal": clave_generada,
            "cliente": _serializar_cliente(cliente),
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al actualizar cliente: {str(e)}")


@router.patch("/clientes/{cliente_id}/estatus-mayorista")
def cambiar_estatus_mayorista(
    cliente_id: int,
    payload: CambioEstatusMayoristaSchema,
    db: Session = Depends(get_db),
):
    try:
        cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
        if not cliente:
            raise HTTPException(status_code=404, detail="Cliente no encontrado.")

        codigo = (
            payload.codigo_mayorista.strip().upper()
            if payload.codigo_mayorista and payload.codigo_mayorista.strip()
            else None
        )
        _validar_unicidad_cliente(
            db=db,
            ruc=cliente.ruc_cedula,
            correo=cliente.correo,
            codigo=codigo,
            excluir_id=cliente_id,
        )

        clave_generada = _aplicar_regla_estatus(
            cliente=cliente,
            estatus_raw=payload.estatus_mayorista,
            codigo_raw=codigo,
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
            "clave_temporal": clave_generada,
            "cliente": _serializar_cliente(cliente),
        }
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al cambiar estatus mayorista: {str(e)}")


@router.delete("/clientes/{cliente_id}")
def eliminar_cliente(cliente_id: int, db: Session = Depends(get_db)):
    try:
        cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
        if not cliente:
            raise HTTPException(status_code=404, detail="Cliente no encontrado.")
        db.delete(cliente)
        db.commit()
        return {"status": "success", "message": f"Cliente ID {cliente_id} eliminado correctamente."}
    except HTTPException:
        db.rollback()
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Error al eliminar cliente: {str(e)}")
