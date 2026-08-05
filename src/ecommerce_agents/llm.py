from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


MODEL_NAME = "llama-3.1-8b-instant"
MODEL_PARAMETER_SIZE = "8B"
API_URL = "https://api.groq.com/openai/v1/chat/completions"


class ModelConfigurationError(RuntimeError):
    pass


class ModelCallError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelDecision:
    primary_issue: str
    root_cause: str
    recommended_action: str
    confidence: float
    rationale: str
    usage: dict[str, int]


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


class GroqPolicyModel:
    provider = "groq"
    model_name = MODEL_NAME
    parameter_size = MODEL_PARAMETER_SIZE

    def __init__(
        self,
        api_key: str,
        timeout_seconds: int = 30,
        max_retries: int = 5,
        min_interval_seconds: float = 4.5,
    ):
        if not api_key:
            raise ModelConfigurationError(
                "Missing GROQ_API_KEY. Add it to .env or run with --no-model for offline verification."
            )
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.min_interval_seconds = min_interval_seconds
        self.last_call_started_at: float | None = None
        self.calls = 0
        self.successful_calls = 0
        self.failed_calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    @classmethod
    def from_root(cls, root_dir: Path) -> "GroqPolicyModel":
        load_dotenv(root_dir / ".env")
        return cls(os.environ.get("GROQ_API_KEY", ""))

    def decide(self, facts: dict[str, Any]) -> ModelDecision:
        self.calls += 1
        body = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                {
                    "role": "user",
                    "content": "Classify this case from verified facts:\n"
                    + json.dumps(facts, ensure_ascii=False, sort_keys=True),
                },
            ],
            "tools": [self._decision_tool()],
            "tool_choice": {
                "type": "function",
                "function": {"name": "submit_policy_decision"},
            },
            "temperature": 0,
            "seed": 42,
            "max_completion_tokens": 220,
        }
        request = urllib.request.Request(
            API_URL,
            data=json.dumps(body).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "olist-dispute-agents/1.0",
            },
            method="POST",
        )

        last_error: Exception | None = None
        for attempt in range(self.max_retries):
            self._pace_requests()
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                decision = self._parse_response(payload)
                self.successful_calls += 1
                self.prompt_tokens += decision.usage.get("prompt_tokens", 0)
                self.completion_tokens += decision.usage.get("completion_tokens", 0)
                return decision
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                last_error = ModelCallError(f"Groq HTTP {exc.code}: {detail}")
                if exc.code not in {429, 500, 502, 503, 504}:
                    break
            except (
                urllib.error.URLError,
                TimeoutError,
                json.JSONDecodeError,
                KeyError,
                IndexError,
                AttributeError,
                TypeError,
                ValueError,
            ) as exc:
                last_error = ModelCallError(f"Invalid model response: {exc}")

            if attempt + 1 < self.max_retries:
                delay = 2**attempt
                if isinstance(last_error, ModelCallError) and "HTTP 429" in str(last_error):
                    delay = max(delay, 10)
                time.sleep(delay)

        self.failed_calls += 1
        raise last_error or ModelCallError("Unknown model call failure")

    def stats(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "model": self.model_name,
            "parameter_size": self.parameter_size,
            "calls": self.calls,
            "successful_calls": self.successful_calls,
            "failed_calls": self.failed_calls,
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }

    @staticmethod
    def _parse_response(payload: dict[str, Any]) -> ModelDecision:
        message = payload["choices"][0]["message"]
        tool_calls = message.get("tool_calls") or []
        if tool_calls:
            parsed = json.loads(tool_calls[0]["function"]["arguments"])
        else:
            parsed = json.loads(message["content"])
        confidence = float(parsed["confidence"])
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be in [0, 1]")
        usage = payload.get("usage") or {}
        return ModelDecision(
            primary_issue=str(parsed["primary_issue"]),
            root_cause=str(parsed["root_cause"]),
            recommended_action=str(parsed["recommended_action"]),
            confidence=confidence,
            rationale=str(parsed.get("rationale", ""))[:300],
            usage={
                "prompt_tokens": int(usage.get("prompt_tokens", 0)),
                "completion_tokens": int(usage.get("completion_tokens", 0)),
            },
        )

    def _pace_requests(self) -> None:
        now = time.monotonic()
        if self.last_call_started_at is not None:
            remaining = self.min_interval_seconds - (now - self.last_call_started_at)
            if remaining > 0:
                time.sleep(remaining)
        self.last_call_started_at = time.monotonic()

    @staticmethod
    def _decision_tool() -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": "submit_policy_decision",
                "description": "Submit the first matching EC_POLICY_V2 decision from verified boolean facts.",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "primary_issue": {
                            "type": "string",
                            "enum": [
                                "canceled_order_paid",
                                "unavailable_order_paid",
                                "late_delivery_seller",
                                "late_delivery_logistics",
                                "valid_split_payment",
                                "unsupported_late_claim",
                            ],
                        },
                        "root_cause": {
                            "type": "string",
                            "enum": [
                                "ORDER_CANCELED_AFTER_PAYMENT",
                                "ORDER_UNAVAILABLE_AFTER_PAYMENT",
                                "SELLER_HANDOFF_AFTER_LIMIT",
                                "CARRIER_DELIVERED_AFTER_ESTIMATE",
                                "MULTIPLE_PAYMENTS_RECONCILED",
                                "DELIVERY_WITHIN_ESTIMATE",
                            ],
                        },
                        "recommended_action": {
                            "type": "string",
                            "enum": [
                                "issue_full_refund",
                                "refund_freight",
                                "explain_valid_split_payment",
                                "reject_late_refund",
                            ],
                        },
                        "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                        "rationale": {"type": "string", "maxLength": 200},
                    },
                    "required": [
                        "primary_issue",
                        "root_cause",
                        "recommended_action",
                        "confidence",
                        "rationale",
                    ],
                },
            },
        }

    @staticmethod
    def _system_prompt() -> str:
        return """You are the policy reasoning agent for Olist e-commerce disputes.
Use only the supplied verified facts. Apply EC_POLICY_V2 in this exact priority order:
1 canceled_order_paid: order_status is canceled and is_paid; ORDER_CANCELED_AFTER_PAYMENT; issue_full_refund.
2 unavailable_order_paid: order_status is unavailable and is_paid; ORDER_UNAVAILABLE_AFTER_PAYMENT; issue_full_refund.
3 late_delivery_seller: delivered_late and has_late_handoff_seller; SELLER_HANDOFF_AFTER_LIMIT; refund_freight.
4 late_delivery_logistics: delivered_late without has_late_handoff_seller; CARRIER_DELIVERED_AFTER_ESTIMATE; refund_freight.
5 valid_split_payment: has_split_payment and reconciled; MULTIPLE_PAYMENTS_RECONCILED; explain_valid_split_payment.
6 unsupported_late_claim: all remaining cases; DELIVERY_WITHIN_ESTIMATE; reject_late_refund.
Evaluate rules from 1 through 6 and stop at the first matching rule.
Examples:
- unavailable + is_paid true always selects unavailable_order_paid, even if delivery flags are false.
- delivered_late false + has_split_payment true + reconciled true selects valid_split_payment.
Always call submit_policy_decision exactly once. Its rationale must summarize which verified signals matched, under 30 words.
Do not invent events, identifiers, amounts, or policies."""
