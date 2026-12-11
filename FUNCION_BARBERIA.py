import os
import re
import secrets
import smtplib
import unicodedata
import uuid
from datetime import timedelta, datetime, timezone
from email.message import EmailMessage
from dotenv import load_dotenv
import bcrypt
from geopy.geocoders import Nominatim
from geopy.distance import geodesic
import requests
from sqlalchemy.orm import Session
from sqlalchemy import select, func, or_, update
import MODELS_BARBERIA, SCHEMAS
from typing import Optional

load_dotenv()

geolocator = Nominatim(user_agent="barberia_app_v2")


def _normalizar_telefono(telefono: str) -> str:
    return re.sub(r"\D", "", telefono or "")


def _normalizar_email(email: str) -> str:
    return (email or "").strip().lower()


def _normalizar_destino(canal: str, destino: str) -> str:
    canal_norm = (canal or "").strip().lower()
    if canal_norm == "gmail":
        return _normalizar_email(destino)
    if canal_norm == "whatsapp":
        return _normalizar_telefono(destino)
    return (destino or "").strip()


def hashear_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verificar_password(password_plano: str, password_hash: str) -> bool:
    if not password_plano or not password_hash:
        return False
    return bcrypt.checkpw(password_plano.encode("utf-8"), password_hash.encode("utf-8"))


def generar_codigo_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def _enviar_codigo_recuperacion_email(destino_email: str, codigo: str, nombre: str = ""):
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    smtp_from = os.getenv("SMTP_FROM", smtp_user).strip()

    if not smtp_host or not smtp_user or not smtp_password or not smtp_from:
        return

    mensaje = EmailMessage()
    mensaje["Subject"] = "B STYLES - Código de recuperación de cuenta"
    mensaje["From"] = smtp_from
    mensaje["To"] = destino_email
    saludo = f"Hola {nombre}," if nombre else "Hola,"
    mensaje.set_content(
        f"{saludo}\n\n"
        f"Tu código de recuperación para B STYLES es: {codigo}\n"
        f"Este código expira en 15 minutos.\n\n"
        f"Si no solicitaste este cambio, ignora este mensaje."
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as servidor:
        servidor.starttls()
        servidor.login(smtp_user, smtp_password)
        servidor.send_message(mensaje)


def _enviar_codigo_confirmacion_gmail(
    destino_email: str, codigo: str, nombre: str = "", minutos_validez: int = 10
):
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    smtp_from = os.getenv("SMTP_FROM", smtp_user).strip()

    if not smtp_host or not smtp_user or not smtp_password or not smtp_from:
        raise ValueError("Falta configurar las credenciales SMTP en el entorno.")

    mensaje = EmailMessage()
    mensaje["Subject"] = "B STYLES - Código de confirmación"
    mensaje["From"] = smtp_from
    mensaje["To"] = destino_email
    saludo = f"Hola {nombre}," if nombre else "Hola,"
    mensaje.set_content(
        f"{saludo}\n\n"
        f"Tu código de confirmación para B STYLES es: {codigo}\n"
        f"Este código expira en {minutos_validez} minutos.\n\n"
        f"Si no solicitaste este código, ignora este mensaje."
    )

    with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as servidor:
        servidor.starttls()
        servidor.login(smtp_user, smtp_password)
        servidor.send_message(mensaje)


def _enviar_codigo_confirmacion_whatsapp(destino_telefono: str, codigo: str):
    token = os.getenv("WHATSAPP_TOKEN", "").strip()
    phone_number_id = os.getenv("WHATSAPP_PHONE_NUMBER_ID", "").strip()
    template_name = os.getenv("WHATSAPP_TEMPLATE_NAME", "codigo_confirmacion").strip()
    language_code = os.getenv("WHATSAPP_TEMPLATE_LANG", "es").strip()

    if not token or not phone_number_id:
        raise ValueError("Falta configurar WHATSAPP_TOKEN o WHATSAPP_PHONE_NUMBER_ID en el entorno.")

    telefono_limpio = _normalizar_telefono(destino_telefono)
    if not telefono_limpio:
        raise ValueError("Número de teléfono inválido para WhatsApp.")

    url = f"https://graph.facebook.com/v21.0/{phone_number_id}/messages"
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": telefono_limpio,
        "type": "template",
        "template": {
            "name": template_name,
            "language": {"code": language_code},
            "components": [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": codigo}],
                },
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": codigo}],
                },
            ],
        },
    }

    resp = requests.post(url, json=payload, headers=headers, timeout=15)
    if resp.status_code not in (200, 201):
        raise ValueError(f"Error al enviar código por WhatsApp: {resp.text}")


def _enviar_codigo_confirmacion_messenger(
    destino_psid: str, codigo: str, nombre: str = "", minutos_validez: int = 10
):
    page_token = os.getenv("MESSENGER_PAGE_ACCESS_TOKEN", "").strip()
    if not page_token:
        raise ValueError("Falta configurar MESSENGER_PAGE_ACCESS_TOKEN en el entorno.")

    psid = (destino_psid or "").strip()
    if not psid:
        raise ValueError("Identificador PSID de Messenger inválido.")

    saludo = f"Hola {nombre}, " if nombre else "Hola, "
    texto = (
        f"{saludo}tu código de confirmación para B STYLES es: {codigo}. "
        f"Expira en {minutos_validez} minutos."
    )

    url = "https://graph.facebook.com/v21.0/me/messages"
    params = {"access_token": page_token}
    payload = {
        "recipient": {"id": psid},
        "messaging_type": "RESPONSE",
        "message": {"text": texto},
    }

    resp = requests.post(url, params=params, json=payload, timeout=15)
    if resp.status_code not in (200, 201):
        raise ValueError(f"Error al enviar código por Messenger: {resp.text}")


def enviar_codigo_por_canal(
    canal: str, destino: str, codigo: str, nombre: str = "", minutos_validez: int = 10
):
    canal_norm = (canal or "").strip().lower()
    if canal_norm == "gmail":
        _enviar_codigo_confirmacion_gmail(destino, codigo, nombre, minutos_validez)
    elif canal_norm == "whatsapp":
        _enviar_codigo_confirmacion_whatsapp(destino, codigo)
    elif canal_norm == "messenger":
        _enviar_codigo_confirmacion_messenger(destino, codigo, nombre, minutos_validez)
    else:
        raise ValueError("Canal de confirmación no soportado. Usa 'gmail', 'whatsapp' o 'messenger'.")


def crear_y_enviar_codigo_confirmacion(
    db: Session,
    canal: str,
    destino: str,
    proposito: str = "registro",
    cliente_id: Optional[int] = None,
    barbero_id: Optional[int] = None,
    nombre: str = "",
    minutos_validez: int = 10,
    enviar_ahora: bool = True,
) -> tuple[MODELS_BARBERIA.CodigoConfirmacion, str]:
    canal_norm = (canal or "").strip().lower()
    if canal_norm not in ("gmail", "whatsapp", "messenger"):
        raise ValueError("Canal de confirmación inválido. Debe ser 'gmail', 'whatsapp' o 'messenger'.")

    destino_norm = _normalizar_destino(canal_norm, destino)

    if not destino_norm:
        raise ValueError("El destino para enviar el código de confirmación es obligatorio.")

    proposito_norm = (proposito or "registro").strip().lower()

    db.execute(
        update(MODELS_BARBERIA.CodigoConfirmacion)
        .where(
            MODELS_BARBERIA.CodigoConfirmacion.canal == canal_norm,
            MODELS_BARBERIA.CodigoConfirmacion.destino == destino_norm,
            MODELS_BARBERIA.CodigoConfirmacion.proposito == proposito_norm,
            MODELS_BARBERIA.CodigoConfirmacion.estado == "pendiente",
        )
        .values(estado="anulado")
    )

    codigo = generar_codigo_otp()
    ahora = datetime.now(timezone.utc)
    nuevo_codigo = MODELS_BARBERIA.CodigoConfirmacion(
        cliente_id=cliente_id,
        barbero_id=barbero_id,
        canal=canal_norm,
        destino=destino_norm,
        codigo_hash=hashear_password(codigo),
        proposito=proposito_norm,
        intentos_fallidos=0,
        max_intentos=5,
        estado="pendiente",
        expira_en=ahora + timedelta(minutes=minutos_validez),
        creado_en=ahora,
    )
    db.add(nuevo_codigo)
    db.commit()
    db.refresh(nuevo_codigo)

    if enviar_ahora:
        enviar_codigo_por_canal(canal_norm, destino_norm, codigo, nombre, minutos_validez)

    return nuevo_codigo, codigo


def verificar_codigo_confirmacion(
    db: Session,
    canal: str,
    destino: str,
    codigo: str,
    proposito: str = "registro",
) -> MODELS_BARBERIA.CodigoConfirmacion:
    canal_norm = (canal or "").strip().lower()
    destino_norm = _normalizar_destino(canal_norm, destino)

    proposito_norm = (proposito or "registro").strip().lower()
    codigo_limpio = (codigo or "").strip()

    if not destino_norm or not codigo_limpio:
        raise ValueError("Destino y código son obligatorios.")

    registro = db.scalar(
        select(MODELS_BARBERIA.CodigoConfirmacion)
        .where(
            MODELS_BARBERIA.CodigoConfirmacion.canal == canal_norm,
            MODELS_BARBERIA.CodigoConfirmacion.destino == destino_norm,
            MODELS_BARBERIA.CodigoConfirmacion.proposito == proposito_norm,
            MODELS_BARBERIA.CodigoConfirmacion.estado == "pendiente",
        )
        .order_by(MODELS_BARBERIA.CodigoConfirmacion.id.desc())
    )

    if not registro:
        raise ValueError("No hay un código pendiente válido para este destino.")

    ahora = datetime.now(timezone.utc)
    expiracion = _expiracion_en_utc(registro.expira_en)
    if not expiracion or ahora > expiracion:
        registro.estado = "expirado"
        db.commit()
        raise ValueError("El código de confirmación ha expirado. Solicita uno nuevo.")

    if registro.intentos_fallidos >= registro.max_intentos:
        registro.estado = "bloqueado"
        db.commit()
        raise ValueError("Se superó el límite de intentos permitidos. Solicita un nuevo código.")

    if not verificar_password(codigo_limpio, registro.codigo_hash):
        registro.intentos_fallidos += 1
        if registro.intentos_fallidos >= registro.max_intentos:
            registro.estado = "bloqueado"
        db.commit()
        raise ValueError("El código ingresado es incorrecto.")

    registro.estado = "verificado"
    registro.verificado_en = ahora

    if registro.cliente_id:
        cliente = db.scalar(
            select(MODELS_BARBERIA.Cliente).where(MODELS_BARBERIA.Cliente.id == registro.cliente_id)
        )
        if cliente and not cliente.activo:
            cliente.activo = True

    if registro.barbero_id:
        barbero = db.scalar(
            select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.id == registro.barbero_id)
        )
        if barbero and not barbero.activo:
            barbero.activo = True

    db.commit()
    db.refresh(registro)
    return registro


def _expiracion_en_utc(expira: Optional[datetime]) -> Optional[datetime]:
    if not expira:
        return None
    if expira.tzinfo is None:
        return expira.replace(tzinfo=timezone.utc)
    return expira


def registrar_cliente(db: Session, datos: SCHEMAS.ClienteCreate):
    email_norm = _normalizar_email(datos.email)
    telefono_norm = _normalizar_telefono(datos.telefono)

    if not email_norm or not telefono_norm:
        raise ValueError("El correo y el teléfono son obligatorios.")

    existente = db.scalar(
        select(MODELS_BARBERIA.Cliente).where(
            or_(
                func.lower(MODELS_BARBERIA.Cliente.email) == email_norm,
                MODELS_BARBERIA.Cliente.telefono == telefono_norm,
            )
        )
    )
    if existente:
        raise ValueError("Ya existe un cliente registrado con ese correo o teléfono.")

    nuevo_cliente = MODELS_BARBERIA.Cliente(
        nombre=datos.nombre.strip(),
        email=email_norm,
        telefono=telefono_norm,
        password_hash=hashear_password(datos.password),
        foto_perfil=datos.foto_perfil,
        activo=datos.activo if datos.activo is not None else False,
    )
    db.add(nuevo_cliente)
    db.commit()
    db.refresh(nuevo_cliente)
    return nuevo_cliente


def autenticar_cliente(db: Session, credenciales: SCHEMAS.ClienteLogin):
    email_norm = _normalizar_email(credenciales.email)
    cliente = db.scalar(
        select(MODELS_BARBERIA.Cliente).where(func.lower(MODELS_BARBERIA.Cliente.email) == email_norm)
    )
    if not cliente or not verificar_password(credenciales.password, cliente.password_hash):
        raise ValueError("Correo o contraseña incorrectos.")
    if not cliente.activo:
        raise ValueError("La cuenta de cliente está inactiva.")
    return cliente


def solicitar_recuperacion_cliente(db: Session, email: str) -> Optional[str]:
    email_norm = _normalizar_email(email)
    cliente = db.scalar(
        select(MODELS_BARBERIA.Cliente).where(func.lower(MODELS_BARBERIA.Cliente.email) == email_norm)
    )
    if not cliente or not cliente.activo:
        return None

    codigo = generar_codigo_otp()
    cliente.reset_token_hash = hashear_password(codigo)
    cliente.reset_token_expira = datetime.now(timezone.utc) + timedelta(minutes=15)
    db.commit()

    _enviar_codigo_recuperacion_email(cliente.email, codigo, cliente.nombre)
    return codigo


def restablecer_password_cliente(db: Session, email: str, codigo: str, nueva_password: str):
    email_norm = _normalizar_email(email)
    cliente = db.scalar(
        select(MODELS_BARBERIA.Cliente).where(func.lower(MODELS_BARBERIA.Cliente.email) == email_norm)
    )
    ahora = datetime.now(timezone.utc)
    expiracion = _expiracion_en_utc(cliente.reset_token_expira if cliente else None)

    if (
        not cliente
        or not cliente.activo
        or not cliente.reset_token_hash
        or not expiracion
        or ahora > expiracion
        or not verificar_password(codigo.strip(), cliente.reset_token_hash)
    ):
        raise ValueError("Código de recuperación inválido o expirado.")

    cliente.password_hash = hashear_password(nueva_password)
    cliente.reset_token_hash = None
    cliente.reset_token_expira = None
    db.commit()
    db.refresh(cliente)
    return cliente


def registrar_barbero(db: Session, datos: SCHEMAS.BarberoCreate):
    telefono_norm = _normalizar_telefono(datos.telefono)
    email_norm = _normalizar_email(datos.email) if datos.email else None

    if not telefono_norm:
        raise ValueError("El teléfono del barbero es obligatorio.")

    condiciones = [MODELS_BARBERIA.Barbero.telefono == telefono_norm]
    if email_norm:
        condiciones.append(func.lower(MODELS_BARBERIA.Barbero.email) == email_norm)

    existente = db.scalar(select(MODELS_BARBERIA.Barbero).where(or_(*condiciones)))
    if existente:
        raise ValueError("Ya existe un barbero registrado con ese teléfono o correo.")

    lat, lon = obtener_coordenadas(datos.direccion) if datos.direccion else (None, None)

    nuevo_barbero = MODELS_BARBERIA.Barbero(
        nombre=datos.nombre.strip(),
        email=email_norm,
        telefono=telefono_norm,
        password_hash=hashear_password(datos.password),
        foto_perfil=datos.foto_perfil,
        activo=datos.activo if datos.activo is not None else False,
        direccion=datos.direccion,
        latitud=lat,
        longitud=lon,
        hora_inicio=datos.hora_inicio,
        hora_fin=datos.hora_fin,
        almuerzo_inicio=datos.almuerzo_inicio,
        almuerzo_fin=datos.almuerzo_fin,
    )
    db.add(nuevo_barbero)
    db.commit()
    db.refresh(nuevo_barbero)
    return nuevo_barbero


def autenticar_barbero(db: Session, credenciales: SCHEMAS.BarberoLogin):
    telefono_norm = _normalizar_telefono(credenciales.telefono)
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.telefono == telefono_norm)
    )
    if not barbero or not verificar_password(credenciales.password, barbero.password_hash):
        raise ValueError("Teléfono o contraseña incorrectos.")
    if not barbero.activo:
        raise ValueError("La cuenta de barbero está inactiva.")
    return barbero


def solicitar_recuperacion_barbero(db: Session, telefono: str) -> Optional[str]:
    telefono_norm = _normalizar_telefono(telefono)
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.telefono == telefono_norm)
    )
    if not barbero or not barbero.activo:
        return None

    codigo = generar_codigo_otp()
    barbero.reset_token_hash = hashear_password(codigo)
    barbero.reset_token_expira = datetime.now(timezone.utc) + timedelta(minutes=15)
    db.commit()

    if barbero.email:
        _enviar_codigo_recuperacion_email(barbero.email, codigo, barbero.nombre)
    return codigo


def restablecer_password_barbero(db: Session, telefono: str, codigo: str, nueva_password: str):
    telefono_norm = _normalizar_telefono(telefono)
    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.telefono == telefono_norm)
    )
    ahora = datetime.now(timezone.utc)
    expiracion = _expiracion_en_utc(barbero.reset_token_expira if barbero else None)

    if (
        not barbero
        or not barbero.activo
        or not barbero.reset_token_hash
        or not expiracion
        or ahora > expiracion
        or not verificar_password(codigo.strip(), barbero.reset_token_hash)
    ):
        raise ValueError("Código de recuperación inválido o expirado.")

    barbero.password_hash = hashear_password(nueva_password)
    barbero.reset_token_hash = None
    barbero.reset_token_expira = None
    db.commit()
    db.refresh(barbero)
    return barbero


def _normalizar_dia(dia: str) -> str:
    texto = (dia or "").strip().lower()
    return "".join(
        c for c in unicodedata.normalize("NFD", texto)
        if unicodedata.category(c) != "Mn"
    )


def _extraer_estado_de_resultados(results: list):
    if not results:
        return None
    for item in results:
        estado_item = (item.get("status") or "").strip().lower()
        if estado_item == "approved":
            return "approved"
    return (results[0].get("status") or "").strip().lower() or None


def _consultar_estado_mercado_pago(referencia_externa: str, access_token: str, reserva_id: int = None) -> str:
    headers = {"Authorization": f"Bearer {access_token}"}
    ref = (referencia_externa or "").strip()

    # 1. Consulta como pago directo (/v1/payments/{id})
    if ref:
        resp_pago = requests.get(
            f"https://api.mercadopago.com/v1/payments/{ref}",
            headers=headers,
            timeout=15
        )
        if resp_pago.status_code == 200:
            data_pago = resp_pago.json()
            estado_directo = (data_pago.get("status") or "").strip().lower()
            if estado_directo:
                return estado_directo

    # 2. Busca pagos asociados por external_reference (ID de reserva)
    if reserva_id is not None:
        resp_ext = requests.get(
            "https://api.mercadopago.com/v1/payments/search",
            params={"external_reference": str(reserva_id), "sort": "date_created", "criteria": "desc"},
            headers=headers,
            timeout=15
        )
        if resp_ext.status_code == 200:
            results_ext = (resp_ext.json() or {}).get("results") or []
            estado_ext = _extraer_estado_de_resultados(results_ext)
            if estado_ext:
                return estado_ext

    # 3. Busca pagos asociados a una preferencia (Checkout Pro)
    if ref:
        resp_busqueda = requests.get(
            "https://api.mercadopago.com/v1/payments/search",
            params={"preference_id": ref, "sort": "date_created", "criteria": "desc"},
            headers=headers,
            timeout=15
        )
        if resp_busqueda.status_code == 200:
            results_pref = (resp_busqueda.json() or {}).get("results") or []
            estado_pref = _extraer_estado_de_resultados(results_pref)
            if estado_pref:
                return estado_pref

    raise ValueError(f"No se pudo verificar el estado en Mercado Pago para la referencia {ref or reserva_id}.")


def obtener_coordenadas(direccion: str):
    if not direccion:
        return None, None
    try:
        location = geolocator.geocode(direccion, timeout=5)
        if location:
            return location.latitude, location.longitude
        if "curitiba" not in direccion.lower():
            location_cwb = geolocator.geocode(f"{direccion}, Curitiba, PR, Brasil", timeout=5)
            if location_cwb:
                return location_cwb.latitude, location_cwb.longitude
    except Exception:
        pass
    return None, None


def filtrar_barberos_por_cercania(db: Session, lat: float, lon: float, radio: float = 5.0):
    barberos = db.scalars(
        select(MODELS_BARBERIA.Barbero).where(
            MODELS_BARBERIA.Barbero.latitud.isnot(None),
            MODELS_BARBERIA.Barbero.longitud.isnot(None),
        )
    ).all()

    cercanos = []
    origen = (lat, lon)
    for barbero in barberos:
        distancia_km = geodesic(origen, (barbero.latitud, barbero.longitud)).km
        if distancia_km <= radio:
            cercanos.append(barbero)
    return cercanos


def validar_y_crear_reserva(db: Session, reserva_data: SCHEMAS.ReservaCreate):
    cliente = db.scalar(
        select(MODELS_BARBERIA.Cliente).where(MODELS_BARBERIA.Cliente.id == reserva_data.cliente_id)
    )
    if not cliente:
        raise ValueError("Cliente no encontrado.")

    barbero_servicio = db.scalar(
        select(MODELS_BARBERIA.BarberoServicio).where(
            MODELS_BARBERIA.BarberoServicio.id == reserva_data.barbero_servicio_id,
            MODELS_BARBERIA.BarberoServicio.barbero_id == reserva_data.barbero_id
        )
    )
    if not barbero_servicio:
        raise ValueError("El servicio seleccionado no está configurado para este barbero.")

    barbero = db.scalar(
        select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.id == reserva_data.barbero_id)
    )
    if not barbero:
        raise ValueError("Barbero no encontrado.")

    inicio = reserva_data.fecha_hora_inicio
    if inicio.tzinfo is not None:
        inicio = inicio.replace(tzinfo=None)

    dias_semana_es = {
        0: "lunes",
        1: "martes",
        2: "miercoles",
        3: "jueves",
        4: "viernes",
        5: "sabado",
        6: "domingo"
    }
    dia_objetivo = dias_semana_es.get(inicio.weekday())

    dias_barbero = db.scalars(
        select(MODELS_BARBERIA.DiaLaboralBarbero).where(
            MODELS_BARBERIA.DiaLaboralBarbero.barbero_id == reserva_data.barbero_id,
            MODELS_BARBERIA.DiaLaboralBarbero.activo == True
        )
    ).all()

    labora_ese_dia = any(_normalizar_dia(d.dia_semana) == dia_objetivo for d in dias_barbero)
    if not labora_ese_dia:
        raise ValueError("El barbero no labora en el día seleccionado.")

    fin = inicio + timedelta(minutes=barbero_servicio.duracion_minutos)
    hora_citas_inicio = inicio.time()
    hora_citas_fin = fin.time()

    if fin.date() != inicio.date() or hora_citas_inicio < barbero.hora_inicio or hora_citas_fin > barbero.hora_fin:
        raise ValueError("La reserva está fuera del horario laboral del barbero.")

    if barbero.almuerzo_inicio and barbero.almuerzo_fin:
        if not (hora_citas_fin <= barbero.almuerzo_inicio or hora_citas_inicio >= barbero.almuerzo_fin):
            raise ValueError("La reserva interfiere con el horario de almuerzo del barbero.")

    estados_inactivos = ("cancelada", "cancelado", "rechazada", "rechazado")

    reservas_barbero_solapadas = db.scalars(
        select(MODELS_BARBERIA.Reserva).where(
            MODELS_BARBERIA.Reserva.barbero_id == reserva_data.barbero_id,
            func.lower(func.trim(MODELS_BARBERIA.Reserva.estado)).notin_(estados_inactivos),
            MODELS_BARBERIA.Reserva.fecha_hora_inicio < fin,
            MODELS_BARBERIA.Reserva.fecha_hora_fin > inicio
        )
    ).all()

    if reservas_barbero_solapadas:
        raise ValueError("El barbero ya tiene una reserva activa o pendiente de pago en ese horario.")

    reservas_cliente_solapadas = db.scalars(
        select(MODELS_BARBERIA.Reserva).where(
            MODELS_BARBERIA.Reserva.cliente_id == reserva_data.cliente_id,
            func.lower(func.trim(MODELS_BARBERIA.Reserva.estado)).notin_(estados_inactivos),
            MODELS_BARBERIA.Reserva.fecha_hora_inicio < fin,
            MODELS_BARBERIA.Reserva.fecha_hora_fin > inicio
        )
    ).all()

    if reservas_cliente_solapadas:
        raise ValueError("Ya tienes una reserva registrada en ese mismo día y horario.")

    try:
        nueva_reserva = MODELS_BARBERIA.Reserva(
            cliente_id=reserva_data.cliente_id,
            barbero_id=reserva_data.barbero_id,
            barbero_servicio_id=barbero_servicio.id,
            fecha_hora_inicio=inicio,
            fecha_hora_fin=fin,
            precio_cobrado=barbero_servicio.precio,
            estado="Pendiente de pago"
        )
        db.add(nueva_reserva)
        db.commit()
        db.refresh(nueva_reserva)
        return nueva_reserva
    except Exception:
        db.rollback()
        raise


def procesar_cancelacion_reserva(db: Session, reserva_id: int, telefono: Optional[str] = None):
    reserva = db.scalar(
        select(MODELS_BARBERIA.Reserva).where(MODELS_BARBERIA.Reserva.id == reserva_id)
    )
    if not reserva:
        raise ValueError("Reserva no encontrada.")

    if (reserva.estado or "").strip().lower() in ("cancelada", "cancelado"):
        raise ValueError("La reserva ya se encuentra cancelada.")

    if telefono:
        telefono_norm = _normalizar_telefono(telefono)
        cliente = db.scalar(
            select(MODELS_BARBERIA.Cliente).where(MODELS_BARBERIA.Cliente.id == reserva.cliente_id)
        )
        barbero = db.scalar(
            select(MODELS_BARBERIA.Barbero).where(MODELS_BARBERIA.Barbero.id == reserva.barbero_id)
        )
        tel_cliente = _normalizar_telefono(cliente.telefono if cliente else "")
        tel_barbero = _normalizar_telefono(barbero.telefono if barbero else "")
        if telefono_norm and telefono_norm not in (tel_cliente, tel_barbero):
            raise ValueError("El teléfono no coincide con la reserva.")

    reserva.estado = "Cancelada"

    pago_pendiente = db.scalar(
        select(MODELS_BARBERIA.Pago)
        .where(
            MODELS_BARBERIA.Pago.reserva_id == reserva.id,
            MODELS_BARBERIA.Pago.estado == "pendiente",
        )
        .order_by(MODELS_BARBERIA.Pago.id.desc())
    )
    if pago_pendiente:
        pago_pendiente.estado = "cancelado"

    db.commit()
    db.refresh(reserva)
    return reserva


def iniciar_pago_reserva(db: Session, datos_pago: SCHEMAS.PagoIniciarRequest):
    reserva = db.scalar(
        select(MODELS_BARBERIA.Reserva).where(MODELS_BARBERIA.Reserva.id == datos_pago.reserva_id)
    )
    if not reserva:
        raise ValueError("Reserva no encontrada.")

    if reserva.estado.lower() == "cancelada":
        raise ValueError("No se puede iniciar el pago de una reserva cancelada.")

    if reserva.estado == "Confirmada":
        raise ValueError("Esta reserva ya se encuentra confirmada y pagada.")

    cliente = db.scalar(
        select(MODELS_BARBERIA.Cliente).where(MODELS_BARBERIA.Cliente.id == reserva.cliente_id)
    )
    if not cliente:
        raise ValueError("Cliente de la reserva no encontrado.")

    access_token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if not access_token:
        raise ValueError("Falta configurar MP_ACCESS_TOKEN en el entorno.")

    monto_brl = round(float(reserva.precio_cobrado), 2)
    if monto_brl <= 0:
        raise ValueError("El monto de la reserva debe ser mayor a cero.")

    idempotency_key = f"bstyle-reserva-{reserva.id}-{datos_pago.metodo}-{uuid.uuid4().hex[:8]}"
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "X-Idempotency-Key": idempotency_key
    }

    webhook_url = os.getenv("MP_WEBHOOK_URL", "").strip()
    metodo = (datos_pago.metodo or "pix").strip().lower()

    referencia_externa = None
    url_checkout = None
    codigo_pix = None

    if metodo == "pix":
        payer_data = {
            "email": cliente.email,
            "first_name": (cliente.nombre or "Cliente").split(" ")[0]
        }
        cpf_limpio = re.sub(r"\D", "", getattr(datos_pago, "cpf", "") or "")
        if len(cpf_limpio) == 11:
            payer_data["identification"] = {
                "type": "CPF",
                "number": cpf_limpio
            }

        payload_mp = {
            "transaction_amount": monto_brl,
            "description": f"B STYLES - Reserva #{reserva.id}",
            "payment_method_id": "pix",
            "external_reference": str(reserva.id),
            "payer": payer_data
        }
        if webhook_url:
            payload_mp["notification_url"] = webhook_url

        resp = requests.post(
            "https://api.mercadopago.com/v1/payments",
            json=payload_mp,
            headers=headers,
            timeout=15
        )
        if resp.status_code not in (200, 201):
            raise ValueError(f"Error al crear pago PIX en Mercado Pago: {resp.text}")

        data_mp = resp.json()
        referencia_externa = str(data_mp.get("id"))
        tx_data = (data_mp.get("point_of_interaction") or {}).get("transaction_data") or {}
        codigo_pix = tx_data.get("qr_code")
        url_checkout = tx_data.get("ticket_url")
    else:
        payload_pref = {
            "items": [
                {
                    "id": str(reserva.barbero_servicio_id),
                    "title": f"B STYLES - Reserva #{reserva.id}",
                    "quantity": 1,
                    "currency_id": "BRL",
                    "unit_price": monto_brl
                }
            ],
            "external_reference": str(reserva.id),
            "payer": {
                "email": cliente.email,
                "name": cliente.nombre
            },
            "back_urls": {
                "success": "http://127.0.0.1:8000/pago-exitoso.html",
                "failure": "http://127.0.0.1:8000/pago-fallido.html",
                "pending": "http://127.0.0.1:8000/pago-pendiente.html"
            }
        }
        if webhook_url:
            payload_pref["notification_url"] = webhook_url

        resp = requests.post(
            "https://api.mercadopago.com/checkout/preferences",
            json=payload_pref,
            headers=headers,
            timeout=15
        )
        if resp.status_code not in (200, 201):
            raise ValueError(f"Error al crear preferencia en Mercado Pago: {resp.text}")

        data_pref = resp.json()
        referencia_externa = str(data_pref.get("id"))
        url_checkout = data_pref.get("init_point") or data_pref.get("sandbox_init_point")

    nuevo_pago = MODELS_BARBERIA.Pago(
        reserva_id=reserva.id,
        monto=monto_brl,
        moneda="BRL",
        metodo=metodo,
        estado="pendiente",
        referencia_externa=referencia_externa,
        idempotency_key=idempotency_key,
        url_checkout=url_checkout
    )
    db.add(nuevo_pago)
    db.commit()
    db.refresh(nuevo_pago)
    db.refresh(reserva)

    return {
        "pago": nuevo_pago,
        "estado_reserva": reserva.estado,
        "url_checkout": url_checkout,
        "codigo_pix": codigo_pix
    }


def procesar_webhook_pago(db: Session, payload: SCHEMAS.WebhookPagoPayload):
    pago = db.scalar(
        select(MODELS_BARBERIA.Pago).where(
            MODELS_BARBERIA.Pago.referencia_externa == payload.referencia_externa
        )
    )
    if not pago:
        raise ValueError("Pago no encontrado para la referencia indicada.")

    reserva = db.scalar(
        select(MODELS_BARBERIA.Reserva).where(MODELS_BARBERIA.Reserva.id == pago.reserva_id)
    )
    if not reserva:
        raise ValueError("Reserva asociada al pago no encontrada.")

    if pago.estado == "aprobado":
        return pago, reserva

    access_token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if access_token and (pago.referencia_externa or pago.reserva_id):
        estado_entrante = _consultar_estado_mercado_pago(
            pago.referencia_externa or "",
            access_token,
            reserva_id=pago.reserva_id
        )
    else:
        estado_entrante = (payload.estado_pasarela or "").strip().lower()

    if estado_entrante in ("aprobado", "approved", "paid", "pago"):
        pago.estado = "aprobado"
        pago.fecha_pago = datetime.now(timezone.utc)
        reserva.estado = "Confirmada"
    elif estado_entrante in ("rechazado", "rejected", "failed"):
        pago.estado = "rechazado"
    elif estado_entrante in ("cancelado", "cancelled"):
        pago.estado = "cancelado"
        if reserva.estado == "Pendiente de pago":
            reserva.estado = "Cancelada"

    db.commit()
    db.refresh(pago)
    db.refresh(reserva)
    return pago, reserva


def sincronizar_estado_pago_reserva(db: Session, reserva_id: int):
    pago = db.scalar(
        select(MODELS_BARBERIA.Pago)
        .where(MODELS_BARBERIA.Pago.reserva_id == reserva_id)
        .order_by(MODELS_BARBERIA.Pago.id.desc())
    )
    if not pago:
        return None

    reserva = db.scalar(
        select(MODELS_BARBERIA.Reserva).where(MODELS_BARBERIA.Reserva.id == pago.reserva_id)
    )
    if not reserva:
        return pago

    if (pago.estado or "").lower() == "aprobado":
        if reserva.estado == "Pendiente de pago":
            reserva.estado = "Confirmada"
            db.commit()
            db.refresh(reserva)
        return pago

    access_token = os.getenv("MP_ACCESS_TOKEN", "").strip()
    if not access_token:
        return pago

    estado_actual = _consultar_estado_mercado_pago(
        pago.referencia_externa or "",
        access_token,
        reserva_id=pago.reserva_id
    )

    if estado_actual in ("aprobado", "approved", "paid", "pago"):
        pago.estado = "aprobado"
        if not pago.fecha_pago:
            pago.fecha_pago = datetime.now(timezone.utc)
        reserva.estado = "Confirmada"
    elif estado_actual in ("rechazado", "rejected", "failed"):
        pago.estado = "rechazado"
    elif estado_actual in ("cancelado", "cancelled"):
        pago.estado = "cancelado"
        if reserva.estado == "Pendiente de pago":
            reserva.estado = "Cancelada"

    db.commit()
    db.refresh(pago)
    db.refresh(reserva)
    return pago