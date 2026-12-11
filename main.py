from datetime import datetime, timezone
from typing import List, Optional
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Depends, status, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import select, extract, delete
from sqlalchemy.exc import SQLAlchemyError
import bcrypt

load_dotenv()

# Importaciones de módulos locales
from DATABASE_BARBERIA import engine, Base, get_db
import MODELS_BARBERIA
import SCHEMAS
from FUNCION_BARBERIA import (
    obtener_coordenadas,
    validar_y_crear_reserva,
    iniciar_pago_reserva,
    procesar_webhook_pago,
    sincronizar_estado_pago_reserva,
    procesar_cancelacion_reserva,
    filtrar_barberos_por_cercania,
    registrar_cliente as fn_registrar_cliente,
    autenticar_cliente as fn_autenticar_cliente,
    solicitar_recuperacion_cliente as fn_solicitar_recuperacion_cliente,
    restablecer_password_cliente as fn_restablecer_password_cliente,
    registrar_barbero as fn_registrar_barbero,
    autenticar_barbero as fn_autenticar_barbero,
    solicitar_recuperacion_barbero as fn_solicitar_recuperacion_barbero,
    restablecer_password_barbero as fn_restablecer_password_barbero,
    crear_y_enviar_codigo_confirmacion as fn_crear_y_enviar_codigo_confirmacion,
    verificar_codigo_confirmacion as fn_verificar_codigo_confirmacion,
    enviar_codigo_por_canal as fn_enviar_codigo_por_canal,
)

# --------------------------------------------------------------------------
# CONFIGURACIÓN DE HASHING
# --------------------------------------------------------------------------
def hash_password(password: str) -> str:
    if not isinstance(password, str):
        password = str(password)
    pwd_bytes = password[:72].encode('utf-8')
    hashed = bcrypt.hashpw(pwd_bytes, bcrypt.gensalt())
    return hashed.decode('utf-8')

def verify_password(plain_password: str, hashed_password: str) -> bool:
    if not hashed_password:
        return False
    if not isinstance(plain_password, str):
        plain_password = str(plain_password)
    pwd_bytes = plain_password[:72].encode('utf-8')
    try:
        return bcrypt.checkpw(pwd_bytes, hashed_password.encode('utf-8'))
    except Exception:
        return False


# --------------------------------------------------------------------------
# ESQUEMAS LOCALES PARA CÓDIGOS DE CONFIRMACIÓN
# --------------------------------------------------------------------------
class EnviarCodigoConfirmacionRequest(BaseModel):
    canal: str
    destino: str
    proposito: str = "registro"
    cliente_id: Optional[int] = None
    barbero_id: Optional[int] = None
    nombre: Optional[str] = ""


class VerificarCodigoConfirmacionRequest(BaseModel):
    canal: str
    destino: str
    codigo: str
    proposito: str = "registro"


def _resolver_destino_confirmacion(
    canal: str,
    destino_confirmacion: Optional[str],
    email: Optional[str] = None,
    telefono: Optional[str] = None,
) -> str:
    destino_explicito = (destino_confirmacion or "").strip()
    if destino_explicito:
        return destino_explicito
    canal_norm = (canal or "").strip().lower()
    if canal_norm == "gmail":
        return (email or "").strip()
    if canal_norm == "whatsapp":
        return (telefono or "").strip()
    if canal_norm == "messenger":
        return ""
    return ""


# --------------------------------------------------------------------------
# INICIALIZACIÓN DE FASTAPI Y CORS
# --------------------------------------------------------------------------
app = FastAPI(
    title="B STYLES API",
    description="Backend oficial de gestión y reservas para B STYLES",
    version="2.4.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

Base.metadata.create_all(bind=engine)


# --------------------------------------------------------------------------
# RUTA RAÍZ Y ESTADÍSTICAS
# --------------------------------------------------------------------------
@app.get("/api-status")
def read_root():
    return {"status": "online", "message": "B STYLES API conectada a MySQL exitosamente"}

@app.get("/api/estadisticas")
def obtener_estadisticas(db: Session = Depends(get_db)):
    total_clientes = db.query(MODELS_BARBERIA.Cliente).count()
    total_barberos = db.query(MODELS_BARBERIA.Barbero).count()
    return {
        "clientes": total_clientes,
        "barberos": total_barberos
    }


# --------------------------------------------------------------------------
# ENDPOINTS DE CÓDIGOS DE CONFIRMACIÓN (GMAIL, WHATSAPP, MESSENGER)
# --------------------------------------------------------------------------
@app.post("/confirmacion/enviar", status_code=status.HTTP_201_CREATED)
def enviar_codigo_confirmacion(
    payload: EnviarCodigoConfirmacionRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    try:
        registro, codigo_plano = fn_crear_y_enviar_codigo_confirmacion(
            db=db,
            canal=payload.canal,
            destino=payload.destino,
            proposito=payload.proposito,
            cliente_id=payload.cliente_id,
            barbero_id=payload.barbero_id,
            nombre=payload.nombre or "",
            minutos_validez=10,
            enviar_ahora=False,
        )
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    background_tasks.add_task( 
        fn_enviar_codigo_por_canal,
        registro.canal,
        registro.destino,
        codigo_plano,
        payload.nombre or "",
        10,
    )

    return {
        "mensaje": f"Código de confirmación enviado por {registro.canal}.",
        "canal": registro.canal,
        "destino": registro.destino,
        "expira_en": registro.expira_en.isoformat(),
    }


@app.post("/confirmacion/verificar")
def confirmar_codigo(
    payload: VerificarCodigoConfirmacionRequest,
    db: Session = Depends(get_db)
):
    try:
        registro = fn_verificar_codigo_confirmacion(
            db=db,
            canal=payload.canal,
            destino=payload.destino,
            codigo=payload.codigo,
            proposito=payload.proposito,
        )
        return {
            "mensaje": "Código verificado correctamente.",
            "estado": registro.estado,
            "cliente_id": registro.cliente_id,
            "barbero_id": registro.barbero_id,
            "verificado_en": registro.verificado_en.isoformat() if registro.verificado_en else None,
        }
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


# --------------------------------------------------------------------------
# ENDPOINTS DE AUTENTICACIÓN Y GESTIÓN DE BARBEROS
# --------------------------------------------------------------------------
@app.post("/barberos/", response_model=SCHEMAS.BarberoResponse, status_code=status.HTTP_201_CREATED)
def registrar_barbero(
    barbero_data: SCHEMAS.BarberoCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    try:
        nuevo_barbero = fn_registrar_barbero(db, barbero_data)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )

    dias_default = [
        ("Lunes", True), ("Martes", True), ("Miércoles", True),
        ("Jueves", True), ("Viernes", True), ("Sábado", True), ("Domingo", False)
    ]
    for dia_nombre, activo in dias_default:
        db.add(MODELS_BARBERIA.DiaLaboralBarbero(
            barbero_id=nuevo_barbero.id,
            dia_semana=dia_nombre,
            activo=activo
        ))

    db.commit()
    db.refresh(nuevo_barbero)

    destino = _resolver_destino_confirmacion(
        canal=barbero_data.canal_confirmacion,
        destino_confirmacion=barbero_data.destino_confirmacion,
        email=nuevo_barbero.email,
        telefono=nuevo_barbero.telefono,
    )
    if destino:
        registro_otp, codigo_plano = fn_crear_y_enviar_codigo_confirmacion(
            db=db,
            canal=barbero_data.canal_confirmacion,
            destino=destino,
            proposito="registro",
            barbero_id=nuevo_barbero.id,
            nombre=nuevo_barbero.nombre,
            minutos_validez=10,
            enviar_ahora=False,
        )
        background_tasks.add_task(
            fn_enviar_codigo_por_canal,
            registro_otp.canal,
            registro_otp.destino,
            codigo_plano,
            nuevo_barbero.nombre,
            10,
        )

    return nuevo_barbero


@app.post("/barberos/login", response_model=SCHEMAS.BarberoResponse)
def login_barbero(credenciales: SCHEMAS.BarberoLogin, db: Session = Depends(get_db)):
    try:
        return fn_autenticar_barbero(db, credenciales)
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(e)
        )


@app.post("/barberos/forgot-password")
def forgot_password_barbero(payload: SCHEMAS.RecuperarPasswordBarberoRequest, db: Session = Depends(get_db)):
    fn_solicitar_recuperacion_barbero(db, payload.telefono)
    return {
        "mensaje": "Si el teléfono está registrado, enviaremos un código de recuperación válido por 15 minutos."
    }


@app.post("/barberos/reset-password")
def reset_password_barbero(payload: SCHEMAS.RestablecerPasswordBarberoRequest, db: Session = Depends(get_db)):
    try:
        fn_restablecer_password_barbero(db, payload.telefono, payload.codigo, payload.nueva_password)
        return {"mensaje": "Contraseña actualizada correctamente."}
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )


@app.get("/barberos/cercanos/", response_model=List[SCHEMAS.BarberoResponse])
def buscar_barberos_cercanos(lat: float, lon: float, radio: float = 5.0, db: Session = Depends(get_db)):
    try:
        barberos = filtrar_barberos_por_cercania(db, lat, lon, radio)
        return barberos
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.get("/barberos/{barbero_id}", response_model=SCHEMAS.BarberoResponse)
def obtener_barbero(barbero_id: int, db: Session = Depends(get_db)):
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero)
        .options(
            joinedload(MODELS_BARBERIA.Barbero.servicios_ofrecidos).joinedload(MODELS_BARBERIA.BarberoServicio.servicio),
            joinedload(MODELS_BARBERIA.Barbero.dias_laborales),
            joinedload(MODELS_BARBERIA.Barbero.galeria_fotos)
        )
        .where(MODELS_BARBERIA.Barbero.id == barbero_id)
    )
    if not barbero:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barbero no encontrado.")
    return barbero


@app.put("/barberos/{barbero_id}", response_model=SCHEMAS.BarberoResponse)
def actualizar_configuracion_barbero(
    barbero_id: int,
    config: SCHEMAS.BarberoConfigUpdate,
    db: Session = Depends(get_db)
):
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero)
        .where(MODELS_BARBERIA.Barbero.id == barbero_id)
    )
    if not barbero:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barbero no encontrado.")

    campos_enviados = config.model_dump(exclude_unset=True) if hasattr(config, "model_dump") else config.dict(exclude_unset=True)

    if "email" in campos_enviados:
        barbero.email = config.email.strip().lower() if config.email else None

    if "direccion" in campos_enviados:
        barbero.direccion = config.direccion
        if config.direccion:
            lat, lon = obtener_coordenadas(config.direccion)
            if lat and lon:
                barbero.latitud = lat
                barbero.longitud = lon

    if "foto_perfil" in campos_enviados:
        barbero.foto_perfil = config.foto_perfil

    if "hora_inicio" in campos_enviados and config.hora_inicio is not None:
        barbero.hora_inicio = config.hora_inicio

    if "hora_fin" in campos_enviados and config.hora_fin is not None:
        barbero.hora_fin = config.hora_fin

    if "almuerzo_inicio" in campos_enviados:
        barbero.almuerzo_inicio = config.almuerzo_inicio

    if "almuerzo_fin" in campos_enviados:
        barbero.almuerzo_fin = config.almuerzo_fin

    if config.dias_laborales is not None:
        db.execute(
            delete(MODELS_BARBERIA.DiaLaboralBarbero).where(
                MODELS_BARBERIA.DiaLaboralBarbero.barbero_id == barbero_id
            )
        )
        for d in config.dias_laborales:
            db.add(MODELS_BARBERIA.DiaLaboralBarbero(
                barbero_id=barbero_id,
                dia_semana=d.dia_semana,
                activo=d.activo
            ))

    if config.servicios is not None:
        servicios_actuales = db.scalars(
            select(MODELS_BARBERIA.BarberoServicio)
            .options(joinedload(MODELS_BARBERIA.BarberoServicio.servicio))
            .where(MODELS_BARBERIA.BarberoServicio.barbero_id == barbero_id)
        ).unique().all()

        actuales_por_nombre = {}
        for sb in servicios_actuales:
            nombre_actual = sb.servicio.nombre if sb.servicio else ""
            if nombre_actual:
                actuales_por_nombre[nombre_actual.strip().lower()] = sb

        nombres_enviados = set()

        for s in config.servicios:
            servicio_id = s.servicio_id
            nombre_limpio = s.nombre.strip() if s.nombre else ""

            if not servicio_id and nombre_limpio:
                servicio_global = db.scalar(
                    select(MODELS_BARBERIA.Servicio).where(
                        MODELS_BARBERIA.Servicio.nombre.ilike(nombre_limpio)
                    )
                )
                if not servicio_global:
                    servicio_global = MODELS_BARBERIA.Servicio(nombre=nombre_limpio)
                    db.add(servicio_global)
                    db.flush()
                servicio_id = servicio_global.id

            if not nombre_limpio and servicio_id:
                servicio_obj = db.scalar(
                    select(MODELS_BARBERIA.Servicio).where(MODELS_BARBERIA.Servicio.id == servicio_id)
                )
                if servicio_obj and servicio_obj.nombre:
                    nombre_limpio = servicio_obj.nombre.strip()

            clave_nombre = nombre_limpio.lower() if nombre_limpio else ""
            if clave_nombre:
                nombres_enviados.add(clave_nombre)

            if clave_nombre and clave_nombre in actuales_por_nombre:
                sb_existente = actuales_por_nombre[clave_nombre]
                if servicio_id:
                    sb_existente.servicio_id = servicio_id
                sb_existente.precio = s.precio
                sb_existente.duracion_minutos = s.duracion_minutos
            elif servicio_id:
                db.add(MODELS_BARBERIA.BarberoServicio(
                    barbero_id=barbero_id,
                    servicio_id=servicio_id,
                    precio=s.precio,
                    duracion_minutos=s.duracion_minutos
                ))

        ids_sin_reservas_a_eliminar = []
        for clave_nombre, sb_antiguo in actuales_por_nombre.items():
            if clave_nombre not in nombres_enviados:
                tiene_reservas = db.scalar(
                    select(MODELS_BARBERIA.Reserva.id)
                    .where(MODELS_BARBERIA.Reserva.barbero_servicio_id == sb_antiguo.id)
                    .limit(1)
                )
                if tiene_reservas is None:
                    ids_sin_reservas_a_eliminar.append(sb_antiguo.id)

        if ids_sin_reservas_a_eliminar:
            db.execute(
                delete(MODELS_BARBERIA.BarberoServicio).where(
                    MODELS_BARBERIA.BarberoServicio.barbero_id == barbero_id,
                    MODELS_BARBERIA.BarberoServicio.id.in_(ids_sin_reservas_a_eliminar)
                )
            )

    if config.galeria_fotos is not None:
        db.execute(
            delete(MODELS_BARBERIA.GaleriaBarbero).where(
                MODELS_BARBERIA.GaleriaBarbero.barbero_id == barbero_id
            )
        )
        for img_url in config.galeria_fotos:
            db.add(MODELS_BARBERIA.GaleriaBarbero(
                barbero_id=barbero_id,
                imagen_url=img_url
            ))

    db.commit()

    barbero_actualizado = db.scalar(
        select(MODELS_BARBERIA.Barbero)
        .options(
            joinedload(MODELS_BARBERIA.Barbero.servicios_ofrecidos).joinedload(MODELS_BARBERIA.BarberoServicio.servicio),
            joinedload(MODELS_BARBERIA.Barbero.dias_laborales),
            joinedload(MODELS_BARBERIA.Barbero.galeria_fotos)
        )
        .execution_options(populate_existing=True)
        .where(MODELS_BARBERIA.Barbero.id == barbero_id)
    )
    return barbero_actualizado


@app.get("/barberos/{barbero_id}/reservas", response_model=List[SCHEMAS.ReservaResponse])
def listar_reservas_barbero(
    barbero_id: int,
    mes: Optional[int] = None,
    anio: Optional[int] = None,
    db: Session = Depends(get_db)
):
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.id == barbero_id)
    )
    if not barbero:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barbero no encontrado.")

    stmt = select(MODELS_BARBERIA.Reserva).where(MODELS_BARBERIA.Reserva.barbero_id == barbero_id)
    if mes is not None:
        stmt = stmt.where(extract("month", MODELS_BARBERIA.Reserva.fecha_hora_inicio) == mes)
    if anio is not None:
        stmt = stmt.where(extract("year", MODELS_BARBERIA.Reserva.fecha_hora_inicio) == anio)

    stmt = stmt.order_by(MODELS_BARBERIA.Reserva.fecha_hora_inicio.asc())
    return db.scalars(stmt).all()


@app.get("/barberos/{barbero_id}/pagos")
def listar_pagos_barbero(barbero_id: int, db: Session = Depends(get_db)):
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.id == barbero_id)
    )
    if not barbero:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barbero no encontrado.")

    pagos = db.scalars(
        select(MODELS_BARBERIA.Pago)
        .join(MODELS_BARBERIA.Reserva, MODELS_BARBERIA.Pago.reserva_id == MODELS_BARBERIA.Reserva.id)
        .options(
            joinedload(MODELS_BARBERIA.Pago.reserva).joinedload(MODELS_BARBERIA.Reserva.cliente)
        )
        .where(MODELS_BARBERIA.Reserva.barbero_id == barbero_id)
        .order_by(MODELS_BARBERIA.Pago.fecha_creacion.desc())
    ).unique().all()

    resultado = []
    for p in pagos:
        cliente = p.reserva.cliente if p.reserva else None
        resultado.append({
            "id": p.id,
            "reserva_id": p.reserva_id,
            "cliente_id": p.reserva.cliente_id if p.reserva else None,
            "cliente_nombre": cliente.nombre if cliente else f"Cliente #{p.reserva.cliente_id if p.reserva else ''}",
            "metodo": p.metodo,
            "monto": p.monto,
            "moneda": p.moneda,
            "estado": p.estado,
            "referencia_externa": p.referencia_externa,
            "fecha_creacion": p.fecha_creacion.isoformat() if p.fecha_creacion else None,
            "fecha_pago": p.fecha_pago.isoformat() if p.fecha_pago else None,
            "fecha_hora_inicio": p.reserva.fecha_hora_inicio.isoformat() if (p.reserva and p.reserva.fecha_hora_inicio) else None
        })
    return resultado


# --------------------------------------------------------------------------
# ENDPOINTS DE CLIENTES Y RESERVAS
# --------------------------------------------------------------------------
@app.post("/auth/register", response_model=SCHEMAS.ClienteResponse, status_code=status.HTTP_201_CREATED)
def registrar_cliente(
    cliente_data: SCHEMAS.ClienteCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    try:
        nuevo_cliente = fn_registrar_cliente(db, cliente_data)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    destino = _resolver_destino_confirmacion(
        canal=cliente_data.canal_confirmacion,
        destino_confirmacion=cliente_data.destino_confirmacion,
        email=nuevo_cliente.email,
        telefono=nuevo_cliente.telefono,
    )
    if destino:
        registro_otp, codigo_plano = fn_crear_y_enviar_codigo_confirmacion(
            db=db,
            canal=cliente_data.canal_confirmacion,
            destino=destino,
            proposito="registro",
            cliente_id=nuevo_cliente.id,
            nombre=nuevo_cliente.nombre,
            minutos_validez=10,
            enviar_ahora=False,
        )
        background_tasks.add_task(
            fn_enviar_codigo_por_canal,
            registro_otp.canal,
            registro_otp.destino,
            codigo_plano,
            nuevo_cliente.nombre,
            10,
        )

    return nuevo_cliente


@app.post("/auth/login", response_model=SCHEMAS.ClienteResponse)
def login_cliente(credenciales: SCHEMAS.ClienteLogin, db: Session = Depends(get_db)):
    try:
        return fn_autenticar_cliente(db, credenciales)
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


@app.post("/auth/forgot-password")
def forgot_password_cliente(payload: SCHEMAS.RecuperarPasswordClienteRequest, db: Session = Depends(get_db)):
    fn_solicitar_recuperacion_cliente(db, payload.email)
    return {
        "mensaje": "Si el correo está registrado, enviaremos un código de recuperación válido por 15 minutos."
    }


@app.post("/auth/reset-password")
def reset_password_cliente(payload: SCHEMAS.RestablecerPasswordClienteRequest, db: Session = Depends(get_db)):
    try:
        fn_restablecer_password_cliente(db, payload.email, payload.codigo, payload.nueva_password)
        return {"mensaje": "Contraseña actualizada correctamente."}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/reservas/", response_model=SCHEMAS.ReservaResponse, status_code=status.HTTP_201_CREATED)
def crear_reserva(reserva_data: SCHEMAS.ReservaCreate, db: Session = Depends(get_db)):
    try:
        nueva_reserva = validar_y_crear_reserva(db, reserva_data)
        return nueva_reserva
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error de base de datos al registrar la reserva: {str(e)}")
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error inesperado al registrar la reserva: {str(e)}")


@app.get("/clientes/{cliente_id}/reservas")
def listar_reservas_cliente(cliente_id: int, db: Session = Depends(get_db)):
    stmt = (
        select(MODELS_BARBERIA.Reserva)
        .where(MODELS_BARBERIA.Reserva.cliente_id == cliente_id)
        .order_by(MODELS_BARBERIA.Reserva.fecha_hora_inicio.asc())
    )
    reservas = db.scalars(stmt).all()
    resultado = []
    for r in reservas:
        resultado.append({
            "id": r.id,
            "cliente_id": r.cliente_id,
            "barbero_id": r.barbero_id,
            "barbero_nombre": r.barbero.nombre if r.barbero else "Barbero B Styles",
            "barberia_direccion": r.barbero.direccion if r.barbero else "",
            "servicio_nombre": r.barbero_servicio.servicio.nombre if (r.barbero_servicio and r.barbero_servicio.servicio) else "Servicio",
            "fecha_hora_inicio": r.fecha_hora_inicio.isoformat(),
            "fecha_hora_fin": r.fecha_hora_fin.isoformat(),
            "precio_cobrado": r.precio_cobrado,
            "estado": r.estado
        })
    return resultado


@app.put("/reservas/{reserva_id}/cancelar", response_model=SCHEMAS.ReservaResponse)
def cancelar_reserva(
    reserva_id: int,
    body: SCHEMAS.CancelarReservaRequest,
    db: Session = Depends(get_db)
):
    try:
        reserva_cancelada = procesar_cancelacion_reserva(db, reserva_id, body.telefono)
        return reserva_cancelada
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.patch("/reservas/{reserva_id}/estado")
def actualizar_estado_reserva(
    reserva_id: int,
    body: SCHEMAS.ReservaEstadoUpdate,
    db: Session = Depends(get_db)
):
    reserva = db.scalar(
        select(MODELS_BARBERIA.Reserva).where(MODELS_BARBERIA.Reserva.id == reserva_id)
    )
    if not reserva:
        raise HTTPException(status_code=404, detail="Reserva no encontrada.")
    reserva.estado = body.estado
    db.commit()
    db.refresh(reserva)
    return {"id": reserva.id, "estado": reserva.estado}


# --------------------------------------------------------------------------
# ENDPOINTS DE PAGOS ONLINE Y WEBHOOK
# --------------------------------------------------------------------------
@app.post("/pagos/iniciar", response_model=SCHEMAS.PagoIniciarResponse, status_code=status.HTTP_201_CREATED)
def iniciar_pago(datos_pago: SCHEMAS.PagoIniciarRequest, db: Session = Depends(get_db)):
    try:
        return iniciar_pago_reserva(db, datos_pago)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@app.post("/pagos/webhook")
def recibir_webhook_pago(payload: SCHEMAS.WebhookPagoPayload, db: Session = Depends(get_db)):
    try:
        pago, reserva = procesar_webhook_pago(db, payload)
        return {
            "status": "ok",
            "pago_id": pago.id,
            "estado_pago": pago.estado,
            "reserva_id": reserva.id,
            "estado_reserva": reserva.estado,
            "fecha_pago": pago.fecha_pago.isoformat() if pago.fecha_pago else None
        }
    except ValueError as e:
        mensaje = str(e)
        codigo_estado = (
            status.HTTP_404_NOT_FOUND
            if "no encontrado" in mensaje.lower() or "no encontrada" in mensaje.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=codigo_estado, detail=mensaje)


@app.get("/pagos/confirmar-retorno")
def confirmar_retorno_pago(
    referencia_externa: Optional[str] = None,
    preference_id: Optional[str] = None,
    payment_id: Optional[str] = None,
    collection_id: Optional[str] = None,
    reserva_id: Optional[int] = None,
    estado_pago: Optional[str] = None,
    collection_status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    ref = (referencia_externa or preference_id or payment_id or collection_id or "").strip()

    pago_obj = None
    if ref:
        pago_obj = db.scalar(
            select(MODELS_BARBERIA.Pago).where(MODELS_BARBERIA.Pago.referencia_externa == ref)
        )
    if not pago_obj and reserva_id is not None:
        pago_obj = db.scalar(
            select(MODELS_BARBERIA.Pago)
            .where(MODELS_BARBERIA.Pago.reserva_id == reserva_id)
            .order_by(MODELS_BARBERIA.Pago.id.desc())
        )
        if pago_obj and pago_obj.referencia_externa:
            ref = pago_obj.referencia_externa

    if not ref and not pago_obj:
        raise HTTPException(status_code=400, detail="Falta la referencia del pago o el ID de la reserva.")

    pago = pago_obj
    reserva = db.scalar(
        select(MODELS_BARBERIA.Reserva).where(MODELS_BARBERIA.Reserva.id == pago.reserva_id)
    ) if pago else None

    if not pago or not reserva:
        raise HTTPException(status_code=404, detail="Pago o reserva no encontrados.")

    estado_retorno = (estado_pago or collection_status or "approved").strip().lower()
    payload = SCHEMAS.WebhookPagoPayload(
        referencia_externa=pago.referencia_externa,
        estado_pasarela=estado_retorno
    )

    try:
        pago, reserva = procesar_webhook_pago(db, payload)
    except ValueError:
        if estado_retorno != "approved":
            raise HTTPException(status_code=400, detail="No se pudo verificar el estado en Mercado Pago.")

    if estado_retorno in ("approved", "aprobado", "paid") and pago.estado != "aprobado":
        pago.estado = "aprobado"
        pago.fecha_pago = datetime.now(timezone.utc)
        reserva.estado = "Confirmada"
        db.commit()
        db.refresh(pago)
        db.refresh(reserva)

    return {
        "status": "ok",
        "pago_id": pago.id,
        "estado_pago": pago.estado,
        "reserva_id": reserva.id,
        "estado_reserva": reserva.estado,
        "fecha_pago": pago.fecha_pago.isoformat() if pago.fecha_pago else None
    }


@app.get("/pagos/reserva/{reserva_id}", response_model=SCHEMAS.PagoResponse)
def consultar_pago_reserva(reserva_id: int, db: Session = Depends(get_db)):
    pago = sincronizar_estado_pago_reserva(db, reserva_id)
    if not pago:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No existe pago registrado para esta reserva.")
    return pago


# --------------------------------------------------------------------------
# VISTA CLIENTE: LISTAR TODOS LOS BARBEROS REGISTRADOS
# --------------------------------------------------------------------------
@app.get("/clientes/barberos")
def listar_todos_los_barberos(db: Session = Depends(get_db)):
    barberos = db.scalars(
        select(MODELS_BARBERIA.Barbero)
        .options(
            joinedload(MODELS_BARBERIA.Barbero.servicios_ofrecidos).joinedload(MODELS_BARBERIA.BarberoServicio.servicio),
            joinedload(MODELS_BARBERIA.Barbero.dias_laborales),
            joinedload(MODELS_BARBERIA.Barbero.galeria_fotos)
        )
    ).unique().all()

    resultado = []
    for barbero in barberos:
        inicio_str = barbero.hora_inicio.strftime("%H:%M") if barbero.hora_inicio else "09:00"
        fin_str = barbero.hora_fin.strftime("%H:%M") if barbero.hora_fin else "19:00"
        texto_horario = f"Horario: {inicio_str} - {fin_str}"
        if barbero.almuerzo_inicio and barbero.almuerzo_fin:
            texto_horario += f" (Almuerzo: {barbero.almuerzo_inicio.strftime('%H:%M')} - {barbero.almuerzo_fin.strftime('%H:%M')})"

        resultado.append({
            "id": barbero.id,
            "nombre": barbero.nombre,
            "telefono": barbero.telefono,
            "foto_perfil": barbero.foto_perfil if barbero.foto_perfil else "",
            "direccion": barbero.direccion,
            "lat": barbero.latitud,
            "lng": barbero.longitud,
            "horario": texto_horario,
            "hora_inicio": inicio_str,
            "hora_fin": fin_str,
            "almuerzo_inicio": barbero.almuerzo_inicio.strftime("%H:%M") if barbero.almuerzo_inicio else None,
            "almuerzo_fin": barbero.almuerzo_fin.strftime("%H:%M") if barbero.almuerzo_fin else None,
            "dias_laborales": [{"dia": d.dia_semana, "activo": d.activo} for d in barbero.dias_laborales],
            "servicios": [
                {
                    "id": bs.id,
                    "nombre": bs.servicio.nombre if bs.servicio else "Servicio",
                    "precio": bs.precio,
                    "duracion": f"{bs.duracion_minutos} min",
                    "duracion_minutos": bs.duracion_minutos
                } for bs in barbero.servicios_ofrecidos
            ],
            "galeria": [g.imagen_url for g in barbero.galeria_fotos]
        })
    return resultado


# --------------------------------------------------------------------------
# VISTA CLIENTE: CONSULTAR PERFIL DETALLADO DEL BARBERO
# --------------------------------------------------------------------------
@app.get("/clientes/barberos/{barbero_id}/perfil")
def obtener_perfil_barbero_para_cliente(barbero_id: int, db: Session = Depends(get_db)):
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero)
        .options(
            joinedload(MODELS_BARBERIA.Barbero.servicios_ofrecidos).joinedload(MODELS_BARBERIA.BarberoServicio.servicio),
            joinedload(MODELS_BARBERIA.Barbero.dias_laborales),
            joinedload(MODELS_BARBERIA.Barbero.galeria_fotos)
        )
        .where(MODELS_BARBERIA.Barbero.id == barbero_id)
    )
    if not barbero:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Barbero no encontrado.")
    return barbero


# --------------------------------------------------------------------------
# ARCHIVOS ESTÁTICOS (AL FINAL PARA NO TAPAR RUTAS DE LA API)
# --------------------------------------------------------------------------
app.mount("/", StaticFiles(directory=".", html=True), name="static")