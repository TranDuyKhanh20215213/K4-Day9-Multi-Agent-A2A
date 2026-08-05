"""In-process A2A message bus + trace writer.

Message có schema chuẩn (PLAN A §4) để chứng minh handoff thật giữa các agent.
`logging/trace.jsonl`: GHI ĐÈ mỗi lượt chạy (README §8), 1 dòng / message.
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from .config import LOG_DIR, TRACE_PATH

MESSAGE_TYPES = ("task_request", "task_result", "repair_request", "error")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass
class A2AMessage:
    msg_id: str
    case_id: str
    sender: str          # serialize thành "from"
    recipient: str       # serialize thành "to"
    type: str
    ts: str = field(default_factory=_now_iso)
    payload: Dict[str, Any] = field(default_factory=dict)
    agent_meta: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["from"] = d.pop("sender")
        d["to"] = d.pop("recipient")
        return {
            "msg_id": d["msg_id"],
            "case_id": d["case_id"],
            "from": d["from"],
            "to": d["to"],
            "type": d["type"],
            "ts": d["ts"],
            "payload": d["payload"],
            "agent_meta": d["agent_meta"],
        }


class TraceWriter:
    """Ghi trace.jsonl, thread-safe, truncate ở lần mở đầu tiên."""

    def __init__(self, path=TRACE_PATH) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._fh = None

    def open(self) -> "TraceWriter":
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "w", encoding="utf-8")  # "w" = ghi đè, không append
        return self

    def write(self, msg: A2AMessage) -> None:
        if self._fh is None:
            self.open()
        line = json.dumps(msg.to_dict(), ensure_ascii=False, default=str)
        with self._lock:
            self._fh.write(line + "\n")
            self._fh.flush()

    def close(self) -> None:
        with self._lock:
            if self._fh is not None:
                self._fh.close()
                self._fh = None

    def __enter__(self) -> "TraceWriter":
        return self.open()

    def __exit__(self, *exc) -> None:
        self.close()


class MessageBus:
    """Bus in-process: định tuyến message tới agent đã đăng ký và ghi trace."""

    def __init__(self, tracer: Optional[TraceWriter] = None) -> None:
        self.tracer = tracer
        self._agents: Dict[str, Any] = {}
        self._counters: Dict[str, int] = {}
        self._counter_lock = threading.Lock()

    # -------------------------------------------------------------- setup
    def register(self, agent) -> None:
        self._agents[agent.name] = agent
        agent.bus = self

    def next_msg_id(self, case_id: str) -> str:
        with self._counter_lock:
            n = self._counters.get(case_id, 0) + 1
            self._counters[case_id] = n
        return f"{case_id}-{n:02d}"

    def reset_case(self, case_id: str) -> None:
        with self._counter_lock:
            self._counters[case_id] = 0

    # -------------------------------------------------------------- io
    def log(self, msg: A2AMessage) -> None:
        if self.tracer is not None:
            self.tracer.write(msg)

    def send(
        self,
        case_id: str,
        sender: str,
        recipient: str,
        payload: Dict[str, Any],
        msg_type: str = "task_request",
    ) -> A2AMessage:
        """Gửi 1 message tới agent đích, log cả request lẫn result."""
        req = A2AMessage(
            msg_id=self.next_msg_id(case_id),
            case_id=case_id,
            sender=sender,
            recipient=recipient,
            type=msg_type,
            payload=payload,
        )
        self.log(req)

        agent = self._agents.get(recipient)
        if agent is None:
            err = A2AMessage(
                msg_id=self.next_msg_id(case_id),
                case_id=case_id,
                sender="bus",
                recipient=sender,
                type="error",
                payload={"error": f"unknown agent: {recipient}"},
            )
            self.log(err)
            return err

        res = agent.handle(req)
        self.log(res)
        return res
