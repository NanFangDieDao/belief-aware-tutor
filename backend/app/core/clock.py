"""时间统一以 UTC 的 ISO 8601 文本存储（DOC-06 第 1 节），如 2026-12-10T08:30:00Z。"""
import datetime as dt


def utcnow() -> str:
    return dt.datetime.now(dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def parse(ts: str) -> dt.datetime:
    return dt.datetime.strptime(ts, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=dt.UTC)


def after(seconds: float) -> str:
    return (dt.datetime.now(dt.UTC) + dt.timedelta(seconds=seconds)).strftime('%Y-%m-%dT%H:%M:%SZ')
