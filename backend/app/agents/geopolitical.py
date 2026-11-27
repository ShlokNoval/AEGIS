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


class GeopoliticalAgent(BaseAgent):
    """
    Geopolitical Operative
    Tracks sovereign policy mandates, international sanctions regimes, and regulatory compliance vectors.
    """

    def __init__(self, agent_id: str = "geopolitical_agent", model_name: str = DEFAULT_FAST_MODEL):
        super().__init__(agent_id, model_name)

    async def run(self, request: AgentRequest) -> AgentResponse:
        start_time = time.time()
        query = request.query

        clean_q = clean_search_query(query)
        geo_leads, rag_context = await asyncio.gather(
            live_web_search(f"{clean_q} regulation policy market", max_results=5),
            self.retrieve_context(query, collection_name="general_docs", hops=request.graph_hops),
        )

        llm_prompt = f"""
You are the Geopolitical Intelligence Operative for AEGIS.
Analyze the regulatory, policy, jurisdictional, cross-border trade, and geopolitical implications of the query using ONLY the retrieved Geopolitical Leads and Internal Policy Dossiers below.
Generate 2 concise, evidence-grounded claims.

ANTI-HALLUCINATION RULES:
- Cite ONLY real governing bodies, regulations, URLs, and titles from the retrieved leads or dossiers below.
- Do NOT invent treaty names or fake regulatory URLs.
- Only return [] if neither the retrieved leads nor dossiers contain relevant policy/geopolitical information for the query.

Query: "{query}"

Live Policy & Geopolitical Leads (DuckDuckGo):
{json.dumps(geo_leads, indent=2)}

Internal Policy Dossiers (GraphRAG):
{rag_context}

Return strictly valid JSON array:
[
  {{
    "statement": "analytical geopolitical or regulatory claim strictly relevant to the query",
    "confidence_score": 0.87,
    "source_title": "title from retrieved lead or dossier",
    "source_url": "URL from retrieved lead or empty string",
    "source_tier": 1 or 2,
    "snippet": "supporting excerpt from the retrieved text"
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
                tier_enum = SourceTier.TIER_1 if int(raw_tier) == 1 else SourceTier.TIER_2
                source = SourceCitation(
                    id=f"src_geo_{idx}",
                    url=str(item.get("source_url") or (geo_leads[idx]["url"] if idx < len(geo_leads) else "") or ""),
                    title=sanitize_text(str(item.get("source_title") or "Geopolitical & Policy Source")),
                    tier=tier_enum,
                    trust_score=0.92 if tier_enum == SourceTier.TIER_1 else 0.84,
                    snippet=sanitize_text(str(item.get("snippet") or statement)),
                )
                try:
                    conf = max(0.1, min(0.98, float(item.get("confidence_score", 0.87))))
                except (TypeError, ValueError):
                    conf = 0.87
                claims.append(Claim(
                    id=f"clm_geo_{idx}",
                    statement=statement,
                    confidence_score=conf,
                    sources=[source],
                    agent_id=self.agent_id,
                    model_used=used_model or self.model_name,
                ))

        # Grounded non-LLM extraction strictly from real retrieved web leads if LLM returned empty
        if not claims and geo_leads:
            for idx, lead in enumerate(geo_leads[:2]):
                snippet = lead.get("snippet", "").strip()
                if not snippet:
                    continue
                source = SourceCitation(
                    id=f"src_geo_wire_{idx}",
                    url=lead.get("url", ""),
                    title=lead.get("title", "Geopolitical News Lead"),
                    tier=SourceTier.TIER_2,
                    trust_score=0.82,
                    snippet=snippet[:300],
                )
                claims.append(Claim(
                    id=f"clm_geo_{idx}",
                    statement=snippet[:240] + ("." if not snippet.endswith(".") else ""),
                    confidence_score=0.80,
                    sources=[source],
                    agent_id=self.agent_id,
                    model_used=used_model or self.model_name,
                ))

        execution_time = int((time.time() - start_time) * 1000)
        return AgentResponse(
            agent_id=self.agent_id,
            status="success",
            claims=claims,
            raw_output=f"Geopolitical review finalized using {self.last_model_used}. Extracted {len(claims)} claims.",
            execution_time_ms=execution_time,
            model_used=self.last_model_used,
        )
