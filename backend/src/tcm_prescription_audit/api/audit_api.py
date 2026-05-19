"""
audit_api.py
FastAPI 路由层

接口列表：
  POST /audit                单处方审核（三层融合）
  POST /audit/batch          批量审核
  POST /audit/session        跨处方会话审核
  POST /audit/trace          单处方审核 + 节点激活追踪
  GET  /audit/ucb-report     UCB 排序报告（处方级）
  GET  /stats                引擎统计
  GET  /health               健康检查
"""
from __future__ import annotations
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import Optional
import traceback

from ..services.audit_service import AuditService

app = FastAPI(
    title="中医处方智能审核系统",
    description="基于改进 Rete 算法 + 知识图谱 + ML 的三层融合审核引擎",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局服务实例（启动时初始化一次）
_service: Optional[AuditService] = None

def get_service() -> AuditService:
    global _service
    if _service is None:
        _service = AuditService()
    return _service


# ── Pydantic 模型 ────────────────────────────────────
class HerbItem(BaseModel):
    name: str
    dosage: float = Field(ge=0, description="日用量（克）")

class PrescriptionRequest(BaseModel):
    patient_name:    str = ""
    gender:          str = Field("male", pattern="^(male|female)$")
    age:             int = Field(0, ge=0)
    is_pregnant:     bool = False
    prescription_id: str = ""
    herbs: list[HerbItem]

class SessionRequest(BaseModel):
    patient:       str
    prescriptions: list[PrescriptionRequest]

class UCBReportRequest(BaseModel):
    herb_names:    list[str]
    ml_prediction: Optional[dict] = None


# ── 路由 ───────────────────────────────────────────
@app.on_event("startup")
async def startup():
    get_service()   # 预热，避免首次请求延迟


@app.post("/audit", summary="单处方三层融合审核")
async def audit(rx: PrescriptionRequest):
    try:
        svc = get_service()
        return svc.audit(rx.model_dump())
    except Exception as e:
        raise HTTPException(500, detail=str(e))


@app.post("/audit/batch", summary="批量处方审核")
async def audit_batch(prescriptions: list[PrescriptionRequest]):
    try:
        svc = get_service()
        return svc.audit_batch([rx.model_dump() for rx in prescriptions])
    except Exception as e:
        raise HTTPException(500, detail=str(e))


@app.post("/audit/session", summary="跨处方会话审核")
async def audit_session(req: SessionRequest):
    try:
        svc = get_service()
        return svc.audit_session(
            patient=req.patient,
            prescriptions=[rx.model_dump() for rx in req.prescriptions],
        )
    except Exception as e:
        raise HTTPException(500, detail=str(e))


@app.post("/audit/trace", summary="单处方审核（含节点激活追踪）")
async def audit_trace(rx: PrescriptionRequest):
    """
    在标准审核基础上附加 UCB 排序详情，
    前端可用于展示规则检查顺序。
    """
    try:
        svc = get_service()
        result = svc.audit(rx.model_dump())
        herb_names = [h.name for h in rx.herbs]
        ml_pred = result.get("ml_prediction")
        ucb_report = svc.get_ucb_report(herb_names, ml_pred)
        result["ucb_trace"] = ucb_report
        return result
    except Exception as e:
        raise HTTPException(500, detail=str(e))


@app.post("/audit/ucb-report", summary="UCB 排序报告（论文数据接口）")
async def ucb_report(req: UCBReportRequest):
    """
    返回指定药材组合下，各 Alpha 节点的 UCB 分数分解。
    用于论文图表和前端可视化展示。
    """
    try:
        svc = get_service()
        report = svc.get_ucb_report(req.herb_names, req.ml_prediction)
        if report is None:
            return {"message": "UCB 未启用"}
        return report
    except Exception as e:
        raise HTTPException(500, detail=str(e))


@app.get("/stats", summary="引擎节点统计")
async def stats():
    try:
        return get_service().get_stats()
    except Exception as e:
        raise HTTPException(500, detail=str(e))


@app.get("/health", summary="健康检查")
async def health():
    svc = get_service()
    return {
        "status": "ok",
        "ml_ready": svc.ml_service.ml_ready,
        "ucb_enabled": svc.engine._ucb_enabled,
        "total_runs": svc.stats_tracker.total_runs,
        "kg_nodes": svc.kg.stats()["total_nodes"],
    }
