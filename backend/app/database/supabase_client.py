import json
import logging
import os
import socket
from datetime import datetime
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.database import local_db

logger = logging.getLogger(__name__)

_supabase_client = None
_supabase_checked = False
_supabase_reachable = False


def _is_host_resolvable(url: str) -> bool:
    try:
        host = urlparse(url).hostname
        if not host:
            return False
        socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        return True
    except Exception:
        return False


def get_supabase_client():
    """Initialize remote Supabase client only if credentials are valid and hostname resolves."""
    global _supabase_client, _supabase_checked, _supabase_reachable
    if _supabase_checked:
        return _supabase_client

    _supabase_checked = True
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SERVICE_KEY", "").strip()

    if not url or not key:
        logger.info("Supabase credentials absent; running on persistent local SQLite store.")
        return None

    if not _is_host_resolvable(url):
        logger.warning(f"Remote Supabase host unreachable ({url}); using persistent local SQLite database.")
        return None

    try:
        from supabase import create_client
        _supabase_client = create_client(url, key)
        _supabase_reachable = True
        logger.info("Supabase client initialized cleanly alongside SQLite persistence.")
    except Exception as e:
        logger.warning(f"Supabase init failed ({e}); continuing with persistent local SQLite database.")
        _supabase_client = None

    return _supabase_client


def get_db_status() -> Dict[str, Any]:
    get_supabase_client()
    return {
        "primary": "sqlite_persistent",
        "sqlite_path": str(local_db.DB_PATH),
        "supabase_remote": "connected" if _supabase_reachable else "unreachable",
        "total_queries": local_db.get_query_count(),
    }


def serialize_datetime(obj: Any):
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Type {type(obj)} is not serializable")


async def log_query(
    query_id: str,
    query_text: str,
    agents: Optional[List[str]] = None,
    max_rounds: int = 2,
    source_tier: int = 2,
    graph_hops: int = 2,
    user_id: Optional[str] = None,
):
    local_db.save_query(
        query_id=query_id,
        query_text=query_text,
        agents=agents,
        max_rounds=max_rounds,
        source_tier=source_tier,
        graph_hops=graph_hops,
        user_id=user_id,
    )
    sb = get_supabase_client()
    if sb:
        try:
            sb.table("queries").insert({
                "id": query_id,
                "query_text": query_text,
                "status": "processing",
            }).execute()
        except Exception as e:
            logger.debug(f"Supabase remote log_query skipped: {e}")


async def log_query_complete(query_id: str, status: str):
    local_db.update_query_status(query_id, status)
    sb = get_supabase_client()
    if sb:
        try:
            sb.table("queries").update({"status": status}).eq("id", query_id).execute()
        except Exception as e:
            logger.debug(f"Supabase remote log_query_complete skipped: {e}")


async def log_briefing(query_id: str, session_payload: dict, confidence: dict):
    local_db.save_briefing(query_id, session_payload, confidence)
    sb = get_supabase_client()
    if sb:
        try:
            briefing = session_payload.get("briefing", session_payload)
            clean_raw_data = json.loads(json.dumps(session_payload, default=serialize_datetime))
            sb.table("briefings").insert({
                "query_id": query_id,
                "content": briefing.get("executive_summary", ""),
                "raw_data": clean_raw_data,
            }).execute()
        except Exception as e:
            logger.debug(f"Supabase remote log_briefing skipped: {e}")


async def get_query_history(limit: int = 20, offset: int = 0) -> list:
    records = local_db.get_history(limit=limit, offset=offset)
    if records:
        return records

    sb = get_supabase_client()
    if sb:
        try:
            result = (
                sb.table("queries")
                .select("id, query_text, status, created_at")
                .order("created_at", desc=True)
                .range(offset, offset + limit - 1)
                .execute()
            )
            return result.data if result.data else []
        except Exception as e:
            logger.debug(f"Supabase remote get_query_history skipped: {e}")
    return []


async def get_briefing_by_query_id(query_id: str) -> Optional[dict]:
    record = local_db.get_briefing(query_id)
    if record and record.get("raw_data"):
        return record

    sb = get_supabase_client()
    if sb:
        try:
            result = (
                sb.table("briefings")
                .select("*")
                .eq("query_id", query_id)
                .limit(1)
                .execute()
            )
            return result.data[0] if result.data else record
        except Exception as e:
            logger.debug(f"Supabase remote get_briefing skipped: {e}")
    return record
