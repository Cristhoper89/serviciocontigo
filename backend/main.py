import asyncio


from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from core.cloudinary import configure_cloudinary
from core.database import engine

from modules.metodos_pagos.metodo_pago_router import router as metodo_pago_router
from modules.categorias.categorias_router import router as categorias_router
from modules.roles.role_router import router as role_router
from modules.users.user_router import router as user_router
from modules.auth.auth_router import router as auth_router
from modules.productos.productos_router import router as productos_router
from modules.cajas.cajas_router import router as cajas_router
from modules.mesa.mesa_router import router as mesa_router
from modules.mesa_consumo.mesa_consumo_router import router as mesa_consumo_router
from modules.proveedores.proveedores_router import router as prooveedores_router
from modules.empresa.empresa_router import router as empresa_router
from modules.movimientos.movimientos_router import router as movimientos_router
from modules.ingredientes.ingredientes_router import router as ingredientes_router
from modules.producto_ingredientes.producto_ingredientes_router import router as producto_ingredientes_router
from modules.mesa_consumo_ingrediente.mesa_consumo_ingrediente_router import router as mesa_consumo_ingrediente_router
from modules.opciones.opciones_router import router as opciones_router
from modules.pedido.pedido_router import router as pedido_router
from modules.carta.carta_router import router as carta_router
from modules.configuracion.configuracion_router import router as configuracion_router
from core.mesa_realtime import listen_for_mesa_events, router as mesa_realtime_router
from core.logger import logger

@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_cloudinary()
    try:
        async with engine.begin() as conn:
            await conn.execute(text("ALTER TYPE public.metodo_pago ADD VALUE IF NOT EXISTS 'Rappi';"))
            await conn.execute(text("ALTER TYPE public.tipo_pago ADD VALUE IF NOT EXISTS 'Rappi';"))
            await conn.execute(text("ALTER TABLE configuracion ADD COLUMN IF NOT EXISTS logo_url TEXT;"))
            await conn.execute(text("ALTER TABLE configuracion ADD COLUMN IF NOT EXISTS logo_public_id TEXT;"))
            await conn.execute(text("ALTER TABLE mesa ADD COLUMN IF NOT EXISTS nombre VARCHAR(100);"))
            await conn.execute(text("ALTER TABLE ingredientes ADD COLUMN IF NOT EXISTS estado BOOLEAN DEFAULT TRUE;"))
            await conn.execute(text("UPDATE ingredientes SET estado = FALSE WHERE estado IS NULL;"))
            await conn.execute(text("UPDATE categorias SET estado = FALSE WHERE estado IS NULL;"))
            await conn.execute(text("UPDATE productos SET estado = FALSE WHERE estado IS NULL;"))
            await conn.execute(text("ALTER TABLE grupo_opcion ADD COLUMN IF NOT EXISTS estado BOOLEAN DEFAULT TRUE;"))
            await conn.execute(text("ALTER TABLE opcion ADD COLUMN IF NOT EXISTS estado BOOLEAN DEFAULT TRUE;"))
            await conn.execute(text("UPDATE grupo_opcion SET estado = TRUE WHERE estado IS NULL;"))
            await conn.execute(text("UPDATE opcion SET estado = TRUE WHERE estado IS NULL;"))
            await conn.execute(text("UPDATE mesa SET nombre = CASE WHEN tipo = 'barra' THEN 'Barra' ELSE 'Mesa ' || id::text END WHERE nombre IS NULL;"))
            await conn.execute(text("ALTER TABLE caja ADD COLUMN IF NOT EXISTS efectivo_contado NUMERIC(12,2);"))
            await conn.execute(text("ALTER TABLE caja ADD COLUMN IF NOT EXISTS diferencia_caja NUMERIC(12,2);"))
            await conn.execute(text("ALTER TABLE caja ADD COLUMN IF NOT EXISTS notas_cierre VARCHAR(500);"))
            await conn.execute(text("ALTER TABLE caja ADD COLUMN IF NOT EXISTS fecha_apertura TIMESTAMPTZ;"))
            await conn.execute(text("ALTER TABLE caja ADD COLUMN IF NOT EXISTS fecha_cierre TIMESTAMPTZ;"))
            await conn.execute(text("ALTER TABLE caja ADD COLUMN IF NOT EXISTS id_usuario_cierre UUID;"))
            await conn.execute(text("""
                ALTER TABLE mesa_consumo
                ADD COLUMN IF NOT EXISTS descuento numeric(10,2) DEFAULT 0.00;
            """))
            await conn.execute(text("""
                ALTER TABLE mesa_consumo
                ADD COLUMN IF NOT EXISTS cantidad_completada INTEGER NOT NULL DEFAULT 0;
            """))
            await conn.execute(text("""
                UPDATE mesa_consumo
                SET cantidad_completada = cantidad
                WHERE preparado IS TRUE AND cantidad_completada = 0;
            """))
            await conn.execute(text("ALTER TABLE mesa_consumo ADD COLUMN IF NOT EXISTS fecha_creacion TIMESTAMPTZ;"))
            await conn.execute(text("""
                UPDATE mesa_consumo mc
                SET fecha_creacion = COALESCE(m."fecha-hora", CURRENT_TIMESTAMP)
                FROM movimiento m
                WHERE mc.fecha_creacion IS NULL AND m.id = mc.id_mov;
            """))
            await conn.execute(text("UPDATE mesa_consumo SET fecha_creacion = CURRENT_TIMESTAMP WHERE fecha_creacion IS NULL;"))
            await conn.execute(text("ALTER TABLE mesa_consumo ALTER COLUMN fecha_creacion SET DEFAULT CURRENT_TIMESTAMP;"))
            await conn.execute(text("ALTER TABLE mesa_consumo ALTER COLUMN fecha_creacion SET NOT NULL;"))
    except Exception as e:
        logger.error(f"Migraciones de inicio omitidas: {str(e)}")

    async with engine.begin() as conn:
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS public.caja_reparto_efectivo (
                caja_id integer PRIMARY KEY REFERENCES public.caja(id) ON DELETE CASCADE,
                conteo jsonb NOT NULL,
                base_deseada integer NOT NULL CHECK (base_deseada >= 0),
                cantidad_empleados integer NOT NULL CHECK (cantidad_empleados > 0),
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
                fecha_actualizacion timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
                actualizado_por uuid REFERENCES public.users(id) ON DELETE SET NULL
            );
        """))
        await conn.execute(text("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'caja_reparto_efectivo'
                      AND column_name = 'efectivo_negocio'
                      AND data_type = 'bigint'
                ) THEN
                    ALTER TABLE public.caja_reparto_efectivo
                    ALTER COLUMN efectivo_negocio TYPE numeric(12,2)
                    USING efectivo_negocio::numeric(12,2);
                END IF;
            END $$;
        """))
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS public.caja_recalculo_auditoria (
                id bigint GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY,
                caja_id integer NOT NULL REFERENCES public.caja(id) ON DELETE RESTRICT,
                usuario_id uuid NOT NULL REFERENCES public.users(id) ON DELETE RESTRICT,
                usuario_username character varying(50) NOT NULL,
                fecha timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
                valores_anteriores jsonb NOT NULL,
                valores_nuevos jsonb NOT NULL
            );
        """))
        await conn.execute(text("""
            CREATE INDEX IF NOT EXISTS idx_caja_recalculo_auditoria_caja_fecha
            ON public.caja_recalculo_auditoria (caja_id, fecha DESC);
        """))
        await conn.execute(text("""
            CREATE OR REPLACE FUNCTION public.bloquear_edicion_historial_recalculo_caja()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'El historial de recálculos de caja es inmutable.';
            END;
            $$;
        """))
        await conn.execute(text("""
            DROP TRIGGER IF EXISTS trg_caja_recalculo_auditoria_inmutable
            ON public.caja_recalculo_auditoria;
        """))
        await conn.execute(text("""
            CREATE TRIGGER trg_caja_recalculo_auditoria_inmutable
            BEFORE UPDATE OR DELETE OR TRUNCATE
            ON public.caja_recalculo_auditoria
            FOR EACH STATEMENT
            EXECUTE FUNCTION public.bloquear_edicion_historial_recalculo_caja();
        """))

    logger.info("==========================================================")
    logger.info("  ¡API Modular Inicializada en Raíz con Éxito (Lifespan)!")
    logger.info("  Documentación interactiva: http://127.0.0.1:8000/docs")
    logger.info("==========================================================")

    listener_task = asyncio.create_task(listen_for_mesa_events())
    try:
        yield
    finally:
        listener_task.cancel()
        with suppress(asyncio.CancelledError):
            await listener_task
        await engine.dispose()
        logger.info("Cerrando recursos de la API de forma segura.")

app = FastAPI(
    title="API FastAPI Modular sin SRC - SQL Puro",
    version="3.1.0",
    description="Estructura limpia basada en dominios directo en raíz sin Passlib",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://sjctko82r2nkwicxzroejmt3.2.24.87.5.sslip.io",
        "https://sjctko82r2nkwicxzroejmt3.2.24.87.5.sslip.io",
        "https://serviciocontigo.io",
    ],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inyección directa de rutas modulares verificadas sin prefijos redundantes
app.include_router(auth_router)
app.include_router(role_router)
app.include_router(user_router)
app.include_router(categorias_router)  # Incluye el router de categorías
app.include_router(productos_router)  # Incluye el router de productos
app.include_router(cajas_router)  # Incluye el router de cajas
app.include_router(mesa_router)  # Incluye el router de mesas
app.include_router(mesa_consumo_router)  # Incluye el router de consumo de mesas
app.include_router(prooveedores_router)  # Incluye el router de proveedores
app.include_router(empresa_router)  # Incluye el router de empresas
app.include_router(movimientos_router)  # Incluye el router de movimientos
app.include_router(metodo_pago_router)  # Incluye el router de métodos de pago
app.include_router(ingredientes_router)
app.include_router(producto_ingredientes_router)
app.include_router(mesa_consumo_ingrediente_router)
app.include_router(opciones_router)
app.include_router(pedido_router)
app.include_router(carta_router)
app.include_router(configuracion_router)
app.include_router(mesa_realtime_router)
