import os
import re
from datetime import datetime, date
from dotenv import load_dotenv
from sqlalchemy import create_engine, Column, Integer, String, Float, ForeignKey, DateTime, Date, Boolean, Text, text
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from sqlalchemy.dialects.postgresql import JSONB

os.environ.setdefault("PGCLIENTENCODING", "UTF8")
load_dotenv()

is_railway = bool(os.getenv("RAILWAY_ENVIRONMENT") or os.getenv("RAILWAY_PROJECT_ID") or os.getenv("PORT"))
default_local_db = os.getenv("LOCAL_DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/app_db")

DATABASE_URL = os.getenv("DATABASE_URL") if is_railway else (os.getenv("DATABASE_URL") or default_local_db)

if not DATABASE_URL:
    DATABASE_URL = default_local_db

if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)
elif DATABASE_URL.startswith("postgresql://") and "psycopg2" not in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg2://", 1)


def _decodificar_error_bd(err: Exception) -> str:
    if isinstance(err, UnicodeDecodeError) and isinstance(err.object, (bytes, bytearray)):
        return err.object.decode("latin-1", errors="replace").strip()
    orig = getattr(err, "orig", None)
    if isinstance(orig, UnicodeDecodeError) and isinstance(orig.object, (bytes, bytearray)):
        return orig.object.decode("latin-1", errors="replace").strip()
    return str(err).strip()


def asegurar_base_de_datos(db_url: str) -> None:
    """Crea la base de datos de destino si no existe, conectándose previamente a 'postgres'."""
    url_obj = make_url(db_url)
    nombre_db = (url_obj.database or "").strip()
    if not nombre_db or nombre_db == "postgres":
        return
    if not re.fullmatch(r"[A-Za-z0-9_]+", nombre_db):
        raise ValueError(f"Nombre de base de datos no válido: {nombre_db}")

    admin_url = url_obj.set(database="postgres")
    admin_engine = create_engine(
        admin_url,
        isolation_level="AUTOCOMMIT",
        pool_pre_ping=True,
        connect_args={"client_encoding": "utf8"},
    )
    try:
        with admin_engine.connect() as conn:
            existe = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :nombre"),
                {"nombre": nombre_db},
            ).scalar()
            if not existe:
                conn.execute(text(f'CREATE DATABASE "{nombre_db}" ENCODING \'UTF8\''))
    finally:
        admin_engine.dispose()


engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    connect_args={"client_encoding": "utf8"},
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Cliente(Base):
    __tablename__ = "clientes"
    id = Column(Integer, primary_key=True, index=True)
    ruc_cedula = Column(String, unique=True, index=True, nullable=False)
    nombre = Column(String, nullable=False)
    direccion = Column(String, nullable=True)
    ciudad = Column(String(100), nullable=True)
    telefono = Column(String, nullable=True)
    correo = Column(String, unique=True, index=True, nullable=True)
    password = Column(String(255), nullable=True)
    cliente_web = Column(Boolean, default=False)
    tipo_precio = Column(String(50), default="REGULAR")
    descuento_porcentaje = Column(Float, default=0.0)
    estatus_mayorista = Column(String(30), default="PENDIENTE")
    codigo_mayorista = Column(String(40), unique=True, index=True, nullable=True)
    fecha_alta_mayorista = Column(DateTime, nullable=True)

    facturas = relationship("Factura", back_populates="cliente")


class Proveedor(Base):
    __tablename__ = "proveedores"
    id = Column(Integer, primary_key=True, index=True)
    ruc_cedula = Column(String, unique=True, index=True)
    nombre_empresa = Column(String)
    contacto = Column(String, nullable=True)
    telefono = Column(String, nullable=True)
    direccion = Column(String, nullable=True)
    ciudad = Column(String, nullable=True)
    correo = Column(String, nullable=True)


class Producto(Base):
    __tablename__ = "productos"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, unique=True, index=True)
    modelo = Column(String, nullable=True)
    categoria = Column(String, index=True)
    imagen_url = Column(String, nullable=True)

    # --- CAMPOS MULTIMEDIA (4 Imágenes, Video y Cartilla) ---
    imagen_1 = Column(String, nullable=True)
    imagen_2 = Column(String, nullable=True)
    imagen_3 = Column(String, nullable=True)
    imagen_4 = Column(String, nullable=True)
    video_url = Column(String, nullable=True)
    cartilla_url = Column(String, nullable=True)

    en_liquidacion = Column(Boolean, default=False)
    es_nuevo = Column(Boolean, default=False)
    en_oferta = Column(Boolean, default=False)
    descuento_oferta = Column(Float, default=0.0)
    tipo_descuento = Column(String(20), default="GENERAL")

    variantes = relationship("VarianteProducto", back_populates="producto", cascade="all, delete-orphan")


class VarianteProducto(Base):
    __tablename__ = "variantes_producto"
    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String, unique=True, index=True, nullable=False)
    producto_id = Column(Integer, ForeignKey("productos.id"))
    talla = Column(String, nullable=False)
    color = Column(String, nullable=False)
    stock_actual = Column(Integer, default=0)
    precio = Column(Float, nullable=False)
    descuento_porcentaje = Column(Float, default=0.0)
    imagen_url = Column(String(255), nullable=True)
    stock_minimo = Column(Integer, default=2)
    stock_maximo = Column(Integer, default=20)
    fecha_creacion = Column(DateTime, default=datetime.now)
    fecha_ultima_venta = Column(DateTime, nullable=True)

    producto = relationship("Producto", back_populates="variantes")


class Factura(Base):
    __tablename__ = "facturas"
    id = Column(Integer, primary_key=True, index=True)
    tipo_factura = Column(String, nullable=False)
    numero_factura = Column(String, unique=True, index=True, nullable=False)
    numero_autorizacion = Column(String, nullable=True)
    fecha_factura = Column(Date, default=date.today)
    entidad_ruc = Column(String, nullable=False)
    entidad_nombre = Column(String, nullable=False)
    total_factura = Column(Float, nullable=False, default=0.0)

    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    provincia = Column(String(100), nullable=True)
    ciudad = Column(String(100), nullable=True)
    direccion_entrega = Column(String, nullable=True)
    referencia_direccion = Column(String, nullable=True)
    courier_nombre = Column(String(50), nullable=True)
    repartidor = Column(String(100), nullable=True)
    numero_guia = Column(String(100), nullable=True)
    numero_control = Column(String(100), nullable=True)
    estado_despacho = Column(String(30), default="PENDIENTE")

    url_pagofactura = Column(Text, nullable=True)

    es_plan_acumulativo = Column(Boolean, default=False)
    saldo_pendiente = Column(Float, default=0.0)
    estado_acumulativo = Column(String(30), default="PENDIENTE")

    cliente = relationship("Cliente", back_populates="facturas")
    pagos = relationship("Pago", back_populates="factura", cascade="all, delete-orphan")
    abonos_acumulativos = relationship("AbonoPlanAcumulativo", back_populates="factura", cascade="all, delete-orphan")


class Pago(Base):
    __tablename__ = "pagos"
    id = Column(Integer, primary_key=True, index=True)
    factura_id = Column(Integer, ForeignKey("facturas.id"))
    metodo_pago = Column(String, nullable=False)
    codigo_transferencia = Column(String, nullable=True)
    monto = Column(Float, nullable=False)
    fecha_pago = Column(DateTime, default=datetime.now)

    factura = relationship("Factura", back_populates="pagos")


class AbonoPlanAcumulativo(Base):
    __tablename__ = "abonos_plan_acumulativo"
    id = Column(Integer, primary_key=True, index=True)
    factura_id = Column(Integer, ForeignKey("facturas.id", ondelete="CASCADE"), nullable=False)
    monto = Column(Float, nullable=False)
    comprobante_url = Column(Text, nullable=True)
    referencia_bancaria = Column(String(100), nullable=True)
    fecha_abono = Column(DateTime, default=datetime.now)
    observacion = Column(Text, nullable=True)

    factura = relationship("Factura", back_populates="abonos_acumulativos")


class Categoria(Base):
    __tablename__ = "categorias"
    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, unique=True, index=True)
    imagen_url = Column(String)


class MovimientoInventario(Base):
    __tablename__ = "movimientos_inventario"
    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String, nullable=False)
    tipo_movimiento = Column(String, nullable=False)
    cantidad = Column(Integer, nullable=False)
    referencia_factura = Column(String)
    valor_neto = Column(Float, nullable=True)
    entidad_asociada = Column(String)
    fecha_hora = Column(DateTime, default=datetime.now)


class Usuario(Base):
    __tablename__ = "usuarios"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    email = Column(String(100), unique=True, index=True, nullable=False)
    password = Column(String(255), nullable=False)
    rol = Column(String(100), nullable=False, default="Ventas")
    activo = Column(Boolean, default=True)
    fecha_creacion = Column(DateTime, default=datetime.now)
    fecha_actualizacion = Column(DateTime, default=datetime.now, onupdate=datetime.now)


class ConfiguracionWeb(Base):
    __tablename__ = "configuracion_web"
    id = Column(Integer, primary_key=True, index=True)
    seccion = Column(String(50), unique=True, index=True, nullable=False)
    contenido = Column(JSONB, nullable=False)
    actualizado_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def asegurar_columnas_logistica():
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS ciudad VARCHAR(100);"))
        conn.execute(text("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS tipo_precio VARCHAR(50) DEFAULT 'REGULAR';"))
        conn.execute(text("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS descuento_porcentaje FLOAT DEFAULT 0.0;"))
        conn.execute(text("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS estatus_mayorista VARCHAR(30) DEFAULT 'PENDIENTE';"))
        conn.execute(text("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS codigo_mayorista VARCHAR(40);"))
        conn.execute(text("ALTER TABLE clientes ADD COLUMN IF NOT EXISTS fecha_alta_mayorista TIMESTAMP;"))
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_clientes_codigo_mayorista ON clientes (codigo_mayorista) WHERE codigo_mayorista IS NOT NULL;"))
        conn.execute(text("ALTER TABLE productos ADD COLUMN IF NOT EXISTS imagen_1 TEXT;"))
        conn.execute(text("ALTER TABLE productos ADD COLUMN IF NOT EXISTS imagen_2 TEXT;"))
        conn.execute(text("ALTER TABLE productos ADD COLUMN IF NOT EXISTS imagen_3 TEXT;"))
        conn.execute(text("ALTER TABLE productos ADD COLUMN IF NOT EXISTS imagen_4 TEXT;"))
        conn.execute(text("ALTER TABLE productos ADD COLUMN IF NOT EXISTS video_url TEXT;"))
        conn.execute(text("ALTER TABLE productos ADD COLUMN IF NOT EXISTS cartilla_url TEXT;"))
        conn.execute(text("ALTER TABLE productos ADD COLUMN IF NOT EXISTS tipo_descuento VARCHAR(20) DEFAULT 'GENERAL';"))
        conn.execute(text("ALTER TABLE variantes_producto ADD COLUMN IF NOT EXISTS descuento_porcentaje FLOAT DEFAULT 0.0;"))
        conn.execute(text("ALTER TABLE facturas ADD COLUMN IF NOT EXISTS url_pagofactura TEXT;"))
        conn.execute(text("ALTER TABLE facturas ADD COLUMN IF NOT EXISTS es_plan_acumulativo BOOLEAN DEFAULT FALSE;"))
        conn.execute(text("ALTER TABLE facturas ADD COLUMN IF NOT EXISTS saldo_pendiente FLOAT DEFAULT 0.0;"))
        conn.execute(text("ALTER TABLE facturas ADD COLUMN IF NOT EXISTS estado_acumulativo VARCHAR(30) DEFAULT 'PENDIENTE';"))


try:
    asegurar_base_de_datos(DATABASE_URL)
    Base.metadata.create_all(bind=engine)
    asegurar_columnas_logistica()
except Exception as e:
    print(f"Nota sobre inicialización de base de datos: {_decodificar_error_bd(e)}")
