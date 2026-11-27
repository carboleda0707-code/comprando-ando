from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from database import AbonoPlanAcumulativo, Factura, Pago, get_db

router = APIRouter(prefix="/api/cobranzas", tags=["Cobranzas y Abonos"])


class AbonoSchema(BaseModel):
    factura_id: int
    monto: float
    metodo_pago: str = "Transferencia"
    referencia_bancaria: Optional[str] = ""
    observacion: Optional[str] = ""


@router.get("/resumen")
def obtener_resumen_cobranzas(db: Session = Depends(get_db)):
    """Obtiene el resumen de cartera activa consultando todas las facturas con saldo pendiente."""
    facturas = db.query(Factura).all()

    cartera_total = 0.0
    total_recaudado = 0.0
    saldo_pendiente_total = 0.0
    planes_activos = 0
    planes_list = []

    for f in facturas:
        total_factura = float(getattr(f, "total_factura", None) or getattr(f, "total", 0.0) or 0.0)
        saldo_raw = getattr(f, "saldo_pendiente", None)
        saldo_pend = float(saldo_raw if saldo_raw is not None else total_factura)
        abonado = max(0.0, round(total_factura - saldo_pend, 2))

        es_acumulativo = bool(getattr(f, "es_plan_acumulativo", False))

        if saldo_pend > 0 and es_acumulativo:
            planes_activos += 1
            cartera_total = round(cartera_total + total_factura, 2)
            total_recaudado = round(total_recaudado + abonado, 2)
            saldo_pendiente_total = round(saldo_pendiente_total + saldo_pend, 2)

            cliente_obj = getattr(f, "cliente", None)
            nombre_cliente = (
                getattr(cliente_obj, "nombre", None)
                or getattr(f, "entidad_nombre", None)
                or "Cliente General"
            )
            ruc_cliente = (
                getattr(cliente_obj, "ruc_cedula", None)
                or getattr(f, "entidad_ruc", None)
                or "S/N"
            )

            planes_list.append(
                {
                    "id": f.id,
                    "numero_factura": str(getattr(f, "numero_factura", f.id)),
                    "cliente": str(nombre_cliente),
                    "ruc_cedula": str(ruc_cliente),
                    "total": round(total_factura, 2),
                    "saldo_pendiente": round(saldo_pend, 2),
                }
            )

    return {
        "cartera_total": round(cartera_total, 2),
        "total_recaudado": round(total_recaudado, 2),
        "saldo_pendiente": round(saldo_pendiente_total, 2),
        "planes_activos": planes_activos,
        "planes": planes_list,
    }


@router.post("/registrar-abono")
def registrar_abono_plan(datos: AbonoSchema, db: Session = Depends(get_db)):
    """Registra un nuevo abono o pago a una factura y descuenta el saldo pendiente."""
    factura = db.query(Factura).filter(Factura.id == datos.factura_id).first()
    if not factura:
        raise HTTPException(status_code=404, detail="Factura / Plan no encontrado.")

    if datos.monto <= 0:
        raise HTTPException(status_code=400, detail="El monto a abonar debe ser mayor a 0.")

    total_factura = float(getattr(factura, "total_factura", None) or getattr(factura, "total", 0.0) or 0.0)
    saldo_raw = getattr(factura, "saldo_pendiente", None)
    saldo_actual = float(saldo_raw if saldo_raw is not None else total_factura)

    if datos.monto > saldo_actual and saldo_actual > 0:
        raise HTTPException(
            status_code=400,
            detail=f"El abono (${datos.monto:.2f}) excede el saldo pendiente (${saldo_actual:.2f}).",
        )

    nuevo_abono = AbonoPlanAcumulativo(
        factura_id=factura.id,
        monto=datos.monto,
        referencia_bancaria=datos.referencia_bancaria,
        observacion=datos.observacion,
    )
    db.add(nuevo_abono)

    nuevo_pago = Pago(
        factura_id=factura.id,
        metodo_pago=datos.metodo_pago,
        codigo_transferencia=datos.referencia_bancaria,
        monto=datos.monto,
    )
    db.add(nuevo_pago)

    nuevo_saldo = round(max(0.0, saldo_actual - datos.monto), 2)
    factura.saldo_pendiente = nuevo_saldo
    if hasattr(factura, "estado_acumulativo") and getattr(factura, "es_plan_acumulativo", False):
        factura.estado_acumulativo = "COMPLETADO" if nuevo_saldo <= 0 else "EN_PROCESO"

    db.commit()
    return {
        "status": "success",
        "nuevo_saldo": nuevo_saldo,
        "estado_acumulativo": getattr(factura, "estado_acumulativo", None),
    }