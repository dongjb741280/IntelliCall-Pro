from __future__ import annotations

import json
import os
from datetime import datetime, timezone

from .pii import redact as redact_pii
from .recording import audit, record_dir

# 投诉/负面关键词（示例，可扩展）
COMPLAINT_KEYWORDS = ["投诉", "退款", "退钱", "差评", "不满意", "太差", "垃圾", "举报", "赔偿", "12315"]
NEGATIVE_WORDS = ["生气", "失望", "不满", "糟糕", "烦", "气死", "投诉", "退款", "退钱", "垃圾"]
ESCALATION_KEYWORDS = ["转人工", "人工客服", "找真人", "真人客服"]
# 合规风险：索要敏感信息 / 辱骂词
SENSITIVE_REQUEST_WORDS = ["验证码", "密码", "身份证号", "银行卡号"]
PROFANITY_WORDS = ["傻逼", "妈的", "混蛋"]


def qa_enabled() -> bool:
    return os.environ.get("INTELLICALL_QA_ENABLED", "0").strip().lower() in (
        "1", "true", "yes", "on",
    )


def run_qa(turns: list[dict]) -> dict:
    """对通话文本做关键词/情感/合规检查，返回质检报告。"""
    text = "".join(t.get("content", "") for t in turns)
    complaint_hits = {k: text.count(k) for k in COMPLAINT_KEYWORDS if k in text}
    escalated = any(k in text for k in ESCALATION_KEYWORDS)
    sentiment = "negative" if any(w in text for w in NEGATIVE_WORDS) else "neutral"
    flags: list[str] = []
    for w in SENSITIVE_REQUEST_WORDS:
        if w in text:
            flags.append(f"索要敏感信息：{w}")
    for w in PROFANITY_WORDS:
        if w in text:
            flags.append(f"辱骂词：{w}")
    for t in turns:
        if t.get("role") == "assistant" and redact_pii(t.get("content", "")) != t.get("content", ""):
            flags.append("AI 回复疑似泄露 PII")
            break
    return {
        "sentiment": sentiment,
        "complaint_hits": complaint_hits,
        "escalated": escalated,
        "compliance_flags": flags,
        "turns": turns,
    }


def run_qa_and_report(call_id: str, turns: list[dict]) -> None:
    """挂断后异步执行：质检 + 落盘报告 + 审计。"""
    if not qa_enabled() or not turns:
        return
    _write_report(call_id, run_qa(turns))


def _write_report(call_id: str, report: dict) -> None:
    d = record_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{call_id}.qa.json"
    payload = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "call_id": call_id,
        **report,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    flagged = bool(report["compliance_flags"]) or report["sentiment"] == "negative"
    audit("QA_FLAGGED" if flagged else "QA_COMPLETED", call_id, str(path))
