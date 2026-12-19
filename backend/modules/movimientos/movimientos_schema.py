from pydantic import BaseModel, Field, ConfigDict
from typing import Optional
from decimal import Decimal
from datetime import datetime
from uuid import UUID
from modules.metodos_pagos.metodo_pago_schema import (
    MetodoPagoDetalle,
    MetodoPagoEnum,
    MetodoPagoMovimientoEnum,
)

class MovimientoBase(BaseModel):
    estado: bool = Field(..., description="Estado del movimiento")
    propina: Decimal = Field(..., description="Valor de la propina")
    domicilio: Decimal = Field(..., description="Valor del domicilio")
    total: Decimal = Field(..., description="Valor total")
    id_caja: int = Field(..., description="ID de la caja asociada")
    metodo: MetodoPagoMovimientoEnum = Field(..., description="Método o tipo de pago")
    id_cliente: Optional[UUID] = Field(None, description="ID del cliente asociado")
    id_mesero: Optional[UUID] = Field(None, description="ID del mesero asociado")
    fecha_hora: Optional[datetime] = Field(None, description="Fecha y hora del movimiento")

class MovimientoCreate(MovimientoBase):
    id_caja: Optional[int] = Field(None, gt=0, description="ID de la caja asociada")
    id_mesa: Optional[int] = Field(None, gt=0, description="ID de la barra asociada")

class MovimientoResponse(MovimientoBase):
    id: int
    id_mesa: Optional[int] = Field(None, gt=0, description="ID de la barra asociada")
    caja_estado: Optional[str] = Field(None, description="Estado de la caja asociada")

    model_config = ConfigDict(from_attributes=True)

class MovimientoPaginaResponse(BaseModel):
    items: list[MovimientoResponse]
    page: int
    page_size: int
    total: int
    total_pages: int
    total_ingresos: Decimal

class MovimientoConsumoDetalle(BaseModel):
    id: int
    id_producto: int
    cantidad: int
    subtotal: Decimal
    notas: Optional[str] = None

class MovimientoPagoDetalleResponse(BaseModel):
    id: int
    movimiento_id: int
    valor: Decimal
    metodo: MetodoPagoEnum

class MovimientoDetalleResponse(BaseModel):
    consumos: list[MovimientoConsumoDetalle]
    pagos: list[MovimientoPagoDetalleResponse]

class MovimientoComprobanteConsumo(BaseModel):
    id: int
    id_producto: int
    nombre_producto: Optional[str] = None
    cantidad: int
    precio_unitario: Decimal
    descuento: Decimal
    subtotal: Decimal
    notas: Optional[str] = None

class MovimientoComprobanteResponse(BaseModel):
    movimiento: MovimientoResponse
    nombre_mesa: Optional[str] = None
    consumos: list[MovimientoComprobanteConsumo]

class MovimientoUpdate(BaseModel):
    estado: Optional[bool] = Field(None, description="Estado del movimiento")
    propina: Optional[Decimal] = Field(None, ge=0, description="Valor de la propina")
    domicilio: Optional[Decimal] = Field(None, description="Valor del domicilio")
    total: Optional[Decimal] = Field(None, description="Valor total")
    id_caja: Optional[int] = Field(None, description="ID de la caja asociada")
    metodo: Optional[MetodoPagoMovimientoEnum] = Field(None, description="Método o tipo de pago")
    pagos: Optional[list[MetodoPagoDetalle]] = Field(None, description="Desglose del método de pago")
    id_cliente: Optional[UUID] = Field(None, description="ID del cliente asociado")
    id_mesero: Optional[UUID] = Field(None, description="ID del mesero asociado")
    fecha_hora: Optional[datetime] = Field(None, description="Fecha y hora del movimiento")