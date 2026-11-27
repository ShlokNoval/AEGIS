import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).resolve().parents[2] / "data" / "aegis.db"
AUTH_SECRET = os.getenv("AEGIS_AUTH_SECRET", "aegis-local-hmac-key-2026").encode("utf-8")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    """Create persistent SQLite tables and run safe schema migrations."""
    with _get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                full_name TEXT DEFAULT '',
                role TEXT DEFAULT 'Intelligence Analyst',
                clearance TEXT DEFAULT 'LEVEL-3 AUTHORIZED',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS queries (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                query_text TEXT NOT NULL,
                status TEXT NOT NULL,
                agents_json TEXT DEFAULT '[]',
                max_rounds INTEGER DEFAULT 2,
                source_tier INTEGER DEFAULT 2,
                graph_hops INTEGER DEFAULT 2,
                created_at TEXT NOT NULL,
                completed_at TEXT
            );

            CREATE TABLE IF NOT EXISTS briefings (
                query_id TEXT PRIMARY KEY,
                content TEXT DEFAULT '',
                confidence_score INTEGER DEFAULT 0,
                confidence_json TEXT DEFAULT '{}',
                raw_data_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (query_id) REFERENCES queries(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS graph_nodes (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                type TEXT NOT NULL,
                country TEXT DEFAULT '',
                tier TEXT DEFAULT '',
                description TEXT DEFAULT '',
                source_doc TEXT DEFAULT '',
                query_id TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS graph_edges (
                source_id TEXT NOT NULL,
                target_id TEXT NOT NULL,
                label TEXT NOT NULL,
                query_id TEXT DEFAULT '',
                created_at TEXT NOT NULL,
                PRIMARY KEY (source_id, target_id, label, query_id)
            );

            CREATE TABLE IF NOT EXISTS system_config (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        # Migration for existing DBs created before 'description' column was added
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(graph_nodes)").fetchall()]
        if "description" not in cols:
            conn.execute("ALTER TABLE graph_nodes ADD COLUMN description TEXT DEFAULT ''")

        defaults = {
            "max_debate_rounds": 2,
            "min_source_tier": 2,
            "graph_traversal_hops": 2,
            "timeout_seconds": 60,
        }
        for k, v in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO system_config (key, value_json, updated_at) VALUES (?, ?, ?)",
                (k, json.dumps(v), _utc_now_iso()),
            )
        conn.commit()


init_db()


# ── Password Hashing & Token Helpers ──────────────────────────────────────────

def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000)
    return f"{salt_val}${dk.hex()}"


def _verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_val, expected_hex = stored_hash.split("$", 1)
        computed = _hash_password(password, salt_val).split("$", 1)[1]
        return hmac.compare_digest(computed, expected_hex)
    except Exception:
        return False


def _issue_session_token(conn: sqlite3.Connection, user_id: str) -> str:
    raw = secrets.token_urlsafe(32)
    sig = hmac.new(AUTH_SECRET, f"{user_id}:{raw}".encode("utf-8"), hashlib.sha256).hexdigest()[:16]
    token = f"aegis_{raw}_{sig}"
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=7)
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at, created_at) VALUES (?, ?, ?, ?)",
        (token, user_id, expires.isoformat(), now.isoformat()),
    )
    return token


def _public_user(row: sqlite3.Row) -> Dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"] or row["email"].split("@")[0],
        "role": row["role"],
        "clearance": row["clearance"],
        "created_at": row["created_at"],
    }


def register_user(email: str, password: str, full_name: str = "") -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    email_norm = email.strip().lower()
    if not email_norm or "@" not in email_norm:
        return None, "Please enter a valid email address."
    if len(password) < 6:
        return None, "Password must be at least 6 characters."

    with _get_conn() as conn:
        existing = conn.execute("SELECT id FROM users WHERE email = ?", (email_norm,)).fetchone()
        if existing:
            return None, "An account with this email already exists. Please sign in."

        user_id = secrets.token_hex(16)
        now = _utc_now_iso()
        pw_hash = _hash_password(password)
        conn.execute(
            """
            INSERT INTO users (id, email, password_hash, full_name, role, clearance, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                email_norm,
                pw_hash,
                full_name.strip(),
                "Intelligence Analyst",
                "LEVEL-3 AUTHORIZED",
                now,
            ),
        )
        token = _issue_session_token(conn, user_id)
        conn.commit()
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return {"user": _public_user(row), "access_token": token}, None


def authenticate_user(email: str, password: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    email_norm = email.strip().lower()
    with _get_conn() as conn:
        row = conn.execute("SELECT * FROM users WHERE email = ?", (email_norm,)).fetchone()
        if not row or not _verify_password(password, row["password_hash"]):
            return None, "Invalid email or password."
        token = _issue_session_token(conn, row["id"])
        conn.commit()
        return {"user": _public_user(row), "access_token": token}, None


def get_user_by_token(token: str) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    with _get_conn() as conn:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()
        if not row:
            return None
        try:
            exp = datetime.fromisoformat(row["expires_at"])
            if exp < datetime.now(timezone.utc):
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                conn.commit()
                return None
        except Exception:
            pass
        return _public_user(row)


def logout_token(token: str) -> None:
    if not token:
        return
    with _get_conn() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        conn.commit()


# ── Query & Briefing Persistence ──────────────────────────────────────────────

def save_query(
    query_id: str,
    query_text: str,
    agents: Optional[List[str]] = None,
    max_rounds: int = 2,
    source_tier: int = 2,
    graph_hops: int = 2,
    user_id: Optional[str] = None,
) -> None:
    with _get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO queries
            (id, user_id, query_text, status, agents_json, max_rounds, source_tier, graph_hops, created_at)
            VALUES (?, ?, ?, 'processing', ?, ?, ?, ?, ?)
            """,
            (
                query_id,
                user_id,
                query_text,
                json.dumps(agents or ["recon", "financial", "geopolitical"]),
                int(max_rounds),
                int(source_tier),
                int(graph_hops),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def update_query_status(query_id: str, status: str) -> None:
    with _get_conn() as conn:
        completed_at = _utc_now_iso() if status in ("completed", "failed") else None
        conn.execute(
            "UPDATE queries SET status = ?, completed_at = COALESCE(?, completed_at) WHERE id = ?",
            (status, completed_at, query_id),
        )
        conn.commit()


def save_briefing(query_id: str, payload: Dict[str, Any], confidence: Dict[str, Any]) -> None:
    briefing = payload.get("briefing", payload)
    clean_raw = json.loads(json.dumps(payload, default=str))
    clean_conf = json.loads(json.dumps(confidence or {}, default=str))
    score = clean_conf.get("global_score", clean_conf.get("overall_score", 0))
    try:
        score_int = int(round(score * 100 if isinstance(score, float) and score <= 1 else score))
    except Exception:
        score_int = 0

    with _get_conn() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO briefings
            (query_id, content, confidence_score, confidence_json, raw_data_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                query_id,
                briefing.get("executive_summary", ""),
                score_int,
                json.dumps(clean_conf),
                json.dumps(clean_raw),
                _utc_now_iso(),
            ),
        )
        conn.commit()


def get_history(limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT id, query_text, status, created_at
            FROM queries
            ORDER BY created_at DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
        return [dict(r) for r in rows]


def get_briefing(query_id: str) -> Optional[Dict[str, Any]]:
    with _get_conn() as conn:
        row = conn.execute(
            """
            SELECT q.id as query_id, q.query_text, q.status, q.created_at,
                   b.content, b.confidence_score, b.confidence_json, b.raw_data_json
            FROM queries q
            LEFT JOIN briefings b ON b.query_id = q.id
            WHERE q.id = ?
            """,
            (query_id,),
        ).fetchone()
        if not row:
            return None
        raw = json.loads(row["raw_data_json"]) if row["raw_data_json"] else {}
        conf = json.loads(row["confidence_json"]) if row["confidence_json"] else {}
        return {
            "query_id": row["query_id"],
            "query_text": row["query_text"],
            "status": row["status"],
            "created_at": row["created_at"],
            "confidence_score": row["confidence_score"],
            "confidence": conf,
            "raw_data": raw,
        }


def get_query_count() -> int:
    with _get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) as cnt FROM queries").fetchone()
        return int(row["cnt"]) if row else 0


# ── Knowledge Graph Persistence ───────────────────────────────────────────────

def _normalize_node_id(name: str) -> str:
    clean = "".join(ch if ch.isalnum() else "_" for ch in name.strip().upper())
    while "__" in clean:
        clean = clean.replace("__", "_")
    return clean.strip("_")[:48] or "ENTITY"


def save_graph_data(
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
    query_id: str = "",
    source_doc: str = "",
) -> Tuple[int, int]:
    now = _utc_now_iso()
    saved_nodes = 0
    saved_edges = 0
    id_map: Dict[str, str] = {}

    with _get_conn() as conn:
        for n in nodes:
            name = (n.get("name") or n.get("id") or "").strip()
            if not name:
                continue
            nid = n.get("id") or _normalize_node_id(name)
            id_map[name.lower()] = nid
            id_map[nid.lower()] = nid
            conn.execute(
                """
                INSERT INTO graph_nodes (id, name, type, country, tier, description, source_doc, query_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    type = CASE WHEN excluded.type != '' THEN excluded.type ELSE graph_nodes.type END,
                    country = CASE WHEN excluded.country != '' THEN excluded.country ELSE graph_nodes.country END,
                    tier = CASE WHEN excluded.tier != '' THEN excluded.tier ELSE graph_nodes.tier END,
                    description = CASE WHEN excluded.description != '' THEN excluded.description ELSE graph_nodes.description END,
                    query_id = CASE WHEN excluded.query_id != '' THEN excluded.query_id ELSE graph_nodes.query_id END
                """,
                (
                    nid,
                    name,
                    n.get("type") or "Entity",
                    n.get("country") or "",
                    n.get("tier") or "",
                    n.get("description") or "",
                    source_doc or n.get("source_doc") or "",
                    query_id,
                    now,
                ),
            )
            saved_nodes += 1

        for e in edges:
            src_raw = (e.get("source") or "").strip()
            tgt_raw = (e.get("target") or "").strip()
            label = (e.get("label") or "RELATED_TO").strip().upper().replace(" ", "_")
            if not src_raw or not tgt_raw or src_raw.lower() == tgt_raw.lower():
                continue
            src_id = id_map.get(src_raw.lower()) or _normalize_node_id(src_raw)
            tgt_id = id_map.get(tgt_raw.lower()) or _normalize_node_id(tgt_raw)
            conn.execute(
                """
                INSERT OR IGNORE INTO graph_edges (source_id, target_id, label, query_id, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (src_id, tgt_id, label, query_id, now),
            )
            saved_edges += 1

        conn.commit()
    return saved_nodes, saved_edges


def get_graph_sessions(limit: int = 15) -> List[Dict[str, Any]]:
    with _get_conn() as conn:
        rows = conn.execute(
            """
            SELECT q.id, q.query_text, q.created_at, COUNT(DISTINCT g.id) as node_count
            FROM queries q
            JOIN graph_nodes g ON g.query_id = q.id
            WHERE q.status = 'completed'
            GROUP BY q.id
            ORDER BY q.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def query_graph(
    query_id: Optional[str] = None,
    query_text: Optional[str] = None,
    scope: Optional[str] = None,
    limit: int = 45,
) -> Dict[str, Any]:
    with _get_conn() as conn:
        nodes_rows: List[sqlite3.Row] = []
        edge_rows: List[sqlite3.Row] = []
        active_qid: Optional[str] = query_id
        active_qtext: Optional[str] = query_text

        # If caller didn't pass query_id or corpus scope, automatically select latest completed mission graph
        # so Sidebar -> Knowledge Graph matches Results -> Knowledge Graph seamlessly.
        if not active_qid and not query_text and scope != "corpus":
            latest = conn.execute(
                """
                SELECT q.id, q.query_text
                FROM queries q
                JOIN graph_nodes g ON g.query_id = q.id
                WHERE q.status = 'completed'
                GROUP BY q.id
                ORDER BY q.created_at DESC
                LIMIT 1
                """
            ).fetchone()
            if latest:
                active_qid = latest["id"]
                active_qtext = latest["query_text"]

        if active_qid:
            edge_rows = conn.execute(
                "SELECT source_id, target_id, label FROM graph_edges WHERE query_id = ? LIMIT ?",
                (active_qid, limit),
            ).fetchall()
            node_ids = {r["source_id"] for r in edge_rows} | {r["target_id"] for r in edge_rows}
            q_nodes = conn.execute(
                "SELECT id, name, type, country, tier, description FROM graph_nodes WHERE query_id = ?",
                (active_qid,),
            ).fetchall()
            for r in q_nodes:
                node_ids.add(r["id"])
            if node_ids:
                ph = ",".join("?" for _ in node_ids)
                nodes_rows = conn.execute(
                    f"SELECT id, name, type, country, tier, description FROM graph_nodes WHERE id IN ({ph})",
                    list(node_ids),
                ).fetchall()
            if not active_qtext:
                q_row = conn.execute("SELECT query_text FROM queries WHERE id = ?", (active_qid,)).fetchone()
                if q_row:
                    active_qtext = q_row["query_text"]

        elif query_text:
            tokens = [
                t.strip("?,.'\"():;").lower()
                for t in query_text.split()
                if len(t.strip("?,.'\"():;")) >= 3
            ]
            if tokens:
                like_clauses = " OR ".join(["LOWER(name) LIKE ? OR LOWER(id) LIKE ?" for _ in tokens])
                params: List[str] = []
                for t in tokens:
                    params.extend([f"%{t}%", f"%{t}%"])
                matched = conn.execute(
                    f"SELECT id FROM graph_nodes WHERE {like_clauses} LIMIT 25",
                    params,
                ).fetchall()
                seed_ids = [r["id"] for r in matched]
                if seed_ids:
                    ph = ",".join("?" for _ in seed_ids)
                    edge_rows = conn.execute(
                        f"SELECT DISTINCT source_id, target_id, label FROM graph_edges WHERE source_id IN ({ph}) OR target_id IN ({ph}) LIMIT ?",
                        seed_ids + seed_ids + [limit],
                    ).fetchall()
                    all_ids = set(seed_ids) | {r["source_id"] for r in edge_rows} | {r["target_id"] for r in edge_rows}
                    ph2 = ",".join("?" for _ in all_ids)
                    nodes_rows = conn.execute(
                        f"SELECT id, name, type, country, tier, description FROM graph_nodes WHERE id IN ({ph2})",
                        list(all_ids),
                    ).fetchall()

        if not nodes_rows and (scope == "corpus" or (not active_qid and not query_text)):
            # Clean corpus overview prioritizing semantic edges cleanly up to 35 edges
            edge_rows = conn.execute(
                """
                SELECT DISTINCT source_id, target_id, label
                FROM graph_edges
                ORDER BY CASE WHEN label = 'CO_OCCURS_WITH' THEN 1 ELSE 0 END, created_at DESC
                LIMIT ?
                """,
                (min(limit, 32),),
            ).fetchall()
            node_ids = {r["source_id"] for r in edge_rows} | {r["target_id"] for r in edge_rows}
            if node_ids:
                ph = ",".join("?" for _ in node_ids)
                nodes_rows = conn.execute(
                    f"SELECT id, name, type, country, tier, description FROM graph_nodes WHERE id IN ({ph})",
                    list(node_ids),
                ).fetchall()

        nodes = [dict(r) for r in nodes_rows]
        node_set = {n["id"] for n in nodes}
        links = [
            {"source": r["source_id"], "target": r["target_id"], "label": r["label"]}
            for r in edge_rows
            if r["source_id"] in node_set and r["target_id"] in node_set
        ]
        return {
            "nodes": nodes,
            "links": links,
            "active_query_id": active_qid,
            "active_query_text": active_qtext,
        }


def get_graph_stats() -> Dict[str, int]:
    with _get_conn() as conn:
        n_cnt = conn.execute("SELECT COUNT(*) as c FROM graph_nodes").fetchone()["c"]
        e_cnt = conn.execute("SELECT COUNT(*) as c FROM graph_edges").fetchone()["c"]
        return {"entities": int(n_cnt), "relations": int(e_cnt)}


# ── System Config Persistence ─────────────────────────────────────────────────

def get_config() -> Dict[str, Any]:
    with _get_conn() as conn:
        rows = conn.execute("SELECT key, value_json FROM system_config").fetchall()
        return {r["key"]: json.loads(r["value_json"]) for r in rows}


def save_config(updates: Dict[str, Any]) -> Dict[str, Any]:
    now = _utc_now_iso()
    with _get_conn() as conn:
        for k, v in updates.items():
            conn.execute(
                """
                INSERT INTO system_config (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (k, json.dumps(v), now),
            )
        conn.commit()
    return get_config()
