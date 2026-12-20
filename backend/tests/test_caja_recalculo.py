import json
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

from fastapi import HTTPException

from modules.cajas.cajas_schema import CajasUpdate
from modules.cajas.cajas_service import CajasService
from modules.cajas.reparto_efectivo import calcular_reparto_efectivo


class FakeResult:
    def __init__(self, row=None, rows=None, scalar=None):
        self.row = row
        self.rows = rows or []
        self.scalar = scalar

    def mappings(self):
        return self

    def first(self):
        return self.row

    def one(self):
        return self.row

    def all(self):
        return self.rows

    def scalar_one(self):
        return self.scalar


class FakeSession:
    def __init__(self):
        self.user_id = uuid4()
        self.username = "admin"
        self.caja = {
            "id": 8,
            "estado": "cerrada",
            "balance_inicial": Decimal("500"),
            "ingresos_efectivo": Decimal("0"),
            "ingresos_tarjeta": Decimal("0"),
            "ingresos_transferencia": Decimal("90"),
            "egresos_efectivo": Decimal("0"),
            "egresos_tarjeta": Decimal("0"),
            "egresos_transferencia": Decimal("0"),
            "total_propinas": Decimal("0"),
            "balance_final": Decimal("590"),
            "efectivo_contado": Decimal("590"),
            "diferencia_caja": Decimal("0"),
            "notas_cierre": None,
            "fecha_apertura": datetime.now(timezone.utc),
            "fecha_cierre": datetime.now(timezone.utc),
        }
        self.updated = None
        self.audit_values = None
        self.committed = False
        self.rolled_back = False

    async def execute(self, statement, params=None):
        query = str(statement)
        if "SELECT hashed_password" in query:
            return FakeResult(row={"hashed_password": "hashed"})
        if "SELECT id, estado FROM caja WHERE id = :id FOR UPDATE" in query:
            return FakeResult(row={"id": 8, "estado": self.caja["estado"]})
        if "SELECT\n                        id, estado, balance_inicial" in query:
            return FakeResult(row=self.caja)
        if "SELECT mesa_id, nombre" in query:
            return FakeResult(rows=[])
        if "WITH pagos_por_movimiento" in query and "AS total_ingresos" in query:
            return FakeResult(row={
                "total_ingresos": Decimal("90"),
                "total_propinas": Decimal("0"),
                "ventas_count": 1,
                "ingresos_efectivo": Decimal("-10"),
                "ingresos_tarjeta": Decimal("0"),
                "ingresos_transferencia": Decimal("100"),
            })
        if "SELECT COALESCE(SUM(valor), 0) FROM gasto" in query:
            return FakeResult(scalar=Decimal("0"))
        if "UPDATE caja" in query:
            self.updated = params
            self.after = {
                **self.caja,
                "ingresos_efectivo": params["ingresos_efectivo"],
                "ingresos_tarjeta": params["ingresos_tarjeta"],
                "ingresos_transferencia": params["ingresos_transferencia"],
                "total_propinas": params["total_propinas"],
                "balance_final": params["balance_final"],
                "diferencia_caja": params["diferencia_caja"],
            }
            return FakeResult(row=self.after)
        if "INSERT INTO caja_recalculo_auditoria" in query:
            self.audit_values = params
            return FakeResult(row={
                "id": 3,
                "caja_id": params["caja_id"],
                "usuario_id": params["usuario_id"],
                "usuario_username": params["usuario_username"],
                "fecha": datetime.now(timezone.utc),
            })
        raise AssertionError(f"Consulta no esperada en prueba: {query}")

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


class FakeCloseSession:
    def __init__(self):
        self.caja = {
            "id": 8,
            "estado": "abierta",
            "balance_inicial": Decimal("500"),
            "ingresos_efectivo": Decimal("0"),
            "ingresos_tarjeta": Decimal("0"),
            "ingresos_transferencia": Decimal("0"),
            "egresos_efectivo": Decimal("0"),
            "egresos_tarjeta": Decimal("0"),
            "egresos_transferencia": Decimal("0"),
            "total_propinas": Decimal("0"),
        }
        self.income_query = None
        self.committed = False

    async def execute(self, statement, params=None):
        query = str(statement)
        if "SELECT id, estado, balance_inicial" in query:
            return FakeResult(row=self.caja)
        if "SELECT mesa_id, nombre" in query:
            return FakeResult(rows=[])
        if "WITH pagos_por_movimiento" in query and "AS total_ingresos" in query:
            self.income_query = query
            return FakeResult(row={
                "total_ingresos": Decimal("90"),
                "total_propinas": Decimal("0"),
                "ventas_count": 1,
                "ingresos_efectivo": Decimal("-10"),
                "ingresos_tarjeta": Decimal("0"),
                "ingresos_transferencia": Decimal("100"),
            })
        if "SELECT COALESCE(SUM(valor), 0) FROM gasto" in query:
            return FakeResult(scalar=Decimal("0"))
        if "UPDATE caja" in query:
            return FakeResult(row={**self.caja, **params, "estado": "cerrada"})
        raise AssertionError(f"Consulta no esperada en prueba: {query}")

    async def commit(self):
        self.committed = True

    async def rollback(self):
        pass


class FakeComprobanteSession:
    def __init__(self):
        self.sales_query = None

    async def execute(self, statement, params=None):
        query = str(statement)
        if "FROM caja c" in query:
            return FakeResult(row={
                "id": 8,
                "fecha": None,
                "fecha_apertura": None,
                "fecha_cierre": None,
                "ingresos_efectivo": Decimal("0"),
                "ingresos_tarjeta": Decimal("0"),
                "ingresos_transferencia": Decimal("0"),
                "egresos_efectivo": Decimal("0"),
                "egresos_tarjeta": Decimal("0"),
                "egresos_transferencia": Decimal("0"),
                "total_propinas": Decimal("0"),
                "balance_inicial": Decimal("100"),
                "balance_final": Decimal("225"),
                "efectivo_contado": None,
                "diferencia_caja": None,
                "notas_cierre": None,
                "estado": "cerrada",
                "cierre_nombre": "Cajero",
                "cierre_username": "cajero",
                "cierre_email": "cajero@example.com",
                "factura_inicial": 10,
                "factura_final": 10,
            })
        if "WITH pagos_por_movimiento" in query and "AS venta_rappi" in query:
            self.sales_query = query
            return FakeResult(row={
                "ventas": Decimal("125"),
                "propinas": Decimal("0"),
                "domicilios": Decimal("0"),
                "ventas_count": 1,
                "venta_efectivo": Decimal("0"),
                "venta_tarjeta": Decimal("0"),
                "venta_transferencia": Decimal("0"),
                "venta_rappi": Decimal("125"),
            })
        if "SELECT COALESCE(SUM(valor), 0) FROM gasto" in query:
            return FakeResult(scalar=Decimal("0"))
        if "SUM(mc.descuento * mc.cantidad)" in query:
            return FakeResult(scalar=Decimal("0"))
        raise AssertionError(f"Consulta no esperada en prueba: {query}")


class RecalcularCajaTests(unittest.IsolatedAsyncioTestCase):
    def test_pago_completo_suma_propina_y_sueldo(self):
        conteo = {
            "100000": 2,
            "50000": 4,
            "20000": 4,
            "10000": 4,
            "5000": 4,
            "2000": 4,
            "1000": 4,
        }
        empleados = [
            {"nombre": "Uno", "sueldo": 63000},
            {"nombre": "Dos", "sueldo": 63000},
        ]

        result = calcular_reparto_efectivo(
            Decimal("48200"), conteo, 0, 2, empleados
        )

        self.assertEqual(result["propina_por_empleado"], 24000)
        self.assertEqual(result["pagos_empleados"][0]["pago_completo"], 87000)
        self.assertEqual(result["pagos_empleados"][0]["sueldo"], 63000)
        self.assertEqual(result["pagos_empleados"][1]["pago_completo"], 87000)
    def test_base_prefiere_denominaciones_bajas_disponibles(self):
        conteo = {
            "100000": 3,
            "50000": 10,
            "20000": 1,
            "10000": 24,
            "5000": 1,
            "2000": 63,
            "1000": 1,
            "500": 34,
            "200": 69,
            "100": 36,
            "50": 14,
        }

        result = calcular_reparto_efectivo(Decimal("0"), conteo, 300000, 1)

        self.assertEqual(result["base_asignada"], 300000)
        self.assertNotIn("100000", result["base_denominaciones"])
    def test_reparto_usa_denominaciones_altas_y_separa_la_base(self):
        conteo = {
            "50000": 1,
            "20000": 1,
            "10000": 1,
            "5000": 2,
            "2000": 1,
            "1000": 1,
        }

        result = calcular_reparto_efectivo(Decimal("10000"), conteo, 21000, 2)

        self.assertEqual(result["propina_por_empleado"], 5000)
        self.assertEqual(result["propinas_repartidas"], 10000)
        self.assertEqual(result["base_asignada"], 21000)
        self.assertEqual(result["base_denominaciones"], {"20000": 1, "1000": 1})
        self.assertEqual(result["efectivo_negocio"], 62000)
        self.assertEqual(result["efectivo_negocio_denominaciones"]["50000"], 1)

    def test_reparto_encuentra_cambio_exacto_con_billetes_limitados(self):
        conteo = {"500": 1, "200": 3}

        result = calcular_reparto_efectivo(Decimal("600"), conteo, 0, 1)

        self.assertEqual(result["propina_por_empleado"], 600)
        self.assertEqual(result["pagos_empleados"][0]["denominaciones"], {"200": 3})

    def test_reparto_reserva_el_sobrante_antes_de_asignar_la_base(self):
        conteo = {"200": 3, "100": 3, "50": 4}

        result = calcular_reparto_efectivo(Decimal("1100"), conteo, 50, 3)

        self.assertEqual(result["propina_por_empleado"], 350)
        self.assertEqual(result["propinas_sin_repartir"], Decimal("50"))
        self.assertEqual(result["propinas_denominaciones"], {"50": 1})
        self.assertEqual(result["base_asignada"], 0)
        self.assertEqual(result["efectivo_negocio"], 0)

    def test_reparto_descuenta_propina_pendiente_si_no_hay_denominacion_exacta(self):
        result = calcular_reparto_efectivo(
            Decimal("50000"),
            {"100000": 1},
            0,
            1,
        )

        self.assertEqual(result["propina_pendiente_efectivo"], Decimal("50000"))
        self.assertEqual(result["efectivo_negocio"], Decimal("50000"))
        self.assertEqual(
            {key: count for key, count in result["efectivo_negocio_denominaciones"].items() if count},
            {"100000": 1},
        )

    def test_reparto_redondea_hacia_abajo_y_separa_el_sobrante(self):
        conteo = {"10000": 1, "1000": 9, "200": 3, "100": 3, "50": 2}

        result = calcular_reparto_efectivo(Decimal("10001"), conteo, 0, 3)

        self.assertEqual(result["propina_por_empleado"], 3300)
        self.assertEqual(result["propinas_repartidas"], 9900)
        self.assertEqual(result["propinas_sin_repartir"], Decimal("101"))
        self.assertEqual(result["propina_pendiente_efectivo"], Decimal("1"))

    async def test_comprobante_incluye_ventas_pagadas_con_rappi(self):
        db = FakeComprobanteSession()
        report = await CajasService(db).get_comprobante(8)

        self.assertEqual(report["venta_rappi"], Decimal("125"))
        self.assertIn("AS rappi", db.sales_query)
        self.assertIn("p.rappi", db.sales_query)

    async def test_cerrar_caja_incluye_domicilio_en_la_consulta_de_ventas(self):
        db = FakeCloseSession()
        service = CajasService(db)

        await service.cerrar_caja(8, usuario_id=uuid4())

        self.assertIn("m.domicilio", db.income_query)
        self.assertTrue(db.committed)

    async def test_recalcula_transferencia_y_audita_antes_y_despues(self):
        db = FakeSession()
        service = CajasService(db)
        current_user = {
            "id": db.user_id,
            "username": db.username,
            "role_name": "Administrador",
        }

        with patch("modules.cajas.cajas_service.verify_password", return_value=True):
            result = await service.recalcular_caja(8, "valid-password", current_user)

        self.assertEqual(db.updated["ingresos_efectivo"], Decimal("-10"))
        self.assertEqual(db.updated["ingresos_transferencia"], Decimal("100"))
        self.assertEqual(db.updated["balance_final"], Decimal("590"))
        self.assertEqual(result["valores_anteriores"]["ingresos_transferencia"], "90")
        self.assertEqual(result["valores_nuevos"]["ingresos_transferencia"], "100")
        self.assertEqual(result["valores_nuevos"]["ingresos_efectivo"], "-10")
        self.assertEqual(
            json.loads(db.audit_values["valores_anteriores"])["ingresos_transferencia"],
            "90",
        )
        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)

    async def test_contrasena_incorrecta_no_actualiza_ni_audita(self):
        db = FakeSession()
        service = CajasService(db)
        current_user = {
            "id": db.user_id,
            "username": db.username,
            "role_name": "Administrador",
        }

        with patch("modules.cajas.cajas_service.verify_password", return_value=False):
            with self.assertRaises(HTTPException) as error:
                await service.recalcular_caja(8, "wrong-password", current_user)

        self.assertEqual(error.exception.status_code, 403)
        self.assertIsNone(db.updated)
        self.assertIsNone(db.audit_values)
        self.assertFalse(db.committed)
        self.assertTrue(db.rolled_back)

    async def test_usuario_no_administrador_no_puede_recalcular(self):
        db = FakeSession()
        service = CajasService(db)

        with self.assertRaises(HTTPException) as error:
            await service.recalcular_caja(8, "password", {
                "id": db.user_id,
                "username": "cashier",
                "role_name": "Cajero",
            })

        self.assertEqual(error.exception.status_code, 403)
        self.assertFalse(db.committed)
        self.assertFalse(db.rolled_back)

    async def test_no_permite_recalcular_una_caja_abierta(self):
        db = FakeSession()
        db.caja["estado"] = "abierta"
        service = CajasService(db)
        current_user = {
            "id": db.user_id,
            "username": db.username,
            "role_name": "Administrador",
        }

        with patch("modules.cajas.cajas_service.verify_password", return_value=True):
            with self.assertRaises(HTTPException) as error:
                await service.recalcular_caja(8, "valid-password", current_user)

        self.assertEqual(error.exception.status_code, 409)
        self.assertIsNone(db.updated)
        self.assertIsNone(db.audit_values)
        self.assertFalse(db.committed)
        self.assertTrue(db.rolled_back)

    async def test_caja_cerrada_no_se_puede_editar_por_put(self):
        db = FakeSession()
        service = CajasService(db)

        with self.assertRaises(HTTPException) as error:
            await service.update_caja(
                8,
                CajasUpdate(balance_final=Decimal("1")),
                {"username": "admin"},
            )

        self.assertEqual(error.exception.status_code, 409)
        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)

    async def test_caja_cerrada_no_se_puede_reabrir_para_evitar_saltar_auditoria(self):
        db = FakeSession()
        service = CajasService(db)

        with self.assertRaises(HTTPException) as error:
            await service.cambiar_estado_caja(8, "abierta", db.user_id)

        self.assertEqual(error.exception.status_code, 409)
        self.assertTrue(db.rolled_back)
        self.assertFalse(db.committed)


if __name__ == "__main__":
    unittest.main()
