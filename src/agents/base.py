"""BaseAgent: nhận A2AMessage -> trả A2AMessage, tự đo latency và ghi agent_meta."""
from __future__ import annotations

import time
import traceback
from typing import Any, Dict, List, Optional

from .. import config
from ..bus import A2AMessage
from ..config import MODEL_NAME, MODEL_PARAMS_B
from ..llm.client import LLMUnavailable, get_client


class BaseAgent:
    name: str = "base_agent"
    uses_llm: bool = False

    def __init__(self, llm_enabled: Optional[bool] = None) -> None:
        self.bus = None
        self.llm_enabled = config.LLM_ENABLED if llm_enabled is None else llm_enabled
        self._llm = get_client() if (self.uses_llm and self.llm_enabled) else None

    # ------------------------------------------------------------------
    @property
    def llm(self):
        if self._llm is None and self.uses_llm and self.llm_enabled:
            self._llm = get_client()
        return self._llm

    def run(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Logic nghiệp vụ. Subclass override."""
        raise NotImplementedError

    # ------------------------------------------------------------------
    def handle(self, msg: A2AMessage) -> A2AMessage:
        t0 = time.perf_counter()
        self._tools_called: List[str] = []
        self._llm_calls: int = 0
        self._fallbacks: List[str] = []
        try:
            result = self.run(msg.payload)
            msg_type = "task_result"
        except Exception as exc:  # noqa: BLE001
            result = {
                "error": str(exc),
                "traceback": traceback.format_exc(limit=4),
            }
            msg_type = "error"

        latency_ms = round((time.perf_counter() - t0) * 1000, 2)
        meta: Dict[str, Any] = {
            "tools_called": self._tools_called,
            "latency_ms": latency_ms,
        }
        if self.uses_llm:
            meta["model"] = MODEL_NAME
            meta["params_b"] = MODEL_PARAMS_B
            meta["llm_calls"] = self._llm_calls
            meta["llm_enabled"] = bool(self.llm_enabled)
        if self._fallbacks:
            meta["fallbacks"] = self._fallbacks

        return A2AMessage(
            msg_id=self.bus.next_msg_id(msg.case_id) if self.bus else f"{msg.case_id}-x",
            case_id=msg.case_id,
            sender=self.name,
            recipient=msg.sender,
            type=msg_type,
            payload=result,
            agent_meta=meta,
        )

    # ------------------------------------------------------------------
    def call_tool(self, fn, *args, **kwargs):
        """Thực thi tool deterministic và ghi tên vào agent_meta."""
        self._tools_called.append(getattr(fn, "__name__", str(fn)))
        return fn(*args, **kwargs)

    def ask_llm_tool_choice(
        self,
        system: str,
        user: str,
        tools: List[Dict[str, Any]],
        default: List[str],
    ) -> List[str]:
        """LLM chọn tool nào cần gọi. Lỗi -> fallback về `default`.

        Tên tool trả về luôn được lọc theo whitelist nên LLM không thể
        làm hệ thống gọi thứ gì ngoài tool đã đăng ký.
        """
        allowed = {t["function"]["name"] for t in tools}
        if not (self.uses_llm and self.llm_enabled and self.llm):
            return default
        try:
            self._llm_calls += 1
            calls = self.llm.chat_tools(system, user, tools)
            chosen = [c["name"] for c in calls if c.get("name") in allowed]
            return chosen or default
        except LLMUnavailable as exc:
            if config.STRICT_LLM:
                raise
            self._fallbacks.append(f"tool_choice:{type(exc).__name__}")
            return default

    def ask_llm_json(
        self,
        system: str,
        user: str,
        schema_hint: str,
        default: Dict[str, Any],
        tag: str = "json",
    ) -> Dict[str, Any]:
        """LLM trả JSON nhãn. Lỗi -> fallback `default` (giá trị deterministic)."""
        if not (self.uses_llm and self.llm_enabled and self.llm):
            return default
        try:
            self._llm_calls += 1
            return self.llm.chat_json(system, user, schema_hint)
        except LLMUnavailable as exc:
            if config.STRICT_LLM:
                raise
            self._fallbacks.append(f"{tag}:{type(exc).__name__}")
            return default
