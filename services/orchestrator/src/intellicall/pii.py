from __future__ import annotations

import re

# 手机号：1[3-9] + 9 位数字（11 位，前后非数字）
_PHONE_RE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
# 身份证：18 位（17 位数字 + 数字/X）或 15 位数字
_ID_RE = re.compile(r"(?<!\d)(?:\d{17}[\dXx]|\d{15})(?!\d)")
# 银行卡：13–19 位数字（身份证/手机号已优先匹配后剩余的长数字串）
_CARD_RE = re.compile(r"(?<!\d)\d{13,19}(?!\d)")


def _mask(m: re.Match[str]) -> str:
    s = m.group(0)
    return s[:3] + "*" * (len(s) - 7) + s[-4:]


def redact(text: str) -> str:
    """掩码 PII（身份证/手机号/银行卡号），返回脱敏后的文本。"""
    out = _ID_RE.sub(_mask, text)
    out = _PHONE_RE.sub(_mask, out)
    out = _CARD_RE.sub(_mask, out)
    return out
