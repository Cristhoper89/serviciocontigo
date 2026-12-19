import unittest
from decimal import Decimal

from fastapi import HTTPException

from modules.metodos_pagos.metodo_pago_schema import MetodoPagoDetalle, MetodoPagoMovimientoEnum
from modules.movimientos.movimientos_schema import MovimientoUpdate
from modules.movimientos.movimientos_service import MovimientoService


class FakeResult:
    def __init__(self, row=None):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeSession:
    def __init__(self, caja_estado="abierta", metodo="Efectivo", total=Decimal("12"), propina=Decimal("2")):
        self.caja_estado = caja_estado
        self.metodo = metodo
        self.total = total
        self.propina = propina
        self.update_params = None
        self.payment_values = []
        self.committed = False
        self.rolled_back = False

    async def execute(self, statement, params=None):
        query = str(statement)
        if "SELECT m.id, m.total, m.propina, m.metodo, m.estado, m.id_caja" in query:
            return FakeResult(row={
                "id": 8,
                "total": self.total,
                "propina": self.propina,
                "metodo": self.metodo,
                "estado": True,
                "id_caja": 4,
            })
        if "SELECT estado FROM caja WHERE id = :id FOR UPDATE" in query:
            return FakeResult(row={"estado": self.caja_estado})
        if "UPDATE movimiento" in query:
            self.update_params = params
            return FakeResult(row={
                "id": 8,
                "estado": True,
                "propina": params["propina"],
                "total": params["total"],
                "id_caja": 4,
                "metodo": params["metodo"],
                "id_cliente": None,
                "id_mesero": None,
                "fecha_hora": None,
            })
        if "DELETE FROM metodos_pagos" in query:
            return FakeResult()
        if "INSERT INTO metodos_pagos" in query:
            self.payment_values.append(params)
            return FakeResult()
        raise AssertionError(f"Consulta no esperada en prueba: {query}")

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


class EditarPropinaTests(unittest.IsolatedAsyncioTestCase):
    async def test_editar_propina_actualiza_total_y_pago_en_una_caja_abierta(self):
        db = FakeSession()
        updated = await MovimientoService(db).update_movimiento(
            8,
            MovimientoUpdate(
                propina=Decimal("5"),
                total=Decimal("15"),
                metodo=MetodoPagoMovimientoEnum.efectivo,
                pagos=[MetodoPagoDetalle(metodo="Efectivo", valor=Decimal("15"))],
            ),
            {"username": "cajero"},
        )

        self.assertEqual(updated["propina"], Decimal("5"))
        self.assertEqual(updated["total"], Decimal("15"))
        self.assertEqual(db.payment_values[0]["valor"], Decimal("15"))
        self.assertTrue(db.committed)
        self.assertFalse(db.rolled_back)

    async def test_editar_propina_no_se_permite_en_caja_cerrada(self):
        db = FakeSession(caja_estado="cerrada")

        with self.assertRaises(HTTPException) as error:
            await MovimientoService(db).update_movimiento(
                8,
                MovimientoUpdate(
                    propina=Decimal("0"),
                    metodo=MetodoPagoMovimientoEnum.efectivo,
                    pagos=[MetodoPagoDetalle(metodo="Efectivo", valor=Decimal("10"))],
                ),
                {"username": "cajero"},
            )

        self.assertEqual(error.exception.status_code, 400)
        self.assertIsNone(db.update_params)
        self.assertTrue(db.rolled_back)

    async def test_quitar_propina_puede_dejar_un_pago_mixto_en_un_solo_metodo(self):
        db = FakeSession(metodo="Mixto")
        updated = await MovimientoService(db).update_movimiento(
            8,
            MovimientoUpdate(
                propina=Decimal("0"),
                total=Decimal("10"),
                metodo=MetodoPagoMovimientoEnum.tarjeta,
                pagos=[MetodoPagoDetalle(metodo="Tarjeta", valor=Decimal("10"))],
            ),
            {"username": "cajero"},
        )

        self.assertEqual(updated["metodo"], MetodoPagoMovimientoEnum.tarjeta)
        self.assertEqual(db.payment_values[0]["valor"], Decimal("10"))
        self.assertEqual(db.payment_values[0]["metodo"], "Tarjeta")
        self.assertTrue(db.committed)


if __name__ == "__main__":
    unittest.main()
