"""
patient_session.py —— 患者会话管理

跨处方审核的关键：需要把同一患者的多张处方关联起来。
会话就是"同一患者在一段时间内的所有处方集合"。
"""
from __future__ import annotations
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class PatientSession:
    """
    患者会话：聚合同一患者的多张处方，用于跨处方审核。
    """
    patient: str
    session_id: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    facts: list[dict] = field(default_factory=list)   # 该患者所有处方的 fact

    def add_fact(self, fact: dict):
        """加入一张处方的 fact"""
        fact["session_id"] = self.session_id
        fact["patient"]    = self.patient
        self.facts.append(fact)

    @property
    def herb_union(self) -> set[str]:
        """所有处方的药材并集（用于快速索引路由）"""
        names: set[str] = set()
        for f in self.facts:
            names.update(h["name"] for h in f.get("herb_items", []))
        return names

    @property
    def prescription_count(self) -> int:
        return len(self.facts)


class SessionStore:
    """
    内存中的会话存储。
    生产环境可替换为 Redis / 数据库后端。
    """

    def __init__(self):
        self._sessions: dict[str, PatientSession] = {}

    def get_or_create(self, patient: str) -> PatientSession:
        if patient not in self._sessions:
            session_id = f"{patient}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
            self._sessions[patient] = PatientSession(
                patient=patient,
                session_id=session_id,
            )
        return self._sessions[patient]

    def get(self, patient: str) -> Optional[PatientSession]:
        return self._sessions.get(patient)

    def clear_patient(self, patient: str):
        """清除患者会话（处方结束后调用）"""
        self._sessions.pop(patient, None)

    def all_sessions(self) -> list[PatientSession]:
        return list(self._sessions.values())
