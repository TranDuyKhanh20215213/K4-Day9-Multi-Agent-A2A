"""Ollama client: chat JSON-mode + tool-calling, temperature=0, seed=42.

Chỉ dùng `requests` để tránh phụ thuộc SDK. Mọi lỗi mạng/JSON được gói vào
`LLMUnavailable` để agent tự quyết định fallback deterministic.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any, Dict, List, Optional

import requests

from ..config import (
    LLM_MAX_RETRY,
    LLM_TIMEOUT_S,
    MODEL_NAME,
    NUM_PREDICT,
    OLLAMA_HOST,
    SEED,
    TEMPERATURE,
)


class LLMUnavailable(RuntimeError):
    """Ollama không phản hồi, trả rác, hoặc JSON không parse được sau khi retry."""


def _extract_json(text: str) -> Dict[str, Any]:
    """Bóc object JSON đầu tiên trong text (chống trường hợp model kèm lời dẫn)."""
    text = (text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise json.JSONDecodeError("no json object found", text or "", 0)


class LLMClient:
    def __init__(self, model: str = MODEL_NAME, host: str = OLLAMA_HOST) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self._session = requests.Session()
        self._lock = threading.Lock()
        self.calls = 0
        self.failures = 0

    # ------------------------------------------------------------------
    def _post(self, body: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self.host}/api/chat"
        resp = self._session.post(url, json=body, timeout=LLM_TIMEOUT_S)
        resp.raise_for_status()
        return resp.json()

    def _options(self) -> Dict[str, Any]:
        return {
            "temperature": TEMPERATURE,
            "seed": SEED,
            "top_p": 1.0,
            "num_predict": NUM_PREDICT,
        }

    # ------------------------------------------------------------------
    def chat_json(
        self,
        system: str,
        user: str,
        schema_hint: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Gọi model ở JSON mode, trả dict. Raise LLMUnavailable nếu thất bại."""
        prompt = user if not schema_hint else f"{user}\n\nTrả về JSON đúng dạng:\n{schema_hint}"
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "stream": False,
            "format": "json",
            "options": self._options(),
        }
        last_err: Optional[Exception] = None
        for attempt in range(LLM_MAX_RETRY + 1):
            try:
                with self._lock:
                    self.calls += 1
                data = self._post(body)
                content = (data.get("message") or {}).get("content", "")
                return _extract_json(content)
            except Exception as exc:  # noqa: BLE001 - gói mọi lỗi thành LLMUnavailable
                last_err = exc
                if attempt < LLM_MAX_RETRY:
                    time.sleep(0.4 * (attempt + 1))
        with self._lock:
            self.failures += 1
        raise LLMUnavailable(f"chat_json failed after {LLM_MAX_RETRY + 1} attempts: {last_err}")

    # ------------------------------------------------------------------
    def chat_tools(
        self,
        system: str,
        user: str,
        tools: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """Một lượt tool-calling: trả list [{'name':..., 'arguments': {...}}].

        Agent tầng 1 dùng hàm này để LLM tự CHỌN tool; việc thực thi tool
        luôn do Python làm, không do LLM.
        """
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "tools": tools,
            "options": self._options(),
        }
        last_err: Optional[Exception] = None
        for attempt in range(LLM_MAX_RETRY + 1):
            try:
                with self._lock:
                    self.calls += 1
                data = self._post(body)
                msg = data.get("message") or {}
                calls = []
                for tc in msg.get("tool_calls") or []:
                    fn = tc.get("function") or {}
                    args = fn.get("arguments")
                    if isinstance(args, str):
                        try:
                            args = json.loads(args)
                        except json.JSONDecodeError:
                            args = {}
                    calls.append({"name": fn.get("name"), "arguments": args or {}})
                if calls:
                    return calls
                last_err = RuntimeError("model returned no tool_calls")
            except Exception as exc:  # noqa: BLE001
                last_err = exc
            if attempt < LLM_MAX_RETRY:
                time.sleep(0.4 * (attempt + 1))
        with self._lock:
            self.failures += 1
        raise LLMUnavailable(f"chat_tools failed: {last_err}")

    # ------------------------------------------------------------------
    def health(self) -> bool:
        try:
            r = self._session.get(f"{self.host}/api/tags", timeout=10)
            return r.status_code == 200
        except Exception:  # noqa: BLE001
            return False


_CLIENT: Optional[LLMClient] = None
_CLIENT_LOCK = threading.Lock()


def get_client() -> LLMClient:
    global _CLIENT
    if _CLIENT is None:
        with _CLIENT_LOCK:
            if _CLIENT is None:
                _CLIENT = LLMClient()
    return _CLIENT
