from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable

_AUDIT_LOG = "audit.log"


def _env(key: str, default: str) -> str:
    return os.environ.get(key, default).strip()


def recording_enabled() -> bool:
    return _env("INTELLICALL_RECORD_ENABLED", "0").lower() in ("1", "true", "yes", "on")


def record_dir() -> Path:
    return Path(_env("INTELLICALL_RECORD_DIR", "./recordings")).resolve()


def retention_days() -> int:
    try:
        return int(_env("INTELLICALL_RECORD_RETENTION_DAYS", "90"))
    except ValueError:
        return 90


def record_path(call_id: str) -> Path:
    return record_dir() / f"{call_id}.wav"


async def start_recording(
    api: Callable[[str, str], Awaitable[str]], call_id: str
) -> None:
    """接通后开始录音（FreeSWITCH 原生 uuid_record，随挂断自动停止）。"""
    if not recording_enabled():
        return
    d = record_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = record_path(call_id)
    await api(call_id, f"uuid_record {call_id} start {path}")
    audit("RECORD_STARTED", call_id, str(path))


def encrypt_recording(call_id: str) -> None:
    """挂断后加密录音文件并删除明文。无密钥时明文保存并记录审计。"""
    if not recording_enabled():
        return
    path = record_path(call_id)
    if not path.exists():
        return
    fernet = _fernet()
    if fernet is None:
        audit("RECORD_UNENCRYPTED", call_id, "未配置 INTELLICALL_RECORD_KEY，明文保存")
        return
    enc_path = path.with_name(path.name + ".enc")
    enc_path.write_bytes(fernet.encrypt(path.read_bytes()))
    path.unlink()
    audit("RECORD_ENCRYPTED", call_id, str(enc_path))


def purge_expired() -> None:
    """删除超过留存期的录音（不含审计日志）。"""
    if not recording_enabled():
        return
    d = record_dir()
    if not d.exists():
        return
    cutoff = time.time() - retention_days() * 86400
    for f in d.iterdir():
        if f.is_file() and f.name != _AUDIT_LOG and f.stat().st_mtime < cutoff:
            f.unlink()
            audit("RECORD_PURGED", "", f.name)


def audit(event: str, call_id: str, detail: str = "") -> None:
    """追加一条审计记录（JSONL）。detail 不得包含 PII。"""
    line = json.dumps(
        {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event,
            "call_id": call_id,
            "detail": detail,
        },
        ensure_ascii=False,
    )
    try:
        d = record_dir()
        d.mkdir(parents=True, exist_ok=True)
        with (d / _AUDIT_LOG).open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def _fernet():
    from cryptography.fernet import Fernet

    key = _env("INTELLICALL_RECORD_KEY", "")
    if not key:
        return None
    return Fernet(key.encode())
