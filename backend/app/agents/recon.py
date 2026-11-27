import asyncio
import time
import json
import logging
from typing import List

from .base import BaseAgent, clean_search_query, live_web_search, sanitize_text
from ..shared.schemas import AgentRequest, AgentResponse, Claim, SourceCitation
from ..shared.constants import SourceTier
from ..shared.llm import generate_json, DEFAULT_FAST_MODEL

logger = logging.getLogger(__name__)


class ReconAgent(BaseAgent):
    """
    Reconnaissance Operative
    Gathers live OSINT via DuckDuckGo and internal dossiers via ChromaDB/GraphRAG.
    """

    def __init__(self, agent_id: str = "recon_agent", model_name: str = DEFAULT_FAST_MODEL):
        super().__init__(agent_id, model_name)

    async def run(self, request: AgentRequest) -> AgentResponse:
        start_time = time.time()
        query = request.query

        clean_q = clean_search_query(query)
        osint_results, rag_context = await asyncio.gather(
            live_web_search(clean_q, max_results=5),
            self.retrieve_context(query, collection_name="general_docs", hops=request.graph_hops),
        )

        tier_instruction = ""
        if request.source_tier == 1:
            tier_instruction = "Prefer Tier 1 official, government, regulatory, or corporate filing sources whenever present."
        elif request.source_tier == 2:
            tier_instruction = "Use Tier 1 official sources and Tier 2 reputable news/industry intelligence sources."

        llm_prompt = f"""
You are the Reconnaissance Operative for AEGIS, an AI Intelligence System.
Analyze the user's query using ONLY the retrieved Live OSINT Leads and Internal Intelligence Dossiers below.
Generate 2-3 precise, factual intelligence claims grounded strictly in the provided evidence.
{tier_instruction}

ANTI-HALLUCINATION RULES:
- Every claim MUST be directly tied to the central entities/subject of the query.
- Cite ONLY real titles and URLs present in OSINT Leads or Internal Intelligence Dossiers.
- Do NOT invent statistics, dates, or fake URLs.
- Only return [] if neither OSINT Leads nor Internal Dossiers contain any relevant information.

Query: "{query}"

Live OSINT Leads (DuckDuckGo):
{json.dumps(osint_results, indent=2)}

Internal Intelligence Dossiers (GraphRAG):
{rag_context}

Return strictly valid JSON array:
[
  {{
    "statement": "concise factual claim directly answering an aspect of the query",
    "confidence_score": 0.85,
    "source_title": "exact title from retrieved source",
    "source_url": "exact URL from OSINT lead or empty string for internal dossier",
    "source_tier": 1 or 2,
    "snippet": "verbatim or accurate summary excerpt from that source"
  }}
]
"""
        parsed, used_model = await generate_json(llm_prompt, model_name=self.model_name, temperature=0.15)
        if used_model:
            self.last_model_used = used_model

        claims: List[Claim] = []
        if isinstance(parsed, list):
            for idx, item in enumerate(parsed[:3]):
                statement = sanitize_text(str(item.get("statement", "")))
                if not statement:
                    continue
                raw_tier = item.get("source_tier", 2)
                tier_enum = SourceTier.TIER_1 if int(raw_tier) == 1 else (
                    SourceTier.TIER_3 if int(raw_tier) >= 3 else SourceTier.TIER_2
                )
                trust = 0.92 if tier_enum == SourceTier.TIER_1 else (0.68 if tier_enum == SourceTier.TIER_3 else 0.84)
                source = SourceCitation(
                    id=f"src_recon_{idx}",
                    url=str(item.get("source_url") or (osint_results[idx]["url"] if idx < len(osint_results) else "") or ""),
                    title=sanitize_text(str(item.get("source_title") or "OSINT Intelligence Source")),
                    tier=tier_enum,
                    trust_score=trust,
                    snippet=sanitize_text(str(item.get("snippet") or statement)),
                )
                try:
                    conf = max(0.1, min(0.98, float(item.get("confidence_score", 0.84))))
                except (TypeError, ValueError):
                    conf = 0.84
                claims.append(Claim(
                    id=f"clm_recon_{idx}",
                    statement=statement,
                    confidence_score=conf,
                    sources=[source],
                    agent_id=self.agent_id,
                    model_used=used_model or self.model_name,
                ))

        # Grounded non-LLM extraction strictly from real live OSINT leads if LLM returned empty
        if not claims and osint_results:
            for idx, res in enumerate(osint_results[:2]):
                body = res.get("snippet", "").strip()
                if not body:
                    continue
                source = SourceCitation(
                    id=f"src_recon_osint_{idx}",
                    url=res.get("url", ""),
                    title=res.get("title", "OSINT Web Lead"),
                    tier=SourceTier.TIER_2,
                    trust_score=0.80,
                    snippet=body[:300],
                )
                claims.append(Claim(
                    id=f"clm_recon_{idx}",
                    statement=body[:240] + ("." if not body.endswith(".") else ""),
                    confidence_score=0.78,
                    sources=[source],
                    agent_id=self.agent_id,
                    model_used=used_model or self.model_name,
                ))

        execution_time = int((time.time() - start_time) * 1000)
        return AgentResponse(
            agent_id=self.agent_id,
            status="success",
            claims=claims,
            raw_output=f"Reconnaissance completed using {self.last_model_used}. Extracted {len(claims)} evidence-backed claims.",
            execution_time_ms=execution_time,
            model_used=self.last_model_used,
        )
