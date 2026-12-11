from pydantic import BaseModel, ConfigDict, Field
from datetime import time, datetime
from typing import Optional, List, Literal


# --- CLIENTES ---
CanalConfirmacion = Literal["gmail", "whatsapp", "messenger"]

class ClienteBase(BaseModel):
    nombre: str
    email: str
    telefono: str
    foto_perfil: Optional[str] = None
    activo: bool = True

class ClienteCreate(ClienteBase):
    password: str
    canal_confirmacion: CanalConfirmacion = "gmail"
    destino_confirmacion: Optional[str] = None

class ClienteLogin(BaseModel):
    email: str
    password: str

class ClienteResponse(ClienteBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


# --- RECUPERACIÓN DE CUENTA (CLIENTES Y BARBEROS) ---
class RecuperarPasswordClienteRequest(BaseModel):
    email: str

class RestablecerPasswordClienteRequest(BaseModel):
    email: str
    codigo: str = Field(min_length=6, max_length=6)
    nueva_password: str = Field(min_length=6, max_length=128)

class RecuperarPasswordBarberoRequest(BaseModel):
    telefono: str

class RestablecerPasswordBarberoRequest(BaseModel):
    telefono: str
    codigo: str = Field(min_length=6, max_length=6)
    nueva_password: str = Field(min_length=6, max_length=128)


# --- CONFIRMACIÓN POR CÓDIGO OTP (GMAIL, WHATSAPP, MESSENGER) ---
class EnviarCodigoConfirmacionRequest(BaseModel):
    canal: CanalConfirmacion
    destino: str = Field(min_length=1)
    proposito: str = "registro"
    cliente_id: Optional[int] = None
    barbero_id: Optional[int] = None
    nombre: Optional[str] = ""

class VerificarCodigoConfirmacionRequest(BaseModel):
    canal: CanalConfirmacion
    destino: str = Field(min_length=1)
    codigo: str = Field(min_length=6, max_length=6)
    proposito: str = "registro"


# --- DÍAS LABORALES DEL BARBERO ---
class DiaLaboralBase(BaseModel):
    dia_semana: str
    activo: bool = True

class DiaLaboralCreateOrUpdate(DiaLaboralBase):
    pass

class DiaLaboralResponse(DiaLaboralBase):
    id: int
    barbero_id: int
    model_config = ConfigDict(from_attributes=True)


# --- GALERÍA DE FOTOS DEL BARBERO ---
class GaleriaBarberoCreate(BaseModel):
    imagen_url: str

class GaleriaBarberoResponse(BaseModel):
    id: int
    barbero_id: int
    imagen_url: str
    model_config = ConfigDict(from_attributes=True)


# --- SERVICIOS GLOBALES ---
class ServicioBase(BaseModel):
    nombre: str
    descripcion: Optional[str] = None

class ServicioCreate(ServicioBase):
    pass

class ServicioResponse(ServicioBase):
    id: int
    model_config = ConfigDict(from_attributes=True)


# --- PRECIO Y DURACIÓN POR BARBERO ---
class BarberoServicioCreate(BaseModel):
    servicio_id: Optional[int] = None
    nombre: Optional[str] = None
    precio: float = Field(gt=0, description="Precio personalizado por el barbero")
    duracion_minutos: int = Field(default=30, gt=0, description="Duración en minutos")

class BarberoServicioResponse(BaseModel):
    id: int
    barbero_id: int
    servicio_id: int
    precio: float
    duracion_minutos: int
    servicio: ServicioResponse

    model_config = ConfigDict(from_attributes=True)


# --- BARBEROS ---
class BarberoBase(BaseModel):
    nombre: str
    email: Optional[str] = None
    telefono: str
    direccion: Optional[str] = None
    foto_perfil: Optional[str] = None
    activo: bool = True
    hora_inicio: time = time(9, 0)
    hora_fin: time = time(19, 0)
    almuerzo_inicio: Optional[time] = None
    almuerzo_fin: Optional[time] = None

class BarberoCreate(BarberoBase):
    password: str
    canal_confirmacion: CanalConfirmacion = "gmail"
    destino_confirmacion: Optional[str] = None

class BarberoLogin(BaseModel):
    telefono: str
    password: str

# Esquema específico para actualizar la Configuración General del Barbero desde el Panel
class BarberoConfigUpdate(BaseModel):
    email: Optional[str] = None
    direccion: Optional[str] = None
    latitud: Optional[float] = None
    longitud: Optional[float] = None
    foto_perfil: Optional[str] = None
    hora_inicio: Optional[time] = None
    hora_fin: Optional[time] = None
    almuerzo_inicio: Optional[time] = None
    almuerzo_fin: Optional[time] = None

    dias_laborales: Optional[List[DiaLaboralBase]] = None
    servicios: Optional[List[BarberoServicioCreate]] = None
    galeria_fotos: Optional[List[str]] = None

class BarberoResponse(BarberoBase):
    id: int
    latitud: Optional[float] = None
    longitud: Optional[float] = None
    distancia_km: Optional[float] = None
    servicios_ofrecidos: List[BarberoServicioResponse] = []
    galeria_fotos: List[GaleriaBarberoResponse] = []
    dias_laborales: List[DiaLaboralResponse] = []

    model_config = ConfigDict(from_attributes=True)


# --- RESERVAS ---
class ReservaCreate(BaseModel):
    cliente_id: int
    barbero_id: int
    barbero_servicio_id: int
    fecha_hora_inicio: datetime

class CancelarReservaRequest(BaseModel):
    telefono: str

class ReservaEstadoUpdate(BaseModel):
    estado: str

class ReservaResponse(BaseModel):
    id: int
    cliente_id: int
    barbero_id: int
    barbero_servicio_id: int
    fecha_hora_inicio: datetime
    fecha_hora_fin: datetime
    precio_cobrado: float
    estado: str
    cliente: ClienteResponse
    barbero_servicio: BarberoServicioResponse

    model_config = ConfigDict(from_attributes=True)


# --- PAGOS ONLINE ---
MetodoPago = Literal["pix", "tarjeta", "checkout"]
EstadoPago = Literal["pendiente", "aprobado", "rechazado", "cancelado", "reembolsado"]

class PagoIniciarRequest(BaseModel):
    reserva_id: int = Field(gt=0, description="ID de la reserva en estado Pendiente de pago")
    metodo: MetodoPago = "pix"

class PagoResponse(BaseModel):
    id: int
    reserva_id: int
    monto: float
    moneda: str
    metodo: str
    estado: str
    referencia_externa: Optional[str] = None
    fecha_creacion: datetime
    fecha_actualizacion: datetime
    fecha_pago: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

class PagoIniciarResponse(BaseModel):
    pago: PagoResponse
    estado_reserva: str
    url_checkout: Optional[str] = None
    codigo_pix: Optional[str] = None

class WebhookPagoPayload(BaseModel):
    referencia_externa: str = Field(min_length=1)
    estado_pasarela: Optional[str] = None
    evento_id: Optional[str] = None