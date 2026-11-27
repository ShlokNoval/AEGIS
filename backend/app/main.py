import asyncio
import logging
import os
import unicodedata
import uuid
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv()

from app.database import local_db
from app.database.supabase_client import (
    get_briefing_by_query_id,
    get_db_status,
    get_query_history,
    log_briefing,
    log_query,
    log_query_complete,
)
from app.orchestrator.workflow import create_workflow
from app.retrieval.vector_store import vector_store
from app.shared.llm import get_active_model_names, get_llm_status, is_configured
from app.shared.neo4j_client import neo4j_client
from app.shared.schemas import AgentRequest
from app.shared.websocket_manager import manager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

orchestrator_app = create_workflow()

app = FastAPI(
    title="AEGIS API",
    description="Autonomous Multi-Agent Early Warning & Strategic Intelligence System",
    version="1.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory live cache for active / recently executed sessions (backed by SQLite DB)
SESSION_CACHE: Dict[str, Dict[str, Any]] = {}


# ── Models & Auth Schemas ─────────────────────────────────────────────────────

class RegisterPayload(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = ""


class LoginPayload(BaseModel):
    email: str
    password: str


class ConfigUpdatePayload(BaseModel):
    max_debate_rounds: Optional[int] = None
    min_source_tier: Optional[int] = None
    graph_traversal_hops: Optional[int] = None


class QueryPayload(BaseModel):
    query: Optional[str] = None
    agents: List[str] = []
    max_rounds: Optional[int] = None
    source_tier: Optional[int] = None
    graph_hops: Optional[int] = None


def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return authorization.strip()


# ── Authentication Endpoints ──────────────────────────────────────────────────

@app.post("/api/auth/register")
async def auth_register(payload: RegisterPayload):
    session_data, err = local_db.register_user(
        email=payload.email,
        password=payload.password,
        full_name=payload.full_name or "",
    )
    if err:
        status = 409 if "already exists" in err.lower() else 400
        raise HTTPException(status_code=status, detail=err)
    return session_data


@app.post("/api/auth/login")
async def auth_login(payload: LoginPayload):
    session_data, err = local_db.authenticate_user(
        email=payload.email,
        password=payload.password,
    )
    if err or not session_data:
        raise HTTPException(status_code=401, detail=err or "Invalid credentials.")
    return session_data


@app.get("/api/auth/me")
async def auth_me(authorization: Optional[str] = Header(None)):
    token = _extract_bearer_token(authorization)
    user = local_db.get_user_by_token(token or "")
    if not user:
        raise HTTPException(status_code=401, detail="Session expired or unauthenticated.")
    return {"user": user}


@app.post("/api/auth/logout")
async def auth_logout(authorization: Optional[str] = Header(None)):
    token = _extract_bearer_token(authorization)
    if token:
        local_db.logout_token(token)
    return {"status": "signed_out"}


# ── Health & System Configuration ─────────────────────────────────────────────

@app.get("/health")
async def health_check():
    db_status = get_db_status()
    graph_stats = local_db.get_graph_stats()
    return {
        "status": "ok",
        "service": "aegis-backend",
        "version": "1.1.0",
        "swarm_status": "ready",
        "llm_configured": is_configured(),
        "llm": get_llm_status(),
        "database": db_status,
        "vector_chunks": vector_store.count("general_docs"),
        "graph_entities": graph_stats["entities"],
        "neo4j_connected": neo4j_client.is_connected(),
    }


@app.get("/api/config")
async def get_system_config():
    """Returns live model routing, saved parameters, and real infrastructure counts."""
    llm_active = is_configured()
    saved_params = local_db.get_config()
    db_info = get_db_status()
    graph_stats = local_db.get_graph_stats()
    chunk_count = vector_store.count("general_docs")
    neo_ok = neo4j_client.is_connected()

    return {
        "models": get_active_model_names(),
        "parameters": {
            "max_debate_rounds": int(saved_params.get("max_debate_rounds", 2)),
            "min_source_tier": int(saved_params.get("min_source_tier", 2)),
            "graph_traversal_hops": int(saved_params.get("graph_traversal_hops", 2)),
            "timeout_seconds": int(saved_params.get("timeout_seconds", 60)),
        },
        "status": {
            "vector_store": f"ChromaDB Persistent ({chunk_count} Chunks)",
            "vector_chunks": chunk_count,
            "knowledge_graph": f"{'Neo4j Live' if neo_ok else 'SQLite Graph Store'} ({graph_stats['entities']} Entities, {graph_stats['relations']} Relations)",
            "graph_entities": graph_stats["entities"],
            "graph_relations": graph_stats["relations"],
            "neo4j": "connected" if neo_ok else "sqlite_store",
            "chromadb": "persistent",
            "database": f"SQLite Persistent ({db_info['total_queries']} Queries)",
            "supabase": db_info["supabase_remote"],
            "llm": "active" if llm_active else "unconfigured",
        },
        "llm_configured": llm_active,
    }


@app.post("/api/config")
async def update_system_config(payload: ConfigUpdatePayload):
    updates: Dict[str, Any] = {}
    if payload.max_debate_rounds is not None:
        updates["max_debate_rounds"] = max(1, min(3, int(payload.max_debate_rounds)))
    if payload.min_source_tier is not None:
        updates["min_source_tier"] = max(1, min(3, int(payload.min_source_tier)))
    if payload.graph_traversal_hops is not None:
        updates["graph_traversal_hops"] = max(1, min(2, int(payload.graph_traversal_hops)))

    updated = local_db.save_config(updates) if updates else local_db.get_config()
    return {"status": "saved", "parameters": updated}


# ── History & Query Results ───────────────────────────────────────────────────

@app.get("/api/history")
async def get_history(limit: int = 20, offset: int = 0):
    """Returns paginated query history persisted in the database."""
    records = await get_query_history(limit=limit, offset=offset)
    seen_ids = {r.get("id") for r in records if r.get("id")}
    # Include any active in-memory sessions not yet committed/present in current slice
    if offset == 0:
        for qid, data in list(SESSION_CACHE.items()):
            if qid not in seen_ids:
                records.insert(0, {
                    "id": qid,
                    "query_text": data.get("query_text", ""),
                    "status": data.get("status", "processing"),
                    "created_at": data.get("created_at", ""),
                })
    return {"history": records[:limit], "limit": limit, "offset": offset}


TIER_STR_TO_INT = {"Tier 1": 1, "Tier 2": 2, "Tier 3": 3}


def sanitize_text(text: str) -> str:
    if not text:
        return text
    text = unicodedata.normalize("NFKC", text)
    return "".join(
        ch for ch in text
        if ch == "\n" or ch == "\t" or (unicodedata.category(ch) not in ("Cc", "Cs") and ch != "\uFFFD")
    ).strip()


def serialize_claim(claim: Any) -> Dict[str, Any]:
    if hasattr(claim, "model_dump"):
        d = claim.model_dump()
    elif hasattr(claim, "dict"):
        d = claim.dict()
    elif isinstance(claim, dict):
        d = dict(claim)
    else:
        d = {
            "id": getattr(claim, "id", str(uuid.uuid4())),
            "statement": getattr(claim, "statement", str(claim)),
            "confidence_score": getattr(claim, "confidence_score", 0.8),
            "sources": getattr(claim, "sources", []),
            "agent_id": getattr(claim, "agent_id", "recon_agent"),
            "challenged": getattr(claim, "challenged", False),
            "model_used": getattr(claim, "model_used", None),
        }

    if "statement" in d and isinstance(d["statement"], str):
        d["statement"] = sanitize_text(d["statement"])

    serialized_sources = []
    for s in d.get("sources", []):
        if hasattr(s, "model_dump"):
            src = s.model_dump()
        elif hasattr(s, "dict"):
            src = s.dict()
        elif isinstance(s, dict):
            src = dict(s)
        else:
            src = {"title": str(s), "tier": 2, "trust_score": 0.8, "snippet": ""}

        raw_tier = src.get("tier", 2)
        if isinstance(raw_tier, str):
            src["tier"] = TIER_STR_TO_INT.get(raw_tier, 2)
        elif hasattr(raw_tier, "value"):
            src["tier"] = TIER_STR_TO_INT.get(raw_tier.value, 2)

        if "snippet" in src and isinstance(src["snippet"], str):
            src["snippet"] = sanitize_text(src["snippet"])

        src.pop("accessed_at", None)
        serialized_sources.append(src)
    d["sources"] = serialized_sources
    return d


@app.get("/api/query/{query_id}")
async def get_query_result(query_id: str):
    """Returns full briefing, verified claims, debate transcript, and confidence scores."""
    if query_id in SESSION_CACHE:
        cached = SESSION_CACHE[query_id]
        if cached.get("status") == "processing":
            return {"query_id": query_id, "status": "processing"}
        return cached

    db_record = await get_briefing_by_query_id(query_id)
    if db_record:
        status = db_record.get("status", "completed")
        if status == "processing":
            return {"query_id": query_id, "status": "processing"}

        raw_data = db_record.get("raw_data", {})
        # Handle both full-session raw_data format and legacy briefing-only format
        if "briefing" in raw_data and isinstance(raw_data["briefing"], dict):
            return {
                "query_id": query_id,
                "status": status,
                "query_text": raw_data.get("query_text") or db_record.get("query_text", "Strategic Query"),
                "briefing": raw_data.get("briefing", {}),
                "confidence": raw_data.get("confidence") or db_record.get("confidence", {}),
                "claims": raw_data.get("claims", []),
                "challenges": raw_data.get("challenges", []),
                "debate_transcript": raw_data.get("debate_transcript", []),
                "agent_events": raw_data.get("agent_events", []),
                "models_used": raw_data.get("models_used", {}),
                "graph_data": raw_data.get("graph_data", {}),
                "analysis_mode": raw_data.get("analysis_mode", "gemini"),
                "llm_configured": raw_data.get("llm_configured", is_configured()),
                "created_at": db_record.get("created_at", ""),
            }
        else:
            return {
                "query_id": query_id,
                "status": status,
                "query_text": db_record.get("query_text") or raw_data.get("title", "Strategic Query"),
                "briefing": raw_data,
                "confidence": db_record.get("confidence") or {"global_score": db_record.get("confidence_score", 0)},
                "claims": raw_data.get("claims", []),
                "challenges": raw_data.get("challenges", []),
                "debate_transcript": raw_data.get("debate_transcript", []),
                "agent_events": raw_data.get("agent_events", []),
                "models_used": raw_data.get("models_used", {}),
                "analysis_mode": raw_data.get("analysis_mode", "gemini"),
                "llm_configured": raw_data.get("llm_configured", is_configured()),
                "created_at": db_record.get("created_at", ""),
            }

    raise HTTPException(
        status_code=404,
        detail=f"Query session '{query_id}' not found.",
    )


_EVENT_TYPE_MAP = {
    "agent_started": "agent",
    "agent_claim": "claim",
    "agent_revising": "agent",
    "debate_challenge": "challenge",
    "debate_response": "challenge",
    "debate_revision": "agent",
    "synthesis_complete": "system",
}


async def run_orchestrator_background(session_id: str, query_text: str, initial_state: dict):
    await asyncio.sleep(0.5)

    active_models = get_active_model_names()
    llm_active = is_configured()
    analysis_mode = "gemini" if llm_active else "retrieval_only"
    init_msg = (
        f"Initializing AEGIS Multi-Agent Swarm (Models: {active_models['recon']} / {active_models['synthesis']})..."
        if llm_active
        else "GEMINI_API_KEY not configured — running live retrieval-only mode..."
    )
    init_payload = {
        "type": "system",
        "message": init_msg,
        "progress": 5,
        "analysis_mode": analysis_mode,
        "llm_configured": llm_active,
        "models": active_models,
    }
    await manager.broadcast(session_id, init_payload)

    all_accumulated_claims = []
    final_briefing = {}
    confidence_metrics = {}
    challenges = []
    debate_transcript = []
    agent_events = []
    models_used: Dict[str, str] = {}
    graph_data: Dict[str, Any] = {}
    emitted_count = 0

    try:
        progress = 10
        async for output in orchestrator_app.astream(initial_state):
            for node_name, state_update in output.items():
                new_events = state_update.get("agent_events", [])
                if len(new_events) > emitted_count:
                    for ev in new_events[emitted_count:]:
                        ws_type = _EVENT_TYPE_MAP.get(ev.get("type", ""), "system")
                        payload: Dict[str, Any] = {
                            "type": ws_type,
                            "event": ev.get("type"),
                            "message": ev.get("message", ""),
                            "progress": progress,
                            "agent_id": ev.get("agent_id", ""),
                            "agent_name": ev.get("agent_name", ""),
                            "model": ev.get("model", ""),
                        }
                        if ev.get("type") == "agent_claim":
                            payload["claim_id"] = ev.get("claim_id")
                            payload["statement"] = ev.get("statement")
                            payload["confidence"] = ev.get("confidence")
                            payload["sources"] = ev.get("sources", [])
                        elif ev.get("type") in ("debate_challenge", "debate_response"):
                            payload["challenge_text"] = ev.get("challenge_text") or ev.get("target_statement")
                            payload["target_agent"] = ev.get("target_agent") or ev.get("challenged_agent")
                            payload["target_agent_name"] = ev.get("target_agent_name") or ev.get("challenged_agent_name")
                        elif ev.get("type") == "debate_revision":
                            payload["statement"] = ev.get("statement")
                            payload["confidence"] = ev.get("confidence")
                        await manager.broadcast(session_id, payload)
                    emitted_count = len(new_events)
                    agent_events = list(new_events)

                    # Keep SESSION_CACHE event buffer updated for late-joining WS clients
                    if session_id in SESSION_CACHE:
                        SESSION_CACHE[session_id]["agent_events"] = agent_events

                if state_update.get("models_used"):
                    models_used.update(state_update["models_used"])

                if "devil" in node_name.lower():
                    challs = state_update.get("challenges", [])
                    if challs:
                        challenges.extend(challs)
                    dt = state_update.get("debate_transcript", [])
                    if dt:
                        debate_transcript = dt
                elif "dispatch" in node_name.lower():
                    claims = state_update.get("all_claims", [])
                    if claims:
                        all_accumulated_claims = claims
                    dt = state_update.get("debate_transcript", [])
                    if dt:
                        debate_transcript = dt
                elif node_name == "synthesis":
                    final_briefing = state_update.get("final_briefing", {})
                    confidence_metrics = state_update.get("confidence_metrics", {})
                    dt = state_update.get("debate_transcript", [])
                    if dt:
                        debate_transcript = dt
                    if state_update.get("graph_data"):
                        graph_data = state_update["graph_data"]

                progress = min(progress + 20, 95)

        serialized_claims = [serialize_claim(c) for c in all_accumulated_claims]

        if not final_briefing:
            raise RuntimeError("The synthesis engine returned no briefing.")

        final_briefing["claims"] = serialized_claims
        final_briefing["debate_transcript"] = debate_transcript
        final_briefing["agent_events"] = agent_events
        final_briefing["models_used"] = models_used
        final_briefing["graph_data"] = graph_data
        final_briefing["analysis_mode"] = analysis_mode
        final_briefing["llm_configured"] = llm_active

        session_payload = {
            "query_id": session_id,
            "status": "completed",
            "query_text": query_text,
            "briefing": final_briefing,
            "confidence": confidence_metrics,
            "claims": serialized_claims,
            "challenges": challenges,
            "debate_transcript": debate_transcript,
            "agent_events": agent_events,
            "models_used": models_used,
            "graph_data": graph_data,
            "analysis_mode": analysis_mode,
            "llm_configured": llm_active,
        }
        SESSION_CACHE[session_id] = session_payload

        await manager.broadcast(session_id, {
            "type": "system",
            "event": "completed",
            "message": "✅ Synthesis and adversarial validation complete. Strategic dossier ready.",
            "progress": 100,
            "status": "completed",
            "briefing": final_briefing,
            "confidence": confidence_metrics,
        })

        await log_query_complete(session_id, "completed")
        await log_briefing(session_id, session_payload, confidence_metrics)

    except Exception as e:
        logger.error(f"Error processing query in orchestrator: {e}", exc_info=True)
        await manager.broadcast(session_id, {
            "type": "challenge",
            "event": "error",
            "message": f"❌ Orchestrator error: {str(e)}",
            "status": "failed",
        })
        SESSION_CACHE[session_id] = {
            **SESSION_CACHE.get(session_id, {}),
            "status": "failed",
            "error": str(e),
        }
        await log_query_complete(session_id, "failed")


@app.post("/api/query")
async def submit_query(
    payload: QueryPayload,
    background_tasks: BackgroundTasks,
    query: Optional[str] = Query(None),
    authorization: Optional[str] = Header(None),
):
    query_text = (query or payload.query or "").strip()
    if not query_text:
        raise HTTPException(status_code=400, detail="Query text is required.")

    saved_cfg = local_db.get_config()
    max_rounds = payload.max_rounds if payload.max_rounds is not None else int(saved_cfg.get("max_debate_rounds", 2))
    source_tier = payload.source_tier if payload.source_tier is not None else int(saved_cfg.get("min_source_tier", 2))
    graph_hops = payload.graph_hops if payload.graph_hops is not None else int(saved_cfg.get("graph_traversal_hops", 2))
    agents = payload.agents if payload.agents else ["recon", "financial", "geopolitical"]

    token = _extract_bearer_token(authorization)
    user = local_db.get_user_by_token(token or "")
    user_id = user["id"] if user else None

    session_id = str(uuid.uuid4())
    request = AgentRequest(
        query=query_text,
        session_id=session_id,
        max_rounds=max_rounds,
        source_tier=source_tier,
        graph_hops=graph_hops,
        active_agents=agents,
    )

    initial_state = {
        "request": request,
        "all_claims": [],
        "agent_responses": {},
        "challenges": [],
        "round_count": 0,
        "final_briefing": {},
        "confidence_metrics": {},
        "agent_events": [],
        "debate_transcript": [],
        "models_used": {},
        "graph_data": {},
    }

    SESSION_CACHE[session_id] = {
        "query_id": session_id,
        "status": "processing",
        "query_text": query_text,
        "briefing": {},
        "confidence": {},
        "claims": [],
        "challenges": [],
        "debate_transcript": [],
        "agent_events": [],
        "models_used": {},
        "analysis_mode": "gemini" if is_configured() else "retrieval_only",
        "llm_configured": is_configured(),
    }

    await log_query(
        query_id=session_id,
        query_text=query_text,
        agents=agents,
        max_rounds=max_rounds,
        source_tier=source_tier,
        graph_hops=graph_hops,
        user_id=user_id,
    )

    background_tasks.add_task(run_orchestrator_background, session_id, query_text, initial_state)

    return {
        "message": "Query started",
        "query_id": session_id,
        "llm_configured": is_configured(),
    }


@app.get("/api/graph/subgraph")
async def get_graph_subgraph(
    query: Optional[str] = None,
    query_id: Optional[str] = None,
    scope: Optional[str] = None,
    hops: int = 2,
):
    """
    Returns entities and semantic relationships for the Knowledge Graph Viewer UI.
    Uses Neo4j when live on bolt://localhost:7687, otherwise serves the persistent SQLite Graph Store.
    Defaults to the latest completed mission graph when no query_id is supplied so Sidebar and Results match.
    """
    sessions = local_db.get_graph_sessions(limit=15)

    if neo4j_client.is_connected() and scope != "corpus":
        try:
            target_qid = query_id or (sessions[0]["id"] if sessions and not query else None)
            if target_qid:
                cypher = """
                MATCH (n)-[r]->(m)
                WHERE n.query_id = $qid OR m.query_id = $qid
                RETURN n.name as source_name, labels(n)[0] as source_type, n.description as source_desc,
                       type(r) as relationship,
                       m.name as target_name, labels(m)[0] as target_type, m.description as target_desc
                LIMIT 60
                """
                results = neo4j_client.query(cypher, {"qid": target_qid})
            else:
                cypher = """
                MATCH (n)-[r]->(m)
                RETURN n.name as source_name, labels(n)[0] as source_type, n.description as source_desc,
                       type(r) as relationship,
                       m.name as target_name, labels(m)[0] as target_type, m.description as target_desc
                LIMIT 60
                """
                results = neo4j_client.query(cypher)

            if results:
                nodes_dict = {}
                links = []
                for row in results:
                    src_name = row["source_name"] or "Entity"
                    tgt_name = row["target_name"] or "Entity"
                    src_type = row["source_type"] or "Organization"
                    tgt_type = row["target_type"] or "Country"
                    rel = row["relationship"] or "RELATED_TO"

                    if src_name not in nodes_dict:
                        nodes_dict[src_name] = {
                            "id": src_name,
                            "name": src_name,
                            "type": src_type,
                            "description": row.get("source_desc") or "",
                        }
                    if tgt_name not in nodes_dict:
                        nodes_dict[tgt_name] = {
                            "id": tgt_name,
                            "name": tgt_name,
                            "type": tgt_type,
                            "description": row.get("target_desc") or "",
                        }
                    links.append({"source": src_name, "target": tgt_name, "label": rel})

                return {
                    "nodes": list(nodes_dict.values()),
                    "links": links,
                    "source": "neo4j_live",
                    "active_query_id": target_qid,
                    "active_query_text": query or (sessions[0]["query_text"] if sessions else None),
                    "sessions": sessions,
                }
        except Exception as e:
            logger.warning(f"Live Neo4j query skipped: {e}")

    graph_result = local_db.query_graph(query_id=query_id, query_text=query, scope=scope, limit=45)
    return {
        "nodes": graph_result.get("nodes", []),
        "links": graph_result.get("links", []),
        "source": "aegis_graph_store",
        "active_query_id": graph_result.get("active_query_id"),
        "active_query_text": graph_result.get("active_query_text"),
        "sessions": sessions,
    }


@app.websocket("/ws/{query_id}")
async def websocket_endpoint(websocket: WebSocket, query_id: str):
    await manager.connect(websocket, query_id)
    try:
        # Replay buffered events if the client connected slightly after background start
        cached = SESSION_CACHE.get(query_id)
        if cached:
            for ev in cached.get("agent_events", []):
                ws_type = _EVENT_TYPE_MAP.get(ev.get("type", ""), "system")
                await websocket.send_json({
                    "type": ws_type,
                    "event": ev.get("type"),
                    "message": ev.get("message", ""),
                    "agent_id": ev.get("agent_id", ""),
                    "agent_name": ev.get("agent_name", ""),
                    "model": ev.get("model", ""),
                    "statement": ev.get("statement"),
                    "confidence": ev.get("confidence"),
                    "sources": ev.get("sources", []),
                    "challenge_text": ev.get("challenge_text"),
                    "target_agent": ev.get("target_agent"),
                    "target_agent_name": ev.get("target_agent_name"),
                })
            if cached.get("status") == "completed":
                await websocket.send_json({
                    "type": "system",
                    "event": "completed",
                    "status": "completed",
                    "progress": 100,
                    "message": "✅ Strategic dossier ready.",
                })

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket, query_id)
    except Exception:
        manager.disconnect(websocket, query_id)
