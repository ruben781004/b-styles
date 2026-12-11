CREATE DATABASE IF NOT EXISTS BARBERIA CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE BARBERIA;

CREATE TABLE IF NOT EXISTS clientes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    email VARCHAR(100) NOT NULL UNIQUE,
    telefono VARCHAR(30) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    foto_perfil LONGTEXT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    reset_token_hash VARCHAR(255) NULL,
    reset_token_expira DATETIME NULL,
    INDEX idx_email (email),
    INDEX idx_telefono (telefono)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS barberos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL,
    email VARCHAR(100) NULL UNIQUE,
    telefono VARCHAR(30) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    foto_perfil LONGTEXT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    reset_token_hash VARCHAR(255) NULL,
    reset_token_expira DATETIME NULL,
    direccion VARCHAR(200) NULL,
    latitud FLOAT NULL,
    longitud FLOAT NULL,
    hora_inicio TIME NOT NULL,
    hora_fin TIME NOT NULL,
    almuerzo_inicio TIME NULL,
    almuerzo_fin TIME NULL,
    INDEX idx_email_barbero (email),
    INDEX idx_telefono (telefono)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS dias_laborales_barbero (
    id INT AUTO_INCREMENT PRIMARY KEY,
    barbero_id INT NOT NULL,
    dia_semana VARCHAR(20) NOT NULL,
    activo BOOLEAN NOT NULL DEFAULT TRUE,
    FOREIGN KEY (barbero_id) REFERENCES barberos(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS galeria_barberos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    barbero_id INT NOT NULL,
    imagen_url LONGTEXT NOT NULL,
    FOREIGN KEY (barbero_id) REFERENCES barberos(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS servicios (
    id INT AUTO_INCREMENT PRIMARY KEY,
    nombre VARCHAR(100) NOT NULL UNIQUE,
    descripcion VARCHAR(255) NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS barbero_servicios (
    id INT AUTO_INCREMENT PRIMARY KEY,
    barbero_id INT NOT NULL,
    servicio_id INT NOT NULL,
    precio FLOAT NOT NULL,
    duracion_minutos INT NOT NULL DEFAULT 30,
    FOREIGN KEY (barbero_id) REFERENCES barberos(id) ON DELETE CASCADE,
    FOREIGN KEY (servicio_id) REFERENCES servicios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reservas (
    id INT AUTO_INCREMENT PRIMARY KEY,
    cliente_id INT NOT NULL,
    barbero_id INT NOT NULL,
    barbero_servicio_id INT NOT NULL,
    fecha_hora_inicio DATETIME NOT NULL,
    fecha_hora_fin DATETIME NOT NULL,
    precio_cobrado FLOAT NOT NULL,
    estado VARCHAR(30) NOT NULL DEFAULT 'Pendiente de pago',
    INDEX idx_fecha_inicio (fecha_hora_inicio),
    CONSTRAINT fk_reservas_cliente FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE,
    CONSTRAINT fk_reservas_barbero FOREIGN KEY (barbero_id) REFERENCES barberos(id) ON DELETE CASCADE,
    CONSTRAINT fk_reservas_barbero_servicio FOREIGN KEY (barbero_servicio_id) REFERENCES barbero_servicios(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS pagos (
    id INT AUTO_INCREMENT PRIMARY KEY,
    reserva_id INT NOT NULL,
    monto FLOAT NOT NULL,
    moneda VARCHAR(10) NOT NULL DEFAULT 'BRL',
    metodo VARCHAR(30) NOT NULL DEFAULT 'pix',
    estado VARCHAR(30) NOT NULL DEFAULT 'pendiente',
    referencia_externa VARCHAR(120) NULL UNIQUE,
    idempotency_key VARCHAR(120) NULL UNIQUE,
    url_checkout LONGTEXT NULL,
    fecha_creacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    fecha_actualizacion DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    fecha_pago DATETIME NULL,
    INDEX idx_pago_reserva (reserva_id),
    INDEX idx_pago_estado (estado),
    CONSTRAINT fk_pagos_reserva FOREIGN KEY (reserva_id) REFERENCES reservas(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS codigos_confirmacion (
    id INT AUTO_INCREMENT PRIMARY KEY,
    cliente_id INT NULL,
    barbero_id INT NULL,
    canal VARCHAR(20) NOT NULL,
    destino VARCHAR(150) NOT NULL,
    codigo_hash VARCHAR(255) NOT NULL,
    proposito VARCHAR(30) NOT NULL DEFAULT 'registro',
    intentos_fallidos INT NOT NULL DEFAULT 0,
    max_intentos INT NOT NULL DEFAULT 5,
    estado VARCHAR(20) NOT NULL DEFAULT 'pendiente',
    expira_en DATETIME NOT NULL,
    verificado_en DATETIME NULL,
    creado_en DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_otp_cliente (cliente_id),
    INDEX idx_otp_barbero (barbero_id),
    INDEX idx_otp_destino (destino),
    INDEX idx_otp_estado (estado),
    CONSTRAINT fk_otp_cliente FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE CASCADE,
    CONSTRAINT fk_otp_barbero FOREIGN KEY (barbero_id) REFERENCES barberos(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

SHOW COLUMNS FROM barberos;
