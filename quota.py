"""每日生图额度限制（按 Dify 用户 ID 计数，教师白名单除外）。"""
import os
import sqlite3
from datetime import datetime

DB_PATH = "/tmp/newapi_image_quota.db"


def _conn():
    con = sqlite3.connect(DB_PATH)
    con.execute(
        "CREATE TABLE IF NOT EXISTS quota (user_id TEXT NOT NULL, day TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (user_id, day))"
    )
    return con


def parse_exempt(credentials: dict) -> set:
    raw = (credentials.get("exempt_user_ids") or "").strip()
    return {x.strip() for x in raw.replace(";", ",").split(",") if x.strip()}


def parse_limit(credentials: dict) -> int:
    try:
        return max(1, int((credentials.get("daily_limit") or "3").strip()))
    except Exception:
        return 3


def check_quota(user_id: str | None, credentials: dict) -> tuple[bool, int, int]:
    """返回 (是否允许, 每日上限, 今日已用)。用户不在白名单且超限则不允许。"""
    limit = parse_limit(credentials)
    if not user_id or user_id in parse_exempt(credentials):
        return True, limit, 0
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as con:
        row = con.execute("SELECT n FROM quota WHERE user_id=? AND day=?", (user_id, today)).fetchone()
        used = row[0] if row else 0
    return used < limit, limit, used


def consume(user_id: str | None, credentials: dict) -> None:
    if not user_id or user_id in parse_exempt(credentials):
        return
    today = datetime.now().strftime("%Y-%m-%d")
    with _conn() as con:
        con.execute(
            "INSERT INTO quota (user_id, day, n) VALUES (?, ?, 1) "
            "ON CONFLICT (user_id, day) DO UPDATE SET n = n + 1",
            (user_id, today),
        )
