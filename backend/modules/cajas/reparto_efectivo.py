from decimal import Decimal, ROUND_DOWN
from functools import lru_cache


DENOMINACIONES_COP = (
    100000,
    50000,
    20000,
    10000,
    5000,
    2000,
    1000,
    500,
    200,
    100,
    50,
)


def _tomar_exactamente(monto: int, disponibles: dict[str, int]) -> dict[str, int] | None:
    cantidades = tuple(disponibles[str(denominacion)] for denominacion in DENOMINACIONES_COP)

    @lru_cache(maxsize=None)
    def buscar(indice: int, restante: int) -> tuple[int, ...] | None:
        if restante == 0:
            return (0,) * (len(DENOMINACIONES_COP) - indice)
        if indice == len(DENOMINACIONES_COP):
            return None

        denominacion = DENOMINACIONES_COP[indice]
        maximo = min(cantidades[indice], restante // denominacion)
        for cantidad in range(maximo, -1, -1):
            resultado = buscar(indice + 1, restante - cantidad * denominacion)
            if resultado is not None:
                return (cantidad, *resultado)
        return None

    resultado = buscar(0, monto)
    if resultado is None:
        return None
    return {
        str(denominacion): cantidad
        for denominacion, cantidad in zip(DENOMINACIONES_COP, resultado)
        if cantidad
    }


def _tomar_hasta(monto: int, disponibles: dict[str, int]) -> dict[str, int]:
    maximo = min(monto, _valor_denominaciones(disponibles))
    maximo -= maximo % 50
    for cantidad in range(maximo, -1, -50):
        usados = _tomar_exactamente(cantidad, disponibles)
        if usados is not None:
            return usados
    return {}


def _tomar_hasta_preferir_bajas(monto: int, disponibles: dict[str, int]) -> dict[str, int]:
    maximo = min(monto, _valor_denominaciones(disponibles))
    maximo -= maximo % 50
    bajas = tuple(reversed(DENOMINACIONES_COP))
    cantidades = tuple(disponibles[str(denominacion)] for denominacion in bajas)

    @lru_cache(maxsize=None)
    def buscar(indice: int, restante: int) -> tuple[int, ...] | None:
        if restante == 0:
            return (0,) * (len(bajas) - indice)
        if indice == len(bajas):
            return None

        denominacion = bajas[indice]
        disponible = cantidades[indice]
        maximo_cantidad = min(disponible, restante // denominacion)
        for cantidad in range(maximo_cantidad, -1, -1):
            resultado = buscar(indice + 1, restante - cantidad * denominacion)
            if resultado is not None:
                return (cantidad, *resultado)
        return None

    for objetivo in range(maximo, -1, -50):
        resultado = buscar(0, objetivo)
        if resultado is not None:
            return {
                str(denominacion): cantidad
                for denominacion, cantidad in zip(bajas, resultado)
                if cantidad
            }
    return {}


def _valor_denominaciones(cantidades: dict[str, int]) -> int:
    return sum(int(denominacion) * cantidad for denominacion, cantidad in cantidades.items())


def calcular_reparto_efectivo(
    propinas_total: Decimal,
    conteo: dict[str, int],
    base_deseada: int,
    cantidad_empleados: int,
    empleados: list[dict] | None = None,
) -> dict:
    disponibles = {
        str(denominacion): int(conteo.get(str(denominacion), 0))
        for denominacion in DENOMINACIONES_COP
    }
    efectivo_contado = _valor_denominaciones(disponibles)
    propinas = Decimal(str(propinas_total))
    objetivo_por_empleado = int(
        (propinas / cantidad_empleados).to_integral_value(rounding=ROUND_DOWN)
    )
    maximo_por_efectivo = efectivo_contado // cantidad_empleados
    propina_por_empleado = min(objetivo_por_empleado, maximo_por_efectivo)
    propina_por_empleado = propina_por_empleado // 50 * 50

    salarios = [
        max(0, int((empleados[index] if empleados and index < len(empleados) else {}).get("sueldo") or 0))
        for index in range(cantidad_empleados)
    ]

    reparto_completo = False
    while propina_por_empleado >= 0:
        intento_disponibles = disponibles.copy()
        pagos_empleados = []
        for numero in range(1, cantidad_empleados + 1):
            indice = numero - 1
            pago_completo = propina_por_empleado + salarios[indice]
            usado = _tomar_exactamente(pago_completo, intento_disponibles)
            if usado is None:
                break
            for denominacion, cantidad in usado.items():
                intento_disponibles[denominacion] -= cantidad
            pagos_empleados.append({
                "empleado": numero,
                "monto": propina_por_empleado,
                "sueldo": salarios[indice],
                "pago_completo": pago_completo,
                "denominaciones": usado,
            })
        if len(pagos_empleados) == cantidad_empleados:
            disponibles = intento_disponibles
            reparto_completo = True
            break
        if propina_por_empleado == 0 and not reparto_completo:
            break
        propina_por_empleado -= 50

    if propina_por_empleado == 0:
        pagos_empleados = []
        intento_disponibles = disponibles.copy()
        for numero in range(1, cantidad_empleados + 1):
            indice = numero - 1
            pago_completo = salarios[indice]
            usado = _tomar_exactamente(pago_completo, intento_disponibles) if pago_completo > 0 else {}
            if usado:
                for denominacion, cantidad in usado.items():
                    intento_disponibles[denominacion] -= cantidad
            pagos_empleados.append({
                "empleado": numero,
                "monto": 0,
                "sueldo": salarios[indice],
                "pago_completo": pago_completo,
                "denominaciones": usado or {},
            })
        disponibles = intento_disponibles

    propinas_repartidas = propina_por_empleado * cantidad_empleados
    propinas_sin_repartir = propinas - propinas_repartidas
    propina_reservada_objetivo = max(0, int(propinas_sin_repartir))
    propinas_denominaciones = _tomar_hasta(propina_reservada_objetivo, disponibles)
    for denominacion, cantidad in propinas_denominaciones.items():
        disponibles[denominacion] -= cantidad

    propina_reservada_efectivo = _valor_denominaciones(propinas_denominaciones)
    propina_pendiente_efectivo = max(0, propinas_sin_repartir - propina_reservada_efectivo)

    base_objetivo = min(base_deseada, _valor_denominaciones(disponibles))
    base_denominaciones = _tomar_hasta_preferir_bajas(base_objetivo, disponibles)
    for denominacion, cantidad in base_denominaciones.items():
        disponibles[denominacion] -= cantidad
    base_asignada = _valor_denominaciones(base_denominaciones)

    efectivo_negocio = max(
        Decimal("0"),
        Decimal(_valor_denominaciones(disponibles)) - propina_pendiente_efectivo,
    )

    return {
        "conteo": conteo,
        "efectivo_contado": efectivo_contado,
        "base_deseada": base_deseada,
        "base_asignada": base_asignada,
        "base_faltante": max(0, base_deseada - base_asignada),
        "base_denominaciones": base_denominaciones,
        "cantidad_empleados": cantidad_empleados,
        "propinas_total": propinas,
        "propina_por_empleado": propina_por_empleado,
        "propinas_repartidas": propinas_repartidas,
        "propinas_sin_repartir": propinas_sin_repartir,
        "pagos_empleados": pagos_empleados,
        "propinas_denominaciones": propinas_denominaciones,
        "propina_pendiente_efectivo": propina_pendiente_efectivo,
        "efectivo_negocio": efectivo_negocio,
        "efectivo_negocio_denominaciones": disponibles,
    }
