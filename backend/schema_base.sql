-- Esquema DDL de referencia de SERVICECONTIGO POS.
-- Fuente: exportacion de esquema recibida el 2026-11-20 (PostgreSQL 18.6).
-- Incluye tipos, tablas, secuencias, valores por defecto, indices y restricciones.
-- No incluye datos, propietarios, roles ni privilegios. No contiene COPY/INSERT.
-- El export original registra 9 claves foraneas como NOT VALID; se conservan asi.
-- Revisar antes de ejecutar. Este archivo no debe aplicarse sobre una base existente.

BEGIN;
CREATE TYPE public.estado_caja_mesa AS ENUM (
    'abierta',
    'cerrada'
);

CREATE TYPE public.metodo_pago AS ENUM (
    'Efectivo',
    'Transferencia',
    'Tarjeta',
    'Rappi'
);

CREATE TYPE public.tipo_accion AS ENUM (
    'agregar',
    'quitar',
    'mantener'
);

CREATE TYPE public.tipo_accion_ingrediente AS ENUM (
    'REMOVER',
    'EXTRA'
);

CREATE TYPE public.tipo_mesa AS ENUM (
    'barra',
    'mesa'
);

CREATE TYPE public.tipo_pago AS ENUM (
    'Efectivo',
    'Transferencia',
    'Tarjeta',
    'Rappi',
    'Mixto'
);

CREATE TABLE public.barra (
    id_mesa integer NOT NULL,
    id_movimiento integer NOT NULL
);

CREATE TABLE public.caja (
    id integer NOT NULL,
    fecha date NOT NULL,
    ingresos_efectivo numeric(10,2) DEFAULT 0.00,
    ingresos_tarjeta numeric(10,2) DEFAULT 0.00,
    ingresos_transferencia numeric(10,2) DEFAULT 0.00,
    balance_final numeric(10,2) DEFAULT 0.00,
    total_propinas numeric(10,2) DEFAULT 0.00,
    egresos_efectivo numeric(10,2) DEFAULT 0.00,
    egresos_tarjeta numeric(10,2) DEFAULT 0.00,
    egresos_transferencia numeric(10,2) DEFAULT 0.00,
    balance_inicial numeric(10,2) DEFAULT 0.00,
    estado public.estado_caja_mesa DEFAULT 'abierta'::public.estado_caja_mesa,
    efectivo_contado numeric(12,2),
    diferencia_caja numeric(12,2),
    notas_cierre character varying(500)
);

CREATE TABLE public.caja_reparto_efectivo (
    caja_id integer NOT NULL,
    conteo jsonb NOT NULL,
    base_deseada integer NOT NULL,
    cantidad_empleados integer NOT NULL,
    propinas_total numeric(12,2) NOT NULL,
    efectivo_contado bigint NOT NULL,
    base_asignada bigint NOT NULL,
    base_faltante bigint NOT NULL,
    propina_por_empleado bigint NOT NULL,
    propinas_repartidas bigint NOT NULL,
    propinas_sin_repartir numeric(12,2) NOT NULL,
    pagos_empleados jsonb NOT NULL,
    base_denominaciones jsonb NOT NULL,
    propinas_denominaciones jsonb NOT NULL,
    propina_pendiente_efectivo numeric(12,2) NOT NULL,
    efectivo_negocio numeric(12,2) NOT NULL,
    efectivo_negocio_denominaciones jsonb NOT NULL,
    fecha_actualizacion timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    actualizado_por uuid
);

CREATE SEQUENCE public.caja_id_caja_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.caja_id_caja_seq OWNED BY public.caja.id;

CREATE TABLE public.categorias (
    id integer NOT NULL,
    nombre character varying(100) NOT NULL,
    estado boolean
);

CREATE SEQUENCE public.categorias_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.categorias_id_seq OWNED BY public.categorias.id;

CREATE TABLE public.configuracion (
    id smallint DEFAULT 1 NOT NULL,
    propina boolean DEFAULT true NOT NULL,
    valor_propina numeric(5,2) DEFAULT 10 NOT NULL,
    alerta_bajo_stock boolean DEFAULT false NOT NULL,
    logo_url text,
    logo_public_id text,
    CONSTRAINT configuracion_id_check CHECK ((id = 1)),
    CONSTRAINT configuracion_valor_propina_check CHECK (((valor_propina >= (0)::numeric) AND (valor_propina <= (100)::numeric)))
);

CREATE TABLE public.confirmar_email (
    id integer NOT NULL,
    email character(255),
    codigo character(10),
    fecha_exp timestamp without time zone
);

CREATE SEQUENCE public.confirmar_email_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.confirmar_email_id_seq OWNED BY public.confirmar_email.id;

CREATE TABLE public.mesa_consumo (
    id integer NOT NULL,
    id_producto integer NOT NULL,
    id_mov integer,
    cantidad integer DEFAULT 1 NOT NULL,
    precio_unitario numeric(10,2) DEFAULT 0.00 NOT NULL,
    subtotal numeric(10,2) DEFAULT 0.00 NOT NULL,
    preparado boolean,
    notas text,
    descuento numeric(10,2) DEFAULT 0.00,
    fecha_creacion timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL
);

CREATE SEQUENCE public.consumo_mesa_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.consumo_mesa_id_seq OWNED BY public.mesa_consumo.id;

CREATE TABLE public.empresa (
    nombre character varying(255),
    direccion character varying(255),
    telefono character varying(255),
    "NIT" character varying(255),
    correo character varying(255),
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    impresion_automatica boolean DEFAULT true NOT NULL
);

CREATE TABLE public.gasto (
    id integer NOT NULL,
    nombre character varying(100) NOT NULL,
    descripcion character varying(255),
    valor numeric(10,2) NOT NULL,
    fecha_hora timestamp with time zone,
    categoria integer,
    id_caja integer
);

CREATE SEQUENCE public.gasto_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.gasto_id_seq OWNED BY public.gasto.id;

CREATE TABLE public.grupo_opcion (
    id integer NOT NULL,
    nombre character varying(100) NOT NULL,
    estado boolean DEFAULT true
);

CREATE SEQUENCE public.grupo_opcion_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.grupo_opcion_id_seq OWNED BY public.grupo_opcion.id;

CREATE TABLE public.ingredientes (
    id integer NOT NULL,
    nombre character varying(100) NOT NULL,
    estado boolean
);

CREATE SEQUENCE public.ingredientes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.ingredientes_id_seq OWNED BY public.ingredientes.id;

CREATE TABLE public.mesa (
    id integer NOT NULL,
    hora_inicio timestamp with time zone,
    estado boolean,
    nombre character varying(100),
    id_mov integer,
    tipo public.tipo_mesa DEFAULT 'mesa'::public.tipo_mesa NOT NULL
);

CREATE TABLE public.mesa_consumo_ingredientes (
    id integer NOT NULL,
    id_mesa_consumo integer NOT NULL,
    id_ingrediente integer NOT NULL,
    accion public.tipo_accion
);

CREATE SEQUENCE public.mesa_consumo_ingredientes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.mesa_consumo_ingredientes_id_seq OWNED BY public.mesa_consumo_ingredientes.id;

CREATE SEQUENCE public.mesa_id_mesa_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.mesa_id_mesa_seq OWNED BY public.mesa.id;

CREATE TABLE public.metodos_pagos (
    id integer NOT NULL,
    movimiento_id integer,
    valor numeric,
    metodo public.metodo_pago
);

CREATE SEQUENCE public.metodos_pagos_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.metodos_pagos_id_seq OWNED BY public.metodos_pagos.id;

CREATE TABLE public.movimiento (
    id integer NOT NULL,
    estado boolean,
    propina numeric,
    domicilio numeric,
    total numeric,
    id_caja integer,
    metodo public.tipo_pago,
    id_cliente uuid,
    id_mesero uuid,
    "fecha-hora" timestamp with time zone
);

CREATE SEQUENCE public.movimiento_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.movimiento_id_seq OWNED BY public.movimiento.id;

CREATE TABLE public.opcion (
    id integer NOT NULL,
    id_grupo_opcion integer NOT NULL,
    nombre character varying(100) NOT NULL,
    estado boolean DEFAULT true
);

CREATE SEQUENCE public.opcion_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.opcion_id_seq OWNED BY public.opcion.id;

CREATE TABLE public.producto_grupo_opcion (
    id_producto integer NOT NULL,
    id_grupo_opcion integer NOT NULL
);

CREATE TABLE public.producto_imagenes (
    id integer NOT NULL,
    producto_id integer NOT NULL,
    url character varying(508) NOT NULL,
    public_id character varying(255) NOT NULL,
    es_principal boolean DEFAULT false,
    orden integer DEFAULT 0,
    created_at timestamp without time zone DEFAULT CURRENT_TIMESTAMP
);

CREATE SEQUENCE public.producto_imagenes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.producto_imagenes_id_seq OWNED BY public.producto_imagenes.id;

CREATE TABLE public.producto_ingredientes (
    id integer NOT NULL,
    id_producto integer NOT NULL,
    id_ingrediente integer NOT NULL
);

CREATE SEQUENCE public.producto_ingredientes_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.producto_ingredientes_id_seq OWNED BY public.producto_ingredientes.id;

CREATE TABLE public.productos (
    id integer NOT NULL,
    nombre character varying(100) NOT NULL,
    descripcion text,
    cantidad integer DEFAULT 0 NOT NULL,
    precio real NOT NULL,
    id_categoria integer NOT NULL,
    preparacion boolean NOT NULL,
    estado boolean DEFAULT true NOT NULL,
    id_proveedor integer,
    stock_minimo integer DEFAULT 0 NOT NULL,
    CONSTRAINT productos_stock_minimo_check CHECK ((stock_minimo >= 0))
);

ALTER TABLE public.productos ALTER COLUMN id ADD GENERATED ALWAYS AS IDENTITY (
    SEQUENCE NAME public.productos_id_seq
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1
);

CREATE TABLE public.proveedores (
    id integer NOT NULL,
    nombre character varying(255),
    "NIT" character varying(255),
    telefono character varying(255),
    correo character varying(255)
);

CREATE SEQUENCE public.proveedores_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.proveedores_id_seq OWNED BY public.proveedores.id;

CREATE TABLE public.roles (
    id integer NOT NULL,
    name character varying(50) NOT NULL,
    description character varying(200)
);

CREATE SEQUENCE public.roles_id_seq
    AS integer
    START WITH 1
    INCREMENT BY 1
    NO MINVALUE
    NO MAXVALUE
    CACHE 1;

ALTER SEQUENCE public.roles_id_seq OWNED BY public.roles.id;

CREATE TABLE public.users (
    username character varying(50) NOT NULL,
    email character varying(100) NOT NULL,
    hashed_password character varying(255) NOT NULL,
    is_active boolean DEFAULT true NOT NULL,
    role_id integer NOT NULL,
    codigo_exp time without time zone,
    codigo_r character(10),
    intentos_fallidos integer DEFAULT 0,
    bloqueado_hasta timestamp without time zone,
    codigo_verificacion character varying(6),
    codigo_expira timestamp without time zone,
    codigo_desbloqueo character varying(6),
    created_at timestamp without time zone DEFAULT now(),
    last_login timestamp without time zone,
    id uuid DEFAULT gen_random_uuid() NOT NULL,
    telefono character(10),
    nombre character(100)
);

ALTER TABLE ONLY public.caja ALTER COLUMN id SET DEFAULT nextval('public.caja_id_caja_seq'::regclass);

ALTER TABLE ONLY public.categorias ALTER COLUMN id SET DEFAULT nextval('public.categorias_id_seq'::regclass);

ALTER TABLE ONLY public.confirmar_email ALTER COLUMN id SET DEFAULT nextval('public.confirmar_email_id_seq'::regclass);

ALTER TABLE ONLY public.gasto ALTER COLUMN id SET DEFAULT nextval('public.gasto_id_seq'::regclass);

ALTER TABLE ONLY public.grupo_opcion ALTER COLUMN id SET DEFAULT nextval('public.grupo_opcion_id_seq'::regclass);

ALTER TABLE ONLY public.ingredientes ALTER COLUMN id SET DEFAULT nextval('public.ingredientes_id_seq'::regclass);

ALTER TABLE ONLY public.mesa ALTER COLUMN id SET DEFAULT nextval('public.mesa_id_mesa_seq'::regclass);

ALTER TABLE ONLY public.mesa_consumo ALTER COLUMN id SET DEFAULT nextval('public.consumo_mesa_id_seq'::regclass);

ALTER TABLE ONLY public.mesa_consumo_ingredientes ALTER COLUMN id SET DEFAULT nextval('public.mesa_consumo_ingredientes_id_seq'::regclass);

ALTER TABLE ONLY public.metodos_pagos ALTER COLUMN id SET DEFAULT nextval('public.metodos_pagos_id_seq'::regclass);

ALTER TABLE ONLY public.movimiento ALTER COLUMN id SET DEFAULT nextval('public.movimiento_id_seq'::regclass);

ALTER TABLE ONLY public.opcion ALTER COLUMN id SET DEFAULT nextval('public.opcion_id_seq'::regclass);

ALTER TABLE ONLY public.producto_imagenes ALTER COLUMN id SET DEFAULT nextval('public.producto_imagenes_id_seq'::regclass);

ALTER TABLE ONLY public.producto_ingredientes ALTER COLUMN id SET DEFAULT nextval('public.producto_ingredientes_id_seq'::regclass);

ALTER TABLE ONLY public.proveedores ALTER COLUMN id SET DEFAULT nextval('public.proveedores_id_seq'::regclass);

ALTER TABLE ONLY public.roles ALTER COLUMN id SET DEFAULT nextval('public.roles_id_seq'::regclass);

ALTER TABLE ONLY public.barra
    ADD CONSTRAINT barra_pkey PRIMARY KEY (id_mesa, id_movimiento);

ALTER TABLE ONLY public.caja
    ADD CONSTRAINT caja_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.caja_reparto_efectivo
    ADD CONSTRAINT caja_reparto_efectivo_pkey PRIMARY KEY (caja_id);

ALTER TABLE ONLY public.categorias
    ADD CONSTRAINT categorias_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.configuracion
    ADD CONSTRAINT configuracion_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.confirmar_email
    ADD CONSTRAINT confirmar_email_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.mesa_consumo
    ADD CONSTRAINT consumo_mesa_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.empresa
    ADD CONSTRAINT empresa_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.gasto
    ADD CONSTRAINT gasto_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.grupo_opcion
    ADD CONSTRAINT grupo_opcion_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.ingredientes
    ADD CONSTRAINT ingredientes_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.mesa_consumo_ingredientes
    ADD CONSTRAINT mesa_consumo_ingredientes_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.mesa
    ADD CONSTRAINT mesa_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.metodos_pagos
    ADD CONSTRAINT metodos_pagos_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.movimiento
    ADD CONSTRAINT movimiento_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.opcion
    ADD CONSTRAINT opcion_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.producto_grupo_opcion
    ADD CONSTRAINT producto_grupo_opcion_pkey PRIMARY KEY (id_producto, id_grupo_opcion);

ALTER TABLE ONLY public.producto_imagenes
    ADD CONSTRAINT producto_imagenes_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.producto_ingredientes
    ADD CONSTRAINT producto_ingredientes_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.proveedores
    ADD CONSTRAINT proveedores_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_name_key UNIQUE (name);

ALTER TABLE ONLY public.roles
    ADD CONSTRAINT roles_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.producto_ingredientes
    ADD CONSTRAINT un_producto_ingrediente UNIQUE (id_producto, id_ingrediente);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_email_key UNIQUE (email);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_username_key UNIQUE (username);

CREATE TABLE public.caja_recalculo_auditoria (
    id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
    caja_id integer NOT NULL REFERENCES public.caja(id) ON DELETE RESTRICT,
    usuario_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
    usuario_username character varying(50) NOT NULL,
    fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
    valores_anteriores jsonb NOT NULL,
    valores_nuevos jsonb NOT NULL
);

CREATE INDEX idx_caja_recalculo_auditoria_caja_fecha
    ON public.caja_recalculo_auditoria (caja_id, fecha DESC);

CREATE FUNCTION public.bloquear_edicion_historial_recalculo_caja()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'El historial de recálculos de caja es inmutable.';
END;
$$;

CREATE TRIGGER trg_caja_recalculo_auditoria_inmutable
BEFORE UPDATE OR DELETE OR TRUNCATE
ON public.caja_recalculo_auditoria
FOR EACH STATEMENT
EXECUTE FUNCTION public.bloquear_edicion_historial_recalculo_caja();

CREATE INDEX idx_producto_imagenes_producto_id ON public.producto_imagenes USING btree (producto_id);

ALTER TABLE ONLY public.barra
    ADD CONSTRAINT fk_barra_mesa FOREIGN KEY (id_mesa) REFERENCES public.mesa(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.barra
    ADD CONSTRAINT fk_barra_movimiento FOREIGN KEY (id_movimiento) REFERENCES public.movimiento(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.mesa_consumo
    ADD CONSTRAINT fk_consumo_producto FOREIGN KEY (id_producto) REFERENCES public.productos(id);

ALTER TABLE ONLY public.producto_ingredientes
    ADD CONSTRAINT fk_ingrediente FOREIGN KEY (id_ingrediente) REFERENCES public.ingredientes(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.mesa_consumo_ingredientes
    ADD CONSTRAINT fk_ingrediente_mod FOREIGN KEY (id_ingrediente) REFERENCES public.ingredientes(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.mesa_consumo_ingredientes
    ADD CONSTRAINT fk_mesa_consumo FOREIGN KEY (id_mesa_consumo) REFERENCES public.mesa_consumo(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.opcion
    ADD CONSTRAINT fk_opcion_grupo FOREIGN KEY (id_grupo_opcion) REFERENCES public.grupo_opcion(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.producto_imagenes
    ADD CONSTRAINT fk_producto FOREIGN KEY (producto_id) REFERENCES public.productos(id) ON UPDATE CASCADE ON DELETE CASCADE;

ALTER TABLE ONLY public.producto_ingredientes
    ADD CONSTRAINT fk_producto FOREIGN KEY (id_producto) REFERENCES public.productos(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT fk_producto_categoria FOREIGN KEY (id_categoria) REFERENCES public.categorias(id) ON UPDATE CASCADE ON DELETE RESTRICT;

ALTER TABLE ONLY public.gasto
    ADD CONSTRAINT gasto_categoria_fkey FOREIGN KEY (categoria) REFERENCES public.categorias(id) NOT VALID;

ALTER TABLE ONLY public.gasto
    ADD CONSTRAINT gasto_id_caja_fkey FOREIGN KEY (id_caja) REFERENCES public.caja(id) NOT VALID;

ALTER TABLE ONLY public.mesa_consumo
    ADD CONSTRAINT mesa_consumo_id_mov_fkey FOREIGN KEY (id_mov) REFERENCES public.movimiento(id) NOT VALID;

ALTER TABLE ONLY public.mesa
    ADD CONSTRAINT mesa_id_mov_fkey FOREIGN KEY (id_mov) REFERENCES public.movimiento(id) NOT VALID;

ALTER TABLE ONLY public.metodos_pagos
    ADD CONSTRAINT metodos_pagos_movimiento_id_fkey FOREIGN KEY (movimiento_id) REFERENCES public.movimiento(id) NOT VALID;

ALTER TABLE ONLY public.movimiento
    ADD CONSTRAINT movimiento_id_caja_fkey FOREIGN KEY (id_caja) REFERENCES public.caja(id) NOT VALID;

ALTER TABLE ONLY public.movimiento
    ADD CONSTRAINT movimiento_id_cliente_fkey FOREIGN KEY (id_cliente) REFERENCES public.users(id) NOT VALID;

ALTER TABLE ONLY public.movimiento
    ADD CONSTRAINT movimiento_id_mesero_fkey FOREIGN KEY (id_mesero) REFERENCES public.users(id) NOT VALID;

ALTER TABLE ONLY public.caja_reparto_efectivo
    ADD CONSTRAINT caja_reparto_efectivo_caja_id_fkey FOREIGN KEY (caja_id) REFERENCES public.caja(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.caja_reparto_efectivo
    ADD CONSTRAINT caja_reparto_efectivo_actualizado_por_fkey FOREIGN KEY (actualizado_por) REFERENCES public.users(id) ON DELETE SET NULL;

ALTER TABLE ONLY public.producto_grupo_opcion
    ADD CONSTRAINT producto_grupo_opcion_id_grupo_opcion_fkey FOREIGN KEY (id_grupo_opcion) REFERENCES public.grupo_opcion(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.producto_grupo_opcion
    ADD CONSTRAINT producto_grupo_opcion_id_producto_fkey FOREIGN KEY (id_producto) REFERENCES public.productos(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.productos
    ADD CONSTRAINT productos_id_proveedor_fkey FOREIGN KEY (id_proveedor) REFERENCES public.proveedores(id) NOT VALID;

ALTER TABLE ONLY public.users
    ADD CONSTRAINT users_role_id_fkey FOREIGN KEY (role_id) REFERENCES public.roles(id) ON DELETE RESTRICT;

ALTER TABLE ONLY public.caja_reparto_efectivo
    ADD CONSTRAINT caja_reparto_efectivo_base_deseada_check CHECK (base_deseada >= 0);

ALTER TABLE ONLY public.caja_reparto_efectivo
    ADD CONSTRAINT caja_reparto_efectivo_cantidad_empleados_check CHECK (cantidad_empleados > 0);
COMMIT;
