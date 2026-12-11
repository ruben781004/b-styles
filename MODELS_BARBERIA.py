from typing import List, Optional
from datetime import time, datetime, timezone
from sqlalchemy import ForeignKey, Float, Integer, String, Time, DateTime, Boolean
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship
from DATABASE_BARBERIA import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Cliente(Base):
    __tablename__ = "clientes"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    telefono: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    foto_perfil: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reset_token_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reset_token_expira: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    reservas: Mapped[List["Reserva"]] = relationship(back_populates="cliente", cascade="all, delete-orphan")
    preferencias: Mapped[List["PreferenciaCliente"]] = relationship(
        back_populates="cliente", cascade="all, delete-orphan"
    )
    codigos_confirmacion: Mapped[List["CodigoConfirmacion"]] = relationship(
        back_populates="cliente", cascade="all, delete-orphan"
    )


class Barbero(Base):
    __tablename__ = "barberos"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), nullable=False)
    email: Mapped[Optional[str]] = mapped_column(String(100), unique=True, index=True, nullable=True)
    telefono: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    foto_perfil: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reset_token_hash: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    reset_token_expira: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    direccion: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    latitud: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    longitud: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    hora_inicio: Mapped[time] = mapped_column(Time, nullable=False)
    hora_fin: Mapped[time] = mapped_column(Time, nullable=False)
    almuerzo_inicio: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    almuerzo_fin: Mapped[Optional[time]] = mapped_column(Time, nullable=True)

    servicios_ofrecidos: Mapped[List["BarberoServicio"]] = relationship(
        back_populates="barbero", cascade="all, delete-orphan"
    )
    galeria_fotos: Mapped[List["GaleriaBarbero"]] = relationship(
        back_populates="barbero", cascade="all, delete-orphan"
    )
    dias_laborales: Mapped[List["DiaLaboralBarbero"]] = relationship(
        back_populates="barbero", cascade="all, delete-orphan"
    )
    reservas: Mapped[List["Reserva"]] = relationship(back_populates="barbero", cascade="all, delete-orphan")
    preferencias_clientes: Mapped[List["PreferenciaCliente"]] = relationship(
        back_populates="barbero", cascade="all, delete-orphan"
    )
    codigos_confirmacion: Mapped[List["CodigoConfirmacion"]] = relationship(
        back_populates="barbero", cascade="all, delete-orphan"
    )


class DiaLaboralBarbero(Base):
    __tablename__ = "dias_laborales_barbero"

    id: Mapped[int] = mapped_column(primary_key=True)
    barbero_id: Mapped[int] = mapped_column(ForeignKey("barberos.id"), nullable=False)
    dia_semana: Mapped[str] = mapped_column(String(20), nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    barbero: Mapped["Barbero"] = relationship(back_populates="dias_laborales")


class GaleriaBarbero(Base):
    __tablename__ = "galeria_barberos"

    id: Mapped[int] = mapped_column(primary_key=True)
    barbero_id: Mapped[int] = mapped_column(ForeignKey("barberos.id"), nullable=False)
    imagen_url: Mapped[str] = mapped_column(LONGTEXT, nullable=False)

    barbero: Mapped["Barbero"] = relationship(back_populates="galeria_fotos")


class Servicio(Base):
    __tablename__ = "servicios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    descripcion: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    barberos_servicios: Mapped[List["BarberoServicio"]] = relationship(
        back_populates="servicio", cascade="all, delete-orphan"
    )


class BarberoServicio(Base):
    __tablename__ = "barbero_servicios"

    id: Mapped[int] = mapped_column(primary_key=True)
    barbero_id: Mapped[int] = mapped_column(ForeignKey("barberos.id"), nullable=False)
    servicio_id: Mapped[int] = mapped_column(ForeignKey("servicios.id"), nullable=False)

    precio: Mapped[float] = mapped_column(Float, nullable=False)
    duracion_minutos: Mapped[int] = mapped_column(Integer, default=30, nullable=False)

    barbero: Mapped["Barbero"] = relationship(back_populates="servicios_ofrecidos")
    servicio: Mapped["Servicio"] = relationship(back_populates="barberos_servicios")
    reservas: Mapped[List["Reserva"]] = relationship(back_populates="barbero_servicio")


class Reserva(Base):
    __tablename__ = "reservas"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[int] = mapped_column(ForeignKey("clientes.id"), nullable=False)
    barbero_id: Mapped[int] = mapped_column(ForeignKey("barberos.id"), nullable=False)
    barbero_servicio_id: Mapped[int] = mapped_column(ForeignKey("barbero_servicios.id"), nullable=False)

    fecha_hora_inicio: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)
    fecha_hora_fin: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    precio_cobrado: Mapped[float] = mapped_column(Float, nullable=False)
    estado: Mapped[str] = mapped_column(String(30), default="Pendiente de pago", nullable=False)

    cliente: Mapped["Cliente"] = relationship(back_populates="reservas")
    barbero: Mapped["Barbero"] = relationship(back_populates="reservas")
    barbero_servicio: Mapped["BarberoServicio"] = relationship(back_populates="reservas")
    pagos: Mapped[List["Pago"]] = relationship(back_populates="reserva", cascade="all, delete-orphan")


class Pago(Base):
    __tablename__ = "pagos"

    id: Mapped[int] = mapped_column(primary_key=True)
    reserva_id: Mapped[int] = mapped_column(ForeignKey("reservas.id"), index=True, nullable=False)

    monto: Mapped[float] = mapped_column(Float, nullable=False)
    moneda: Mapped[str] = mapped_column(String(10), default="BRL", nullable=False)
    metodo: Mapped[str] = mapped_column(String(30), default="pix", nullable=False)
    estado: Mapped[str] = mapped_column(String(30), default="pendiente", index=True, nullable=False)
    referencia_externa: Mapped[Optional[str]] = mapped_column(String(120), unique=True, index=True, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(120), unique=True, nullable=True)
    url_checkout: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)

    fecha_creacion: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    fecha_actualizacion: Mapped[datetime] = mapped_column(
        DateTime, default=utc_now, onupdate=utc_now, nullable=False
    )
    fecha_pago: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    reserva: Mapped["Reserva"] = relationship(back_populates="pagos")


class PreferenciaCliente(Base):
    __tablename__ = "preferencias_clientes"

    id: Mapped[int] = mapped_column(primary_key=True)
    barbero_id: Mapped[int] = mapped_column(ForeignKey("barberos.id"), nullable=False)
    cliente_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clientes.id"), nullable=True)

    nombre_cliente: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    servicios_json: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)
    maquina_json: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)
    cuchilla_json: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)
    tintes_json: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)
    notas: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    fotos_json: Mapped[Optional[str]] = mapped_column(LONGTEXT, nullable=True)
    fecha_registro: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    barbero: Mapped["Barbero"] = relationship(back_populates="preferencias_clientes")
    cliente: Mapped[Optional["Cliente"]] = relationship(back_populates="preferencias")


class CodigoConfirmacion(Base):
    __tablename__ = "codigos_confirmacion"

    id: Mapped[int] = mapped_column(primary_key=True)
    cliente_id: Mapped[Optional[int]] = mapped_column(ForeignKey("clientes.id"), index=True, nullable=True)
    barbero_id: Mapped[Optional[int]] = mapped_column(ForeignKey("barberos.id"), index=True, nullable=True)

    canal: Mapped[str] = mapped_column(String(20), nullable=False)
    destino: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    codigo_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    proposito: Mapped[str] = mapped_column(String(30), default="registro", nullable=False)

    intentos_fallidos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_intentos: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="pendiente", index=True, nullable=False)

    expira_en: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    verificado_en: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    cliente: Mapped[Optional["Cliente"]] = relationship(back_populates="codigos_confirmacion")
    barbero: Mapped[Optional["Barbero"]] = relationship(back_populates="codigos_confirmacion")