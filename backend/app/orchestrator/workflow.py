import asyncio
import logging
from datetime import datetime, timezone
from typing import TypedDict, List, Dict, Any, Optional
from langgraph.graph import StateGraph, END

from app.shared.schemas import AgentRequest, Claim, AgentResponse
from app.shared.constants import MAX_DEBATE_ROUNDS, FAST_MODEL, REASONING_MODEL
from app.shared.llm import get_active_model_names

from app.agents.recon import ReconAgent
from app.agents.financial import FinancialAgent
from app.agents.geopolitical import GeopoliticalAgent
from app.agents.devil_advocate import DevilsAdvocateAgent
from app.agents.synthesis import SynthesisAgent
from app.confidence.engine import ConfidenceEngine
from app.retrieval.graph import extract_and_persist_query_graph

logger = logging.getLogger(__name__)

# Agent registry mapping short keys + full IDs
AGENT_REGISTRY = {
    "recon_agent":        (ReconAgent,       "Reconnaissance Operative"),
    "financial_agent":    (FinancialAgent,   "Financial Operative"),
    "geopolitical_agent": (GeopoliticalAgent,"Geopolitical Operative"),
}

SHORT_TO_AGENT_ID = {
    "recon": "recon_agent",
    "recon_agent": "recon_agent",
    "financial": "financial_agent",
    "financial_agent": "financial_agent",
    "geopolitical": "geopolitical_agent",
    "geopolitical_agent": "geopolitical_agent",
}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%H:%M:%S")


class OrchestratorState(TypedDict, total=False):
    request: AgentRequest
    all_claims: List[Claim]
    agent_responses: Dict[str, AgentResponse]
    challenges: List[Dict[str, Any]]
    round_count: int
    final_briefing: Dict[str, Any]
    confidence_metrics: Dict[str, Any]
    agent_events: List[Dict[str, Any]]
    debate_transcript: List[Dict[str, Any]]
    models_used: Dict[str, str]
    graph_data: Dict[str, Any]


def _selected_agents(req: AgentRequest) -> Dict[str, Any]:
    requested = req.active_agents or ["recon", "financial", "geopolitical"]
    selected_ids = []
    for item in requested:
        mapped = SHORT_TO_AGENT_ID.get(item.strip().lower())
        if mapped and mapped in AGENT_REGISTRY and mapped not in selected_ids:
            selected_ids.append(mapped)
    if not selected_ids:
        selected_ids = list(AGENT_REGISTRY.keys())
    return {aid: AGENT_REGISTRY[aid][0]() for aid in selected_ids}


async def dispatch_agents(state: OrchestratorState):
    req = state["request"]
    round_count = state.get("round_count", 0)
    challenges = state.get("challenges", [])
    agent_events: List[Dict[str, Any]] = list(state.get("agent_events", []))
    debate_transcript: List[Dict[str, Any]] = list(state.get("debate_transcript", []))
    models_used: Dict[str, str] = dict(state.get("models_used", {}))

    agent_map = _selected_agents(req)
    active_models = get_active_model_names()

    if round_count == 0 or not challenges:
        logger.info(f"LangGraph: Parallel dispatch {list(agent_map.keys())} for query: '{req.query}'")

        for agent_id in agent_map:
            _, display_name = AGENT_REGISTRY[agent_id]
            model_name = active_models.get(agent_id.replace("_agent", ""), FAST_MODEL)
            agent_events.append({
                "type": "agent_started",
                "time": _now(),
                "agent_id": agent_id,
                "agent_name": display_name,
                "model": model_name,
                "message": f"▶ {display_name} ({model_name}) deployed — gathering live intelligence...",
            })

        tasks = [agent.run(req) for agent in agent_map.values()]
        responses = await asyncio.gather(*tasks)

        all_claims: List[Claim] = []
        agent_resp_dict: Dict[str, AgentResponse] = {}

        for r in responses:
            agent_resp_dict[r.agent_id] = r
            all_claims.extend(r.claims)
            actual_model = r.model_used or active_models.get(r.agent_id.replace("_agent", ""), FAST_MODEL)
            models_used[r.agent_id] = actual_model
            _, display_name = AGENT_REGISTRY.get(r.agent_id, (None, r.agent_id))

            for c in r.claims:
                agent_events.append({
                    "type": "agent_claim",
                    "time": _now(),
                    "agent_id": r.agent_id,
                    "agent_name": display_name,
                    "model": actual_model,
                    "claim_id": c.id,
                    "statement": c.statement,
                    "confidence": round(c.confidence_score * 100),
                    "sources": [s.title for s in c.sources],
                    "message": (
                        f"📋 [{display_name}] Claim (conf. {round(c.confidence_score*100)}%): "
                        f"{c.statement[:160]}{'...' if len(c.statement) > 160 else ''}"
                    ),
                })

    else:
        logger.info(f"LangGraph: Debate revision round {round_count + 1}")
        all_claims = list(state.get("all_claims", []))
        agent_resp_dict = dict(state.get("agent_responses", {}))
        challenged_agent_ids = set(c.get("agent_id") for c in challenges if c.get("agent_id"))

        for agent_id in challenged_agent_ids:
            if agent_id in agent_map:
                _, display_name = AGENT_REGISTRY[agent_id]
                model_hint = models_used.get(agent_id, FAST_MODEL)
                agent_events.append({
                    "type": "agent_revising",
                    "time": _now(),
                    "agent_id": agent_id,
                    "agent_name": display_name,
                    "model": model_hint,
                    "message": f"🔄 [{display_name}] Revising claim in response to Devil's Advocate challenge...",
                })

                agent = agent_map[agent_id]
                agent_claims = [c for c in all_claims if c.agent_id == agent_id]
                agent_challenges = [c for c in challenges if c.get("agent_id") == agent_id]
                revised_resp = await agent.challenge_review(req, agent_challenges, existing_claims=agent_claims)
                agent_resp_dict[agent_id] = revised_resp
                actual_model = revised_resp.model_used or model_hint
                models_used[agent_id] = actual_model

                for rev_claim in revised_resp.claims:
                    for idx, existing in enumerate(all_claims):
                        if existing.id == rev_claim.id:
                            all_claims[idx] = rev_claim

                    if rev_claim.challenged and rev_claim.challenge_note:
                        agent_events.append({
                            "type": "debate_revision",
                            "time": _now(),
                            "agent_id": agent_id,
                            "agent_name": display_name,
                            "model": actual_model,
                            "claim_id": rev_claim.id,
                            "statement": rev_claim.statement,
                            "confidence": round(rev_claim.confidence_score * 100),
                            "message": (
                                f"✅ [{display_name}] Revised Claim (conf. {round(rev_claim.confidence_score*100)}%): "
                                f"{rev_claim.statement[:160]}{'...' if len(rev_claim.statement) > 160 else ''}"
                            ),
                        })

                        debate_transcript.append({
                            "round": round_count,
                            "type": "revision",
                            "agent_id": agent_id,
                            "agent_name": display_name,
                            "statement": rev_claim.statement,
                            "confidence": round(rev_claim.confidence_score * 100),
                        })

    return {
        "all_claims": all_claims,
        "agent_responses": agent_resp_dict,
        "round_count": round_count + 1,
        "agent_events": agent_events,
        "debate_transcript": debate_transcript,
        "models_used": models_used,
    }


async def devils_advocate_review(state: OrchestratorState):
    agent_events: List[Dict[str, Any]] = list(state.get("agent_events", []))
    debate_transcript: List[Dict[str, Any]] = list(state.get("debate_transcript", []))
    all_claims = list(state.get("all_claims", []))
    round_count = state.get("round_count", 1)
    models_used: Dict[str, str] = dict(state.get("models_used", {}))

    active_models = get_active_model_names()
    da_model = active_models.get("devils_advocate", REASONING_MODEL)

    agent_events.append({
        "type": "agent_started",
        "time": _now(),
        "agent_id": "devils_advocate",
        "agent_name": "Devil's Advocate",
        "model": da_model,
        "message": f"⚔️ Devil's Advocate ({da_model}) initiating adversarial challenge pass...",
    })

    target_claim: Optional[Claim] = None
    for claim in all_claims:
        if not claim.challenged:
            target_claim = claim
            break
    if not target_claim and all_claims:
        target_claim = sorted(all_claims, key=lambda c: c.confidence_score)[0]

    if target_claim:
        _, target_agent_display = AGENT_REGISTRY.get(target_claim.agent_id, (None, target_claim.agent_id))
        agent_events.append({
            "type": "debate_challenge",
            "time": _now(),
            "agent_id": "devils_advocate",
            "agent_name": "Devil's Advocate",
            "model": da_model,
            "target_claim_id": target_claim.id,
            "target_agent": target_claim.agent_id,
            "target_agent_name": target_agent_display,
            "target_statement": target_claim.statement,
            "message": (
                f"🎯 Devil's Advocate targeting [{target_agent_display}] claim: "
                f"\"{target_claim.statement[:140]}{'...' if len(target_claim.statement) > 140 else ''}\""
            ),
        })
        debate_transcript.append({
            "round": round_count,
            "type": "challenge_target",
            "agent_id": "devils_advocate",
            "agent_name": "Devil's Advocate",
            "target_agent": target_claim.agent_id,
            "target_agent_name": target_agent_display,
            "target_statement": target_claim.statement,
            "target_confidence": round(target_claim.confidence_score * 100),
        })

    da_agent = DevilsAdvocateAgent()
    da_response = await da_agent.run_review(state["request"], all_claims)
    actual_da_model = da_response.get("model_used") or da_model
    models_used["devils_advocate"] = actual_da_model

    challenges = da_response.get("challenges", [])
    audit_notes = da_response.get("all_audit_notes", [])
    updated_claims = da_response.get("updated_claims", all_claims)

    for ch in audit_notes:
        challenge_text = ch.get("challenge_text", "")
        challenged_agent_id = ch.get("agent_id", "")
        _, challenged_agent_display = AGENT_REGISTRY.get(challenged_agent_id, (None, challenged_agent_id))

        agent_events.append({
            "type": "debate_response",
            "time": _now(),
            "agent_id": "devils_advocate",
            "agent_name": "Devil's Advocate",
            "model": actual_da_model,
            "claim_id": ch.get("claim_id"),
            "challenge_text": challenge_text,
            "message": f"💬 Devil's Advocate: \"{challenge_text}\"",
        })

        debate_transcript.append({
            "round": round_count,
            "type": "challenge_response",
            "agent_id": "devils_advocate",
            "agent_name": "Devil's Advocate",
            "model": actual_da_model,
            "challenged_agent": challenged_agent_id,
            "challenged_agent_name": challenged_agent_display,
            "challenge_text": challenge_text,
        })

    return {
        "challenges": challenges,
        "all_claims": updated_claims,
        "agent_events": agent_events,
        "debate_transcript": debate_transcript,
        "models_used": models_used,
    }


async def synthesis(state: OrchestratorState):
    agent_events: List[Dict[str, Any]] = list(state.get("agent_events", []))
    debate_transcript: List[Dict[str, Any]] = list(state.get("debate_transcript", []))
    all_claims = state.get("all_claims", [])
    models_used: Dict[str, str] = dict(state.get("models_used", {}))

    active_models = get_active_model_names()
    synth_model = active_models.get("synthesis", REASONING_MODEL)

    agent_events.append({
        "type": "agent_started",
        "time": _now(),
        "agent_id": "synthesis_agent",
        "agent_name": "Synthesis Engine",
        "model": synth_model,
        "message": f"🧠 Synthesis Engine ({synth_model}) compiling multi-horizon strategic dossier...",
    })

    synthesis_agent = SynthesisAgent()
    briefing = await synthesis_agent.compile_briefing(state["request"], all_claims)
    actual_synth_model = briefing.get("model_used") or synth_model
    models_used["synthesis_agent"] = actual_synth_model

    # Extract & persist query-specific entities & relationships into Knowledge Graph (SQLite + Neo4j)
    req = state["request"]
    graph_data = await extract_and_persist_query_graph(
        query_text=req.query,
        claims=all_claims,
        query_id=req.session_id,
        briefing=briefing,
    )

    confidence_engine = ConfidenceEngine()
    metrics = confidence_engine.global_confidence(all_claims)

    agent_events.append({
        "type": "synthesis_complete",
        "time": _now(),
        "agent_id": "synthesis_agent",
        "agent_name": "Synthesis Engine",
        "model": actual_synth_model,
        "total_claims": len(all_claims),
        "global_score": metrics.get("global_score", 0),
        "message": (
            f"✅ Synthesis complete — {len(all_claims)} claims validated, "
            f"{len(graph_data.get('nodes', []))} entities mapped, "
            f"global confidence {metrics.get('global_score', 0)}%"
        ),
    })

    logger.info(f"LangGraph: Synthesis completed (global confidence: {metrics.get('global_score')}%)")

    return {
        "final_briefing": briefing,
        "confidence_metrics": metrics,
        "agent_events": agent_events,
        "debate_transcript": debate_transcript,
        "models_used": models_used,
        "graph_data": graph_data,
    }


def should_continue(state: OrchestratorState):
    challenges = state.get("challenges", [])
    round_count = state.get("round_count", 1)
    max_rounds = state.get("request").max_rounds if state.get("request") else MAX_DEBATE_ROUNDS

    if len(challenges) > 0 and round_count < max_rounds:
        return "dispatch_agents"
    return "synthesis"


def create_workflow():
    workflow = StateGraph(OrchestratorState)

    workflow.add_node("dispatch_agents", dispatch_agents)
    workflow.add_node("devils_advocate_review", devils_advocate_review)
    workflow.add_node("synthesis", synthesis)

    workflow.set_entry_point("dispatch_agents")
    workflow.add_edge("dispatch_agents", "devils_advocate_review")
    workflow.add_conditional_edges("devils_advocate_review", should_continue, {
        "dispatch_agents": "dispatch_agents",
        "synthesis": "synthesis",
    })
    workflow.add_edge("synthesis", END)

    return workflow.compile()
