import json
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from modules.cajas.cajas_schema import (
    CajaRepartoEfectivoRequest,
    CajasCreate,
    CajasCierreApertura,
    CajasUpdate,
)
from modules.cajas.reparto_efectivo import DENOMINACIONES_COP, calcular_reparto_efectivo

from core.logger import logger
from core.security import verify_password

class CajasService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def validar_sin_pedidos_abiertos(self, caja_id: int) -> None:
        result = await self.db.execute(text("""
            SELECT mesa_id, nombre
            FROM (
                SELECT DISTINCT
                    m.id AS mesa_id,
                    COALESCE(NULLIF(BTRIM(m.nombre), ''), 'Mesa ' || m.id::text) AS nombre
                FROM mesa m
                JOIN movimiento mov ON mov.id = m.id_mov
                WHERE m.tipo = 'mesa'
                  AND m.id_mov IS NOT NULL
                  AND mov.id_caja = :caja_id

                UNION

                SELECT DISTINCT
                    m.id AS mesa_id,
                    COALESCE(NULLIF(BTRIM(m.nombre), ''), 'Barra ' || m.id::text) AS nombre
                FROM mesa m
                JOIN barra b ON b.id_mesa = m.id
                JOIN movimiento mov ON mov.id = b.id_movimiento
                WHERE m.tipo = 'barra'
                  AND mov.id_caja = :caja_id
            ) AS pedidos_abiertos
            ORDER BY mesa_id;
        """), {"caja_id": caja_id})
        pedidos_abiertos = [row["nombre"] for row in result.mappings().all()]
        if pedidos_abiertos:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "No se puede cerrar la caja mientras haya pedidos abiertos en: "
                    f"{', '.join(pedidos_abiertos)}. Finalice o cancele esos pedidos primero."
                ),
            )

    async def get_all_cajas(self) -> list[dict]:
        logger.info("SQL Nativo: Consultando todos las cajas.")
        query = text("SELECT id, fecha, fecha_apertura, fecha_cierre, ingresos_efectivo, ingresos_tarjeta, ingresos_transferencia, egresos_efectivo, egresos_tarjeta, egresos_transferencia, total_propinas, balance_inicial, balance_final, efectivo_contado, diferencia_caja, notas_cierre, estado FROM caja ORDER BY id ASC;")
        result = await self.db.execute(query)
        return [dict(row) for row in result.mappings().all()]

    async def get_comprobante(self, caja_id: int) -> dict:
        caja_result = await self.db.execute(
            text("""
                SELECT c.id, c.fecha, c.fecha_apertura, c.fecha_cierre,
                       c.ingresos_efectivo, c.ingresos_tarjeta, c.ingresos_transferencia,
                       c.egresos_efectivo, c.egresos_tarjeta, c.egresos_transferencia,
                       c.total_propinas, c.balance_inicial, c.balance_final, c.efectivo_contado,
                       c.diferencia_caja, c.notas_cierre, c.estado,
                       u.nombre AS cierre_nombre, u.username AS cierre_username, u.email AS cierre_email,
                       (SELECT MIN(m.id) FROM movimiento m WHERE m.id_caja = c.id) AS factura_inicial,
                       (SELECT MAX(m.id) FROM movimiento m WHERE m.id_caja = c.id) AS factura_final
                FROM caja c
                LEFT JOIN users u ON u.id = c.id_usuario_cierre
                WHERE c.id = :id;
            """),
            {"id": caja_id},
        )
        caja = caja_result.mappings().first()
        if caja is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La caja solicitada no existe.")
        if str(caja["estado"]).strip().lower() != "cerrada":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="El comprobante solo está disponible para cajas cerradas.")

        sales_result = await self.db.execute(
            text("""
                WITH pagos_por_movimiento AS (
                    SELECT
                        movimiento_id,
                        COUNT(*) AS cantidad_pagos,
                        SUM(CASE WHEN LOWER(TRIM(metodo::text)) = 'efectivo' THEN valor ELSE 0 END) AS efectivo,
                        SUM(CASE WHEN LOWER(TRIM(metodo::text)) = 'tarjeta' THEN valor ELSE 0 END) AS tarjeta,
                        SUM(CASE WHEN LOWER(TRIM(metodo::text)) = 'transferencia' THEN valor ELSE 0 END) AS transferencia,
                        SUM(CASE WHEN LOWER(TRIM(metodo::text)) = 'rappi' THEN valor ELSE 0 END) AS rappi
                    FROM metodos_pagos
                    GROUP BY movimiento_id
                ),
                ventas AS (
                    SELECT
                        m.total,
                        m.propina,
                        m.domicilio,
                        m.metodo,
                        GREATEST(COALESCE(m.total, 0) - COALESCE(m.domicilio, 0), 0) AS ingreso,
                        COALESCE(p.cantidad_pagos, 0) AS cantidad_pagos,
                        COALESCE(p.efectivo, 0) AS pago_efectivo,
                        COALESCE(p.tarjeta, 0) AS pago_tarjeta,
                        COALESCE(p.transferencia, 0) AS pago_transferencia,
                        COALESCE(p.rappi, 0) AS pago_rappi
                    FROM movimiento m
                    LEFT JOIN pagos_por_movimiento p ON p.movimiento_id = m.id
                    WHERE m.id_caja = :id_caja
                      AND m.estado IS DISTINCT FROM FALSE
                      AND COALESCE(m.total, 0) > 0
                )
                SELECT
                    COALESCE(SUM(ingreso), 0) AS ventas,
                    COALESCE(SUM(propina), 0) AS propinas,
                    COALESCE(SUM(domicilio), 0) AS domicilios,
                    COUNT(*) AS ventas_count,
                    COALESCE(SUM(CASE
                        WHEN cantidad_pagos > 0 THEN pago_efectivo - COALESCE(domicilio, 0)
                        WHEN LOWER(TRIM(metodo::text)) = 'efectivo' THEN ingreso
                        WHEN LOWER(TRIM(metodo::text)) IN ('tarjeta', 'transferencia', 'rappi') THEN -COALESCE(domicilio, 0)
                        ELSE 0
                    END), 0) AS venta_efectivo,
                    COALESCE(SUM(CASE
                        WHEN cantidad_pagos > 0 THEN pago_tarjeta
                        WHEN LOWER(TRIM(metodo::text)) = 'tarjeta' THEN total
                        ELSE 0
                    END), 0) AS venta_tarjeta,
                    COALESCE(SUM(CASE
                        WHEN cantidad_pagos > 0 THEN pago_transferencia
                        WHEN LOWER(TRIM(metodo::text)) = 'transferencia' THEN total
                        ELSE 0
                    END), 0) AS venta_transferencia,
                    COALESCE(SUM(CASE
                        WHEN cantidad_pagos > 0 THEN pago_rappi
                        WHEN LOWER(TRIM(metodo::text)) = 'rappi' THEN total
                        ELSE 0
                    END), 0) AS venta_rappi
                FROM ventas;
            """),
            {"id_caja": caja_id},
        )
        sales = sales_result.mappings().one()

        expenses_result = await self.db.execute(
            text("SELECT COALESCE(SUM(valor), 0) FROM gasto WHERE id_caja = :id_caja;"),
            {"id_caja": caja_id},
        )
        recorded_expenses = expenses_result.scalar_one()
        classified_expenses = sum((
            caja["egresos_efectivo"] or 0,
            caja["egresos_tarjeta"] or 0,
            caja["egresos_transferencia"] or 0,
        ))

        discount_result = await self.db.execute(
            text("""
                SELECT COALESCE(SUM(mc.descuento * mc.cantidad), 0)
                FROM mesa_consumo mc
                JOIN movimiento m ON m.id = mc.id_mov
                WHERE m.id_caja = :id_caja
                  AND m.estado IS DISTINCT FROM FALSE
                  AND COALESCE(m.total, 0) > 0;
            """),
            {"id_caja": caja_id},
        )

        has_sales = sales["ventas_count"] > 0
        total_sales = sales["ventas"] if has_sales else sum((
            caja["ingresos_efectivo"] or 0,
            caja["ingresos_tarjeta"] or 0,
            caja["ingresos_transferencia"] or 0,
        ))
        tips = sales["propinas"] if has_sales else caja["total_propinas"] or 0
        domicilios = sales["domicilios"] if has_sales else None
        cash_sales = sales["venta_efectivo"] if has_sales else caja["ingresos_efectivo"] or 0
        card_sales = sales["venta_tarjeta"] if has_sales else caja["ingresos_tarjeta"] or 0
        transfer_sales = sales["venta_transferencia"] if has_sales else caja["ingresos_transferencia"] or 0
        rappi_sales = sales["venta_rappi"] if has_sales else 0
        expenses = max(recorded_expenses, classified_expenses)
        discounts = discount_result.scalar_one() if has_sales else None
        closing_user = None
        if caja["cierre_username"] and caja["cierre_email"]:
            closing_user = {
                "nombre": caja["cierre_nombre"],
                "username": caja["cierre_username"],
                "email": caja["cierre_email"],
            }

        return {
            "caja": {
                key: caja[key]
                for key in (
                    "id", "fecha", "fecha_apertura", "fecha_cierre", "ingresos_efectivo",
                    "ingresos_tarjeta", "ingresos_transferencia", "egresos_efectivo",
                    "egresos_tarjeta", "egresos_transferencia", "total_propinas",
                    "balance_inicial", "balance_final", "efectivo_contado",
                    "diferencia_caja", "notas_cierre", "estado",
                )
            },
            "ventas": total_sales,
            "venta_efectivo": cash_sales,
            "venta_tarjeta": card_sales,
            "venta_transferencia": transfer_sales,
            "venta_rappi": rappi_sales,
            "propinas": tips,
            "domicilios": domicilios,
            "gastos": expenses,
            "descuentos": discounts,
            "balance_final": caja["balance_final"] if caja["balance_final"] is not None else (
                (caja["balance_inicial"] or 0) + total_sales - expenses - tips
            ),
            "factura_inicial": caja["factura_inicial"],
            "factura_final": caja["factura_final"],
            "usuario_cierre": closing_user,
        }

    async def get_reparto_efectivo(self, caja_id: int) -> dict:
        comprobante = await self.get_comprobante(caja_id)
        result = await self.db.execute(
            text("""
                SELECT caja_id, conteo, base_deseada, cantidad_empleados,
                       efectivo_contado, base_asignada, base_faltante,
                       propina_por_empleado, propinas_repartidas, propinas_sin_repartir,
                       pagos_empleados, base_denominaciones, propinas_denominaciones,
                       propina_pendiente_efectivo, efectivo_negocio,
                       efectivo_negocio_denominaciones, fecha_actualizacion
                FROM public.caja_reparto_efectivo
                WHERE caja_id = :caja_id;
            """),
            {"caja_id": caja_id},
        )
        stored = result.mappings().first()
        if stored is None:
            return {
                "caja_id": caja_id,
                "guardado": False,
                "propinas_total": comprobante["propinas"],
            }
        return {
            **dict(stored),
            "guardado": True,
            "propinas_total": comprobante["propinas"],
        }

    async def save_reparto_efectivo(
        self,
        caja_id: int,
        data: CajaRepartoEfectivoRequest,
        usuario_id: UUID | None,
    ) -> dict:
        comprobante = await self.get_comprobante(caja_id)
        denominaciones = {str(valor) for valor in DENOMINACIONES_COP}
        desconocidas = set(data.cantidades) - denominaciones
        if desconocidas:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Denominaciones no reconocidas: {', '.join(sorted(desconocidas))}.",
            )
        if any(cantidad < 0 for cantidad in data.cantidades.values()):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Las cantidades de billetes y monedas no pueden ser negativas.",
            )

        conteo = {
            str(valor): data.cantidades.get(str(valor), 0)
            for valor in DENOMINACIONES_COP
        }
        reparto = calcular_reparto_efectivo(
            comprobante["propinas"],
            conteo,
            data.base_deseada,
            data.cantidad_empleados,
            data.empleados,
        )
        empleados = data.empleados[:data.cantidad_empleados]
        if empleados:
            for index, pago in enumerate(reparto["pagos_empleados"]):
                empleado = empleados[index] if index < len(empleados) else {}
                pago["nombre"] = str(empleado.get("nombre") or "").strip()
                pago["sueldo"] = max(0, int(empleado.get("sueldo") or 0))
        params = {
            "caja_id": caja_id,
            "conteo": json.dumps(reparto["conteo"]),
            "base_deseada": reparto["base_deseada"],
            "cantidad_empleados": reparto["cantidad_empleados"],
            "propinas_total": str(reparto["propinas_total"]),
            "efectivo_contado": reparto["efectivo_contado"],
            "base_asignada": reparto["base_asignada"],
            "base_faltante": reparto["base_faltante"],
            "propina_por_empleado": reparto["propina_por_empleado"],
            "propinas_repartidas": reparto["propinas_repartidas"],
            "propinas_sin_repartir": str(reparto["propinas_sin_repartir"]),
            "pagos_empleados": json.dumps(reparto["pagos_empleados"]),
            "base_denominaciones": json.dumps(reparto["base_denominaciones"]),
            "propinas_denominaciones": json.dumps(reparto["propinas_denominaciones"]),
            "propina_pendiente_efectivo": str(reparto["propina_pendiente_efectivo"]),
            "efectivo_negocio": str(reparto["efectivo_negocio"]),
            "efectivo_negocio_denominaciones": json.dumps(reparto["efectivo_negocio_denominaciones"]),
            "actualizado_por": usuario_id,
        }
        result = await self.db.execute(
            text("""
                INSERT INTO public.caja_reparto_efectivo (
                    caja_id, conteo, base_deseada, cantidad_empleados, propinas_total,
                    efectivo_contado, base_asignada, base_faltante, propina_por_empleado,
                    propinas_repartidas, propinas_sin_repartir, pagos_empleados,
                    base_denominaciones, propinas_denominaciones, propina_pendiente_efectivo,
                    efectivo_negocio, efectivo_negocio_denominaciones, actualizado_por
                ) VALUES (
                    :caja_id, CAST(:conteo AS jsonb), :base_deseada, :cantidad_empleados,
                    :propinas_total, :efectivo_contado, :base_asignada, :base_faltante,
                    :propina_por_empleado, :propinas_repartidas, :propinas_sin_repartir,
                    CAST(:pagos_empleados AS jsonb), CAST(:base_denominaciones AS jsonb),
                    CAST(:propinas_denominaciones AS jsonb), :propina_pendiente_efectivo,
                    :efectivo_negocio, CAST(:efectivo_negocio_denominaciones AS jsonb),
                    :actualizado_por
                )
                ON CONFLICT (caja_id) DO UPDATE SET
                    conteo = EXCLUDED.conteo,
                    base_deseada = EXCLUDED.base_deseada,
                    cantidad_empleados = EXCLUDED.cantidad_empleados,
                    propinas_total = EXCLUDED.propinas_total,
                    efectivo_contado = EXCLUDED.efectivo_contado,
                    base_asignada = EXCLUDED.base_asignada,
                    base_faltante = EXCLUDED.base_faltante,
                    propina_por_empleado = EXCLUDED.propina_por_empleado,
                    propinas_repartidas = EXCLUDED.propinas_repartidas,
                    propinas_sin_repartir = EXCLUDED.propinas_sin_repartir,
                    pagos_empleados = EXCLUDED.pagos_empleados,
                    base_denominaciones = EXCLUDED.base_denominaciones,
                    propinas_denominaciones = EXCLUDED.propinas_denominaciones,
                    propina_pendiente_efectivo = EXCLUDED.propina_pendiente_efectivo,
                    efectivo_negocio = EXCLUDED.efectivo_negocio,
                    efectivo_negocio_denominaciones = EXCLUDED.efectivo_negocio_denominaciones,
                    fecha_actualizacion = CURRENT_TIMESTAMP,
                    actualizado_por = EXCLUDED.actualizado_por
                RETURNING caja_id, conteo, base_deseada, cantidad_empleados,
                          efectivo_contado, base_asignada, base_faltante,
                          propina_por_empleado, propinas_repartidas, propinas_sin_repartir,
                          pagos_empleados, base_denominaciones, propinas_denominaciones,
                          propina_pendiente_efectivo, efectivo_negocio,
                          efectivo_negocio_denominaciones, fecha_actualizacion;
            """),
            params,
        )
        await self.db.commit()
        return {
            **dict(result.mappings().one()),
            "guardado": True,
            "propinas_total": comprobante["propinas"],
        }

    async def recalcular_caja(
        self,
        caja_id: int,
        password: str,
        current_user: dict,
    ) -> dict:
        if current_user["role_name"] != "Administrador":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Solo un administrador puede recalcular una caja.",
            )

        try:
            user_result = await self.db.execute(
                text("""
                    SELECT hashed_password
                    FROM users
                    WHERE id = :usuario_id AND is_active IS TRUE;
                """),
                {"usuario_id": current_user["id"]},
            )
            user = user_result.mappings().first()
            if user is None or not verify_password(password, user["hashed_password"]):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="La contraseña no es correcta.",
                )

            caja_result = await self.db.execute(
                text("""
                    SELECT
                        id, estado, balance_inicial,
                        ingresos_efectivo, ingresos_tarjeta, ingresos_transferencia,
                        egresos_efectivo, egresos_tarjeta, egresos_transferencia,
                        total_propinas, balance_final, efectivo_contado,
                        diferencia_caja, notas_cierre, fecha_apertura, fecha_cierre
                    FROM caja
                    WHERE id = :id
                    FOR UPDATE;
                """),
                {"id": caja_id},
            )
            caja = caja_result.mappings().first()
            if caja is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="La caja solicitada no existe.",
                )
            if str(caja["estado"]).strip().lower() != "cerrada":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Solo se pueden recalcular cajas cerradas.",
                )

            await self.validar_sin_pedidos_abiertos(caja_id)

            sales_result = await self.db.execute(
                text("""
                    WITH pagos_por_movimiento AS (
                        SELECT
                            movimiento_id,
                            COUNT(*) AS cantidad_pagos,
                            SUM(CASE WHEN LOWER(TRIM(metodo::text)) = 'efectivo' THEN valor ELSE 0 END) AS efectivo,
                            SUM(CASE WHEN LOWER(TRIM(metodo::text)) = 'tarjeta' THEN valor ELSE 0 END) AS tarjeta,
                            SUM(CASE WHEN LOWER(TRIM(metodo::text)) = 'transferencia' THEN valor ELSE 0 END) AS transferencia
                        FROM metodos_pagos
                        GROUP BY movimiento_id
                    ),
                    ventas AS (
                        SELECT
                            m.total,
                            m.propina,
                            m.domicilio,
                            m.metodo,
                            GREATEST(COALESCE(m.total, 0) - COALESCE(m.domicilio, 0), 0) AS ingreso,
                            COALESCE(p.cantidad_pagos, 0) AS cantidad_pagos,
                            COALESCE(p.efectivo, 0) AS pago_efectivo,
                            COALESCE(p.tarjeta, 0) AS pago_tarjeta,
                            COALESCE(p.transferencia, 0) AS pago_transferencia
                        FROM movimiento m
                        LEFT JOIN pagos_por_movimiento p ON p.movimiento_id = m.id
                        WHERE m.id_caja = :id_caja
                          AND m.estado IS DISTINCT FROM FALSE
                          AND COALESCE(m.total, 0) > 0
                    )
                    SELECT
                        COALESCE(SUM(ingreso), 0) AS total_ingresos,
                        COALESCE(SUM(propina), 0) AS total_propinas,
                        COUNT(*) AS ventas_count,
                        COALESCE(SUM(CASE
                            WHEN cantidad_pagos > 0 THEN pago_efectivo - COALESCE(domicilio, 0)
                            WHEN LOWER(TRIM(metodo::text)) = 'efectivo' THEN ingreso
                            WHEN LOWER(TRIM(metodo::text)) IN ('tarjeta', 'transferencia', 'rappi') THEN -COALESCE(domicilio, 0)
                            ELSE 0
                        END), 0) AS ingresos_efectivo,
                        COALESCE(SUM(CASE
                            WHEN cantidad_pagos > 0 THEN pago_tarjeta
                            WHEN LOWER(TRIM(metodo::text)) = 'tarjeta' THEN total
                            ELSE 0
                        END), 0) AS ingresos_tarjeta,
                        COALESCE(SUM(CASE
                            WHEN cantidad_pagos > 0 THEN pago_transferencia
                            WHEN LOWER(TRIM(metodo::text)) = 'transferencia' THEN total
                            ELSE 0
                        END), 0) AS ingresos_transferencia
                    FROM ventas;
                """),
                {"id_caja": caja_id},
            )
            sales = sales_result.mappings().one()
            if sales["ventas_count"] == 0:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="No hay ventas registradas para recalcular esta caja.",
                )

            expenses_result = await self.db.execute(
                text("SELECT COALESCE(SUM(valor), 0) FROM gasto WHERE id_caja = :id_caja;"),
                {"id_caja": caja_id},
            )
            recorded_expenses = Decimal(str(expenses_result.scalar_one() or 0))
            classified_expenses = sum(
                (
                    Decimal(str(caja["egresos_efectivo"] or 0)),
                    Decimal(str(caja["egresos_tarjeta"] or 0)),
                    Decimal(str(caja["egresos_transferencia"] or 0)),
                ),
                Decimal("0"),
            )
            total_expenses = max(recorded_expenses, classified_expenses)
            total_income = Decimal(str(sales["total_ingresos"] or 0))
            tips = Decimal(str(sales["total_propinas"] or 0))
            expected_balance = (
                Decimal(str(caja["balance_inicial"] or 0))
                + total_income
                - total_expenses
                - tips
            )
            difference = (
                Decimal(str(caja["efectivo_contado"])) - expected_balance
                if caja["efectivo_contado"] is not None
                else None
            )

            before = dict(caja)
            updated_result = await self.db.execute(
                text("""
                    UPDATE caja
                    SET ingresos_efectivo = :ingresos_efectivo,
                        ingresos_tarjeta = :ingresos_tarjeta,
                        ingresos_transferencia = :ingresos_transferencia,
                        total_propinas = :total_propinas,
                        balance_final = :balance_final,
                        diferencia_caja = :diferencia_caja
                    WHERE id = :id
                    RETURNING
                        id, estado, balance_inicial,
                        ingresos_efectivo, ingresos_tarjeta, ingresos_transferencia,
                        egresos_efectivo, egresos_tarjeta, egresos_transferencia,
                        total_propinas, balance_final, efectivo_contado,
                        diferencia_caja, notas_cierre, fecha_apertura, fecha_cierre;
                """),
                {
                    "id": caja_id,
                    "ingresos_efectivo": sales["ingresos_efectivo"],
                    "ingresos_tarjeta": sales["ingresos_tarjeta"],
                    "ingresos_transferencia": sales["ingresos_transferencia"],
                    "total_propinas": tips,
                    "balance_final": expected_balance,
                    "diferencia_caja": difference,
                },
            )
            after = dict(updated_result.mappings().one())

            audit_result = await self.db.execute(
                text("""
                    INSERT INTO caja_recalculo_auditoria (
                        caja_id, usuario_id, usuario_username,
                        valores_anteriores, valores_nuevos
                    )
                    VALUES (
                        :caja_id, :usuario_id, :usuario_username,
                        CAST(:valores_anteriores AS JSONB),
                        CAST(:valores_nuevos AS JSONB)
                    )
                    RETURNING id, caja_id, usuario_id, usuario_username, fecha;
                """),
                {
                    "caja_id": caja_id,
                    "usuario_id": current_user["id"],
                    "usuario_username": current_user["username"],
                    "valores_anteriores": json.dumps(before, default=str),
                    "valores_nuevos": json.dumps(after, default=str),
                },
            )
            audit = dict(audit_result.mappings().one())
            await self.db.commit()
            return {
                **audit,
                "valores_anteriores": json.loads(json.dumps(before, default=str)),
                "valores_nuevos": json.loads(json.dumps(after, default=str)),
            }
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception as error:
            await self.db.rollback()
            logger.error(f"Error al recalcular la caja {caja_id}: {error}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No fue posible recalcular la caja.",
            ) from error

    async def get_recalculos(self, caja_id: int) -> list[dict]:
        exists = await self.db.execute(
            text("SELECT 1 FROM caja WHERE id = :id;"),
            {"id": caja_id},
        )
        if exists.first() is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="La caja solicitada no existe.",
            )

        result = await self.db.execute(
            text("""
                SELECT
                    id, caja_id, usuario_id, usuario_username, fecha,
                    valores_anteriores, valores_nuevos
                FROM caja_recalculo_auditoria
                WHERE caja_id = :caja_id
                ORDER BY fecha DESC, id DESC;
            """),
            {"caja_id": caja_id},
        )
        return [dict(row) for row in result.mappings().all()]

    async def create_caja(self, caja_data: CajasCreate) -> dict:
        logger.info(f"SQL Nativo: Insertando caja {caja_data.fecha}")

        query = text("""
            INSERT INTO caja (
                fecha, fecha_apertura, ingresos_efectivo, ingresos_tarjeta, ingresos_transferencia,
                egresos_efectivo, egresos_tarjeta, egresos_transferencia, total_propinas,
                balance_inicial, balance_final, estado
            ) VALUES (
                :fecha, COALESCE(:fecha_apertura, CURRENT_TIMESTAMP), :ingresos_efectivo,
                :ingresos_tarjeta, :ingresos_transferencia, :egresos_efectivo, :egresos_tarjeta,
                :egresos_transferencia, :total_propinas, :balance_inicial, :balance_final, :estado
            )
            RETURNING id, fecha, fecha_apertura, fecha_cierre, ingresos_efectivo, ingresos_tarjeta,
                      ingresos_transferencia, egresos_efectivo, egresos_tarjeta,
                      egresos_transferencia, total_propinas, balance_inicial, balance_final,
                      estado;
        """)
        try:
            result = await self.db.execute(query, {
                "fecha": caja_data.fecha,
                "fecha_apertura": caja_data.fecha,
                "ingresos_efectivo": caja_data.ingresos_efectivo,
                "ingresos_tarjeta": caja_data.ingresos_tarjeta,
                "ingresos_transferencia": caja_data.ingresos_transferencia,
                "egresos_efectivo": caja_data.egresos_efectivo,
                "egresos_tarjeta": caja_data.egresos_tarjeta,
                "egresos_transferencia": caja_data.egresos_transferencia,
                "total_propinas": caja_data.total_propinas,
                "balance_inicial": caja_data.balance_inicial,
                "balance_final": caja_data.balance_final,
                "estado": caja_data.estado or "abierta"
            })
            await self.db.commit()
            return dict(result.mappings().first())
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error al insertar caja: {str(e)}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error interno del servidor.")
        
    async def update_caja(self, target_caja_id: int, caja_update: CajasUpdate, current_user: dict) -> dict:
        logger.info(f"Usuario '{current_user['username']}' intenta modificar la caja ID: {target_caja_id}")

        # Verificar que el usuario objetivo realmente exista en PostgreSQL
        check = await self.db.execute(
            text("SELECT id, estado FROM caja WHERE id = :id FOR UPDATE;"),
            {"id": target_caja_id},
        )
        caja = check.mappings().first()
        if caja is None:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La caja a modificar no existe.")
        if str(caja["estado"]).strip().lower() == "cerrada":
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Una caja cerrada no se puede modificar directamente. Usa el recálculo auditado.",
            )

        # Construcción dinámica de la sentencia UPDATE con SQL Puro
        update_fields = []
        params = {"id": target_caja_id}

        if caja_update.fecha is not None:
            update_fields.append("fecha = :fecha")
            params["fecha"] = caja_update.fecha

        if caja_update.ingresos_efectivo is not None:
            update_fields.append("ingresos_efectivo = :ingresos_efectivo")
            params["ingresos_efectivo"] = caja_update.ingresos_efectivo

        if caja_update.ingresos_tarjeta is not None:
            update_fields.append("ingresos_tarjeta = :ingresos_tarjeta")
            params["ingresos_tarjeta"] = caja_update.ingresos_tarjeta

        if caja_update.ingresos_transferencia is not None:
            update_fields.append("ingresos_transferencia = :ingresos_transferencia")
            params["ingresos_transferencia"] = caja_update.ingresos_transferencia

        if caja_update.egresos_efectivo is not None:
            update_fields.append("egresos_efectivo = :egresos_efectivo")
            params["egresos_efectivo"] = caja_update.egresos_efectivo

        if caja_update.egresos_tarjeta is not None:
            update_fields.append("egresos_tarjeta = :egresos_tarjeta")
            params["egresos_tarjeta"] = caja_update.egresos_tarjeta

        if caja_update.egresos_transferencia is not None:
            update_fields.append("egresos_transferencia = :egresos_transferencia")
            params["egresos_transferencia"] = caja_update.egresos_transferencia

        if caja_update.total_propinas is not None:
            update_fields.append("total_propinas = :total_propinas")
            params["total_propinas"] = caja_update.total_propinas

        if caja_update.balance_inicial is not None:
            update_fields.append("balance_inicial = :balance_inicial")
            params["balance_inicial"] = caja_update.balance_inicial

        if caja_update.balance_final is not None:
            update_fields.append("balance_final = :balance_final")
            params["balance_final"] = caja_update.balance_final

        if not update_fields:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No se enviaron datos para actualizar.")

        # Unificar campos en el string de SQL Nativo
        query_str = f"""
            UPDATE caja 
            SET {', '.join(update_fields)} 
            WHERE id = :id 
            RETURNING id, fecha, fecha_apertura, fecha_cierre, ingresos_efectivo, ingresos_tarjeta, ingresos_transferencia, egresos_efectivo, egresos_tarjeta, egresos_transferencia, total_propinas, balance_inicial, balance_final, estado;
        """
        
        try:
            result = await self.db.execute(text(query_str), params)
            await self.db.commit()
            return dict(result.mappings().first())
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error crítico en actualización SQL: {str(e)}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error al procesar los datos.")

    async def cambiar_estado_caja(
        self,
        target_caja_id: int,
        estado: str,
        usuario_id: UUID,
    ) -> dict:
        logger.info(f"Intentando cambiar el estado de la caja ID: {target_caja_id}")

        try:
            check = await self.db.execute(
                text("SELECT id, estado FROM caja WHERE id = :id FOR UPDATE;"),
                {"id": target_caja_id},
            )
            caja = check.mappings().first()
            if caja is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La caja a desactivar no existe.")

            if (
                str(caja["estado"]).strip().lower() == "cerrada"
                and str(estado).strip().lower() == "abierta"
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Una caja cerrada no se puede reabrir. Usa el recálculo auditado.",
                )

            if str(estado).strip().lower() == "cerrada":
                await self.validar_sin_pedidos_abiertos(target_caja_id)

            query = text("""
                UPDATE caja
                SET estado = :estado,
                    fecha_cierre = CASE
                        WHEN LOWER(TRIM(:estado)) = 'cerrada' THEN COALESCE(fecha_cierre, CURRENT_TIMESTAMP)
                        ELSE NULL
                    END,
                    id_usuario_cierre = CASE
                        WHEN LOWER(TRIM(:estado)) = 'cerrada' THEN COALESCE(id_usuario_cierre, :usuario_id)
                        ELSE NULL
                    END
                WHERE id = :id
                RETURNING id, fecha, fecha_apertura, fecha_cierre, ingresos_efectivo,
                          ingresos_tarjeta, ingresos_transferencia, egresos_efectivo,
                          egresos_tarjeta, egresos_transferencia, total_propinas,
                          balance_inicial, balance_final, estado;
            """)
            result = await self.db.execute(query, {
                "id": target_caja_id,
                "estado": estado,
                "usuario_id": usuario_id,
            })
            await self.db.commit()
            return dict(result.mappings().first())
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception as e:
            await self.db.rollback()
            logger.error(f"Error crítico al cambiar el estado de la caja: {str(e)}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Error al procesar los datos.")

    async def cerrar_caja(
        self,
        target_caja_id: int,
        apertura: CajasCierreApertura | None = None,
        usuario_id: UUID | None = None,
    ) -> dict:
        try:
            current_result = await self.db.execute(
                text("""
                    SELECT id, estado, balance_inicial, ingresos_efectivo, ingresos_tarjeta,
                           ingresos_transferencia, egresos_efectivo, egresos_tarjeta,
                           egresos_transferencia, total_propinas
                    FROM caja WHERE id = :id FOR UPDATE;
                """),
                {"id": target_caja_id},
            )
            current_caja = current_result.mappings().first()
            if current_caja is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="La caja actual no existe.")
            if str(current_caja["estado"]).strip().lower() != "abierta":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="La caja ya está cerrada.")

            await self.validar_sin_pedidos_abiertos(target_caja_id)

            income_result = await self.db.execute(text("""
                WITH pagos_por_movimiento AS (
                    SELECT
                        movimiento_id,
                        COUNT(*) AS cantidad_pagos,
                        SUM(CASE WHEN metodo = 'Efectivo' THEN valor ELSE 0 END) AS efectivo,
                        SUM(CASE WHEN metodo = 'Tarjeta' THEN valor ELSE 0 END) AS tarjeta,
                        SUM(CASE WHEN metodo = 'Transferencia' THEN valor ELSE 0 END) AS transferencia
                    FROM metodos_pagos
                    GROUP BY movimiento_id
                ),
                ventas AS (
                    SELECT
                        m.total,
                        m.propina,
                        m.domicilio,
                        m.metodo,
                        GREATEST(COALESCE(m.total, 0) - COALESCE(m.domicilio, 0), 0) AS ingreso,
                        COALESCE(p.cantidad_pagos, 0) AS cantidad_pagos,
                        COALESCE(p.efectivo, 0) AS pago_efectivo,
                        COALESCE(p.tarjeta, 0) AS pago_tarjeta,
                        COALESCE(p.transferencia, 0) AS pago_transferencia
                    FROM movimiento m
                    LEFT JOIN pagos_por_movimiento p ON p.movimiento_id = m.id
                    WHERE m.id_caja = :id_caja
                      AND m.estado IS DISTINCT FROM FALSE
                      AND COALESCE(m.total, 0) > 0
                )
                SELECT
                    COALESCE(SUM(ingreso), 0) AS total_ingresos,
                    COALESCE(SUM(propina), 0) AS total_propinas,
                    COUNT(*) AS ventas_count,
                    COALESCE(SUM(CASE
                        WHEN cantidad_pagos > 0 THEN pago_efectivo - COALESCE(domicilio, 0)
                        WHEN LOWER(TRIM(metodo::text)) = 'efectivo' THEN ingreso
                        WHEN LOWER(TRIM(metodo::text)) IN ('tarjeta', 'transferencia', 'rappi') THEN -COALESCE(domicilio, 0)
                        ELSE 0
                    END), 0) AS ingresos_efectivo,
                    COALESCE(SUM(CASE
                        WHEN cantidad_pagos > 0 THEN pago_tarjeta
                        WHEN LOWER(TRIM(metodo::text)) = 'tarjeta' THEN total
                        ELSE 0
                    END), 0) AS ingresos_tarjeta,
                    COALESCE(SUM(CASE
                        WHEN cantidad_pagos > 0 THEN pago_transferencia
                        WHEN LOWER(TRIM(metodo::text)) = 'transferencia' THEN total
                        ELSE 0
                    END), 0) AS ingresos_transferencia
                FROM ventas;
            """), {"id_caja": target_caja_id})
            income = income_result.mappings().one()

            expense_result = await self.db.execute(
                text("SELECT COALESCE(SUM(valor), 0) FROM gasto WHERE id_caja = :id_caja;"),
                {"id_caja": target_caja_id},
            )
            stored_expenses = sum((
                current_caja["egresos_efectivo"] or 0,
                current_caja["egresos_tarjeta"] or 0,
                current_caja["egresos_transferencia"] or 0,
            ))
            total_expenses = max(expense_result.scalar_one(), stored_expenses)
            has_sales = income["ventas_count"] > 0
            income_values = {
                "total_ingresos": income["total_ingresos"] if has_sales else sum((
                    current_caja["ingresos_efectivo"] or 0,
                    current_caja["ingresos_tarjeta"] or 0,
                    current_caja["ingresos_transferencia"] or 0,
                )),
                "total_propinas": income["total_propinas"] if has_sales else current_caja["total_propinas"] or 0,
                "ingresos_efectivo": income["ingresos_efectivo"] if has_sales else current_caja["ingresos_efectivo"] or 0,
                "ingresos_tarjeta": income["ingresos_tarjeta"] if has_sales else current_caja["ingresos_tarjeta"] or 0,
                "ingresos_transferencia": income["ingresos_transferencia"] if has_sales else current_caja["ingresos_transferencia"] or 0,
            }
            expected_balance = (
                (current_caja["balance_inicial"] or 0)
                + income_values["total_ingresos"]
                - total_expenses
                - income_values["total_propinas"]
            )
            difference = (
                apertura.efectivo_contado - expected_balance
                if apertura is not None
                else None
            )
            closed_result = await self.db.execute(text("""
                UPDATE caja
                SET estado = 'cerrada',
                    ingresos_efectivo = :ingresos_efectivo,
                    ingresos_tarjeta = :ingresos_tarjeta,
                    ingresos_transferencia = :ingresos_transferencia,
                    total_propinas = :total_propinas,
                    balance_final = :balance_final,
                    efectivo_contado = :efectivo_contado,
                    diferencia_caja = :diferencia_caja,
                    notas_cierre = :notas_cierre,
                    fecha_cierre = CURRENT_TIMESTAMP,
                    id_usuario_cierre = :id_usuario_cierre
                WHERE id = :id
                RETURNING id, fecha, fecha_apertura, fecha_cierre, ingresos_efectivo,
                          ingresos_tarjeta, ingresos_transferencia,
                          egresos_efectivo, egresos_tarjeta, egresos_transferencia, total_propinas,
                          balance_inicial, balance_final, efectivo_contado, diferencia_caja, notas_cierre, estado;
            """), {
                "id": target_caja_id,
                "ingresos_efectivo": income_values["ingresos_efectivo"],
                "ingresos_tarjeta": income_values["ingresos_tarjeta"],
                "ingresos_transferencia": income_values["ingresos_transferencia"],
                "total_propinas": income_values["total_propinas"],
                "balance_final": expected_balance,
                "efectivo_contado": apertura.efectivo_contado if apertura is not None else None,
                "diferencia_caja": difference,
                "notas_cierre": apertura.notas_cierre if apertura is not None else None,
                "id_usuario_cierre": usuario_id,
            })
            closed_caja = dict(closed_result.mappings().one())

            if apertura is not None:
                new_result = await self.db.execute(text("""
                    INSERT INTO caja (
                        fecha, fecha_apertura, ingresos_efectivo, ingresos_tarjeta, ingresos_transferencia,
                        egresos_efectivo, egresos_tarjeta, egresos_transferencia, total_propinas,
                        balance_inicial, balance_final, estado
                    ) VALUES (
                        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 0, 0, 0, 0, 0, 0, 0,
                        :balance_inicial, 0, 'abierta'
                    )
                    RETURNING id, fecha, fecha_apertura, fecha_cierre, ingresos_efectivo,
                              ingresos_tarjeta, ingresos_transferencia,
                              egresos_efectivo, egresos_tarjeta, egresos_transferencia, total_propinas,
                              balance_inicial, balance_final, efectivo_contado, diferencia_caja, notas_cierre, estado;
                """), {"balance_inicial": apertura.balance_inicial})
                nueva_caja = dict(new_result.mappings().one())
            else:
                nueva_caja = None

            await self.db.commit()
            if nueva_caja is not None:
                return {"caja_cerrada": closed_caja, "caja_nueva": nueva_caja}
            return closed_caja
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception as error:
            await self.db.rollback()
            logger.error(f"Error al cerrar la caja: {str(error)}")
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="No fue posible cerrar la caja.")

    async def cerrar_y_abrir_caja(
        self,
        target_caja_id: int,
        data: CajasCierreApertura,
        usuario_id: UUID | None = None,
    ) -> dict:
        return await self.cerrar_caja(target_caja_id, data, usuario_id)