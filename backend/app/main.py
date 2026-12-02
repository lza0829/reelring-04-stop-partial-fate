from __future__ import annotations
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.config import PROJECT_NAME
from app.routers import cameras, card, ingest, power, ring, stopkit
from app.seed import seed_if_empty
from app.services.stop import recover_pending_stops

seed_if_empty()
# 进程拉起：把停在「机位已停、片段册未改」接缝的中断停录回滚到按下之前。
recover_pending_stops()

app = FastAPI(title=PROJECT_NAME)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
for mod in (cameras, ingest, ring, power, card, stopkit):
    app.include_router(mod.router, prefix="/api")


@app.get("/api/健康")
def health_check():
    return {"产品": PROJECT_NAME, "状态": "正常"}
