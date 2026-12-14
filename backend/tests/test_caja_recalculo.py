import json
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4
from unittest.mock import patch

from fastapi import HTTPException

from modules.cajas.cajas_schema import CajasUpdate
from modules.cajas.cajas_service import CajasService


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


class RecalcularCajaTests(unittest.IsolatedAsyncioTestCase):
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
