from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from app.db import db
from app.services import stop as stop_svc

router = APIRouter(tags=["停录回执"])


@router.get("/停录回执")
def list_receipts():
    with db() as conn:
        return stop_svc.list_receipts(conn)


@router.get("/停录操作")
def list_ops():
    with db() as conn:
        return stop_svc.list_ops(conn)


class FaultIn(BaseModel):
    mode: str


@router.get("/测试/停录断点")
def get_fault():
    return {"fault": stop_svc.fault_mode()}


@router.post("/测试/停录断点")
def set_fault(body: FaultIn):
    return {"fault": stop_svc.set_fault_mode(body.mode)}


@router.post("/测试/恢复停录")
def recover():
    return {"rolled_back": stop_svc.recover_pending_stops()}
