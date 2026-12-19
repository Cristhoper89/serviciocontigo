from fastapi import APIRouter, Depends, status, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from core.database import get_db
from core.security import get_current_user  # Nueva importación
from modules.cajas.cajas_schema import (
    CajasCreate,
    CajasCierreApertura,
    CajasCierreAperturaResponse,
    CajasComprobanteResponse,
    CajasResponse,
    CajaRecalculoAuditResponse,
    CajaRecalculoRequest,
    CajaRepartoEfectivoRequest,
    CajaRepartoEfectivoResponse,
    CajasUpdate,
)
from modules.cajas.cajas_service import CajasService

router = APIRouter(prefix="/cajas", tags=["Cajas"])

@router.get("/", response_model=list[CajasResponse], status_code=status.HTTP_200_OK)
async def read_cajas(
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    """Acceso restringido: Solo Administradores pueden listar cajas."""
    if current_user["role_name"] != "Administrador" and current_user["role_name"] != "Cajero":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    service = CajasService(db)
    return await service.get_all_cajas()

@router.post("/", response_model=CajasResponse, status_code=status.HTTP_201_CREATED)
async def add_caja(
    caja_in: CajasCreate, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    """Acceso restringido: Solo Administradores y Cajeros pueden registrar nuevas cajas."""
    if current_user["role_name"] != "Administrador" and current_user["role_name"] != "Cajero":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    service = CajasService(db)
    return await service.create_caja(caja_in)

@router.put("/{caja_id}", response_model=CajasResponse, status_code=status.HTTP_200_OK)
async def update_existing_caja(
    caja_id: int, 
    caja_data: CajasUpdate, 
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    """
    Endpoint Protegido por Token y RBAC:
    - Admin y cajero: Modifica a cualquier caja sin restricciones.
    """
    if current_user["role_name"] not in ["Administrador", "Cajero"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    service = CajasService(db)
    return await service.update_caja(caja_id, caja_data, current_user)

@router.patch("/{caja_id}/estado", response_model=CajasResponse, status_code=status.HTTP_200_OK)
async def change_caja_state(
    caja_id: int, 
    new_state: str,
    db: AsyncSession = Depends(get_db), 
    current_user: dict = Depends(get_current_user)
):
    """
    Endpoint Protegido por Token y RBAC:
    - Admin y cajero: Cambia el estado de una caja.
    """
    if current_user["role_name"] not in ["Administrador", "Cajero"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    service = CajasService(db)
    return await service.cambiar_estado_caja(caja_id, new_state, current_user["id"])


@router.post("/{caja_id}/cierre", response_model=CajasResponse, status_code=status.HTTP_200_OK)
async def close_caja(
    caja_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role_name"] not in ["Administrador", "Cajero"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    service = CajasService(db)
    return await service.cerrar_caja(caja_id, usuario_id=current_user["id"])


@router.post(
    "/{caja_id}/recalcular",
    response_model=CajaRecalculoAuditResponse,
    status_code=status.HTTP_200_OK,
)
async def recalculate_caja(
    caja_id: int,
    data: CajaRecalculoRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role_name"] != "Administrador":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo un administrador puede recalcular una caja.")
    return await CajasService(db).recalcular_caja(caja_id, data.password.get_secret_value(), current_user)


@router.get(
    "/{caja_id}/recalculos",
    response_model=list[CajaRecalculoAuditResponse],
    status_code=status.HTTP_200_OK,
)
async def read_caja_recalculos(
    caja_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role_name"] != "Administrador":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Solo un administrador puede consultar este historial.")
    return await CajasService(db).get_recalculos(caja_id)


@router.get("/{caja_id}/comprobante", response_model=CajasComprobanteResponse, status_code=status.HTTP_200_OK)
async def read_caja_comprobante(
    caja_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role_name"] not in ["Administrador", "Cajero"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    service = CajasService(db)
    return await service.get_comprobante(caja_id)


@router.get(
    "/{caja_id}/reparto-efectivo",
    response_model=CajaRepartoEfectivoResponse,
    status_code=status.HTTP_200_OK,
)
async def read_caja_reparto_efectivo(
    caja_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role_name"] not in ["Administrador", "Cajero"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    return await CajasService(db).get_reparto_efectivo(caja_id)


@router.put(
    "/{caja_id}/reparto-efectivo",
    response_model=CajaRepartoEfectivoResponse,
    status_code=status.HTTP_200_OK,
)
async def save_caja_reparto_efectivo(
    caja_id: int,
    data: CajaRepartoEfectivoRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role_name"] not in ["Administrador", "Cajero"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    return await CajasService(db).save_reparto_efectivo(caja_id, data, current_user["id"])


@router.post("/{caja_id}/cierre-apertura", response_model=CajasCierreAperturaResponse, status_code=status.HTTP_200_OK)
async def close_and_open_caja(
    caja_id: int,
    data: CajasCierreApertura,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user),
):
    if current_user["role_name"] not in ["Administrador", "Cajero"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Acceso denegado. Rol insuficiente.")
    service = CajasService(db)
    return await service.cerrar_caja(caja_id, data, current_user["id"])
