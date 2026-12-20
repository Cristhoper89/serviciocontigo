from pydantic import BaseModel, Field, ConfigDict, SecretStr
from typing import Any, Optional
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

class CajasBase(BaseModel):
    fecha: Optional[datetime] = Field(None, description="Fecha de la caja")
    ingresos_efectivo: Optional[float] = Field(None, description="Ingreso en efectivo")
    ingresos_tarjeta: Optional[float] = Field(None, description="Ingreso con tarjeta")
    ingresos_transferencia: Optional[float] = Field(None, description="Ingreso por transferencia")
    egresos_efectivo: Optional[float] = Field(None, description="Egreso en efectivo")
    egresos_tarjeta: Optional[float] = Field(None, description="Egreso con tarjeta")
    egresos_transferencia: Optional[float] = Field(None, description="Egreso por transferencia")
    total_propinas: Optional[float] = Field(None, description="Total de propina")
    balance_inicial: Optional[float] = Field(None, description="Balance inicial de la caja")
    balance_final: Optional[float] = Field(None, description="Balance final de la caja")
    efectivo_contado: Optional[float] = Field(None, description="Efectivo contado al cierre")
    diferencia_caja: Optional[float] = Field(None, description="Diferencia entre efectivo contado y balance esperado")
    notas_cierre: Optional[str] = Field(None, description="Notas del cierre de caja")
    estado: Optional[str] = Field("abierta", description="Estado de la caja (abierta/cerrada)")
class CajasCreate(CajasBase):
    pass

class CajasResponse(CajasBase):
    id: int
    fecha_apertura: Optional[datetime] = Field(None, description="Fecha y hora exactas de apertura")
    fecha_cierre: Optional[datetime] = Field(None, description="Fecha y hora exactas de cierre")

    model_config = ConfigDict(from_attributes=True)

class CajasUpdate(BaseModel):
    fecha: Optional[datetime] = Field(None, description="Fecha de la caja")
    ingresos_efectivo: Optional[float] = Field(None, description="Ingreso en efectivo")
    ingresos_tarjeta: Optional[float] = Field(None, description="Ingreso con tarjeta")
    ingresos_transferencia: Optional[float] = Field(None, description="Ingreso por transferencia")
    egresos_efectivo: Optional[float] = Field(None, description="Egreso en efectivo")
    egresos_tarjeta: Optional[float] = Field(None, description="Egreso con tarjeta")
    egresos_transferencia: Optional[float] = Field(None, description="Egreso por transferencia")
    total_propinas: Optional[float] = Field(None, description="Total de propina")
    balance_inicial: Optional[float] = Field(None, description="Balance inicial de la caja")
    balance_final: Optional[float] = Field(None, description="Balance final de la caja")

class CajasChangeState(BaseModel):
    id: int
    estado: str = Field("cerrada", description="Nuevo estado de la caja (abierta/cerrada)")

    model_config = ConfigDict(from_attributes=True)


class CajasCierreApertura(BaseModel):
    efectivo_contado: Decimal = Field(..., ge=0)
    balance_inicial: Decimal = Field(..., ge=0)
    notas_cierre: Optional[str] = Field(None, max_length=500)


class CajasCierreAperturaResponse(BaseModel):
    caja_cerrada: CajasResponse
    caja_nueva: CajasResponse


class CajaRecalculoRequest(BaseModel):
    password: SecretStr = Field(..., min_length=1, max_length=100)


class CajaRecalculoAuditResponse(BaseModel):
    id: int
    caja_id: int
    usuario_id: UUID
    usuario_username: str
    fecha: datetime
    valores_anteriores: dict[str, Any]
    valores_nuevos: dict[str, Any]


class CajasComprobanteCajaResponse(BaseModel):
    id: int
    fecha: date | datetime | None = None
    fecha_apertura: Optional[datetime] = None
    fecha_cierre: Optional[datetime] = None
    ingresos_efectivo: Optional[float] = None
    ingresos_tarjeta: Optional[float] = None
    ingresos_transferencia: Optional[float] = None
    egresos_efectivo: Optional[float] = None
    egresos_tarjeta: Optional[float] = None
    egresos_transferencia: Optional[float] = None
    total_propinas: Optional[float] = None
    balance_inicial: Optional[float] = None
    balance_final: Optional[float] = None
    efectivo_contado: Optional[float] = None
    diferencia_caja: Optional[float] = None
    notas_cierre: Optional[str] = None
    estado: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class CajasComprobanteUsuario(BaseModel):
    nombre: Optional[str] = None
    username: str
    email: str


class CajasComprobanteResponse(BaseModel):
    caja: CajasComprobanteCajaResponse
    ventas: Decimal
    venta_efectivo: Decimal
    venta_tarjeta: Decimal
    venta_transferencia: Decimal
    venta_rappi: Decimal
    propinas: Decimal
    domicilios: Optional[Decimal]
    gastos: Decimal
    descuentos: Optional[Decimal]
    balance_final: Decimal
    factura_inicial: Optional[int]
    factura_final: Optional[int]
    usuario_cierre: Optional[CajasComprobanteUsuario]


class CajaRepartoEfectivoRequest(BaseModel):
    cantidades: dict[str, int]
    base_deseada: int = Field(..., ge=0)
    cantidad_empleados: int = Field(..., ge=1)
    empleados: list[dict[str, Any]] = Field(default_factory=list)


class CajaRepartoEfectivoResponse(BaseModel):
    caja_id: int
    guardado: bool
    propinas_total: Decimal
    conteo: Optional[dict[str, int]] = None
    efectivo_contado: Optional[int] = None
    base_deseada: Optional[int] = None
    base_asignada: Optional[int] = None
    base_faltante: Optional[int] = None
    base_denominaciones: Optional[dict[str, int]] = None
    cantidad_empleados: Optional[int] = None
    propina_por_empleado: Optional[int] = None
    propinas_repartidas: Optional[int] = None
    propinas_sin_repartir: Optional[Decimal] = None
    pagos_empleados: Optional[list[dict[str, Any]]] = None
    propinas_denominaciones: Optional[dict[str, int]] = None
    propina_pendiente_efectivo: Optional[Decimal] = None
    efectivo_negocio: Optional[Decimal] = None
    efectivo_negocio_denominaciones: Optional[dict[str, int]] = None
    fecha_actualizacion: Optional[datetime] = None
