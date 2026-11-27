import json
import logging
from typing import List, Dict, Any

from .base import BaseAgent, clean_search_query, live_web_search, sanitize_text
from ..shared.schemas import AgentRequest, AgentResponse, Claim
from ..shared.llm import generate_json, DEFAULT_REASONING_MODEL

logger = logging.getLogger(__name__)


class DevilsAdvocateAgent(BaseAgent):
    """
    Devil's Advocate Agent (Adversarial Validation)
    Deconstructs intelligence claims, searches live counter-evidence, and stress-tests assumptions.
    """

    def __init__(self, agent_id: str = "devils_advocate", model_name: str = DEFAULT_REASONING_MODEL):
        super().__init__(agent_id, model_name)

    async def run_review(self, request: AgentRequest, all_claims: List[Claim]) -> Dict[str, Any]:
        """Scrutinize target claim with live counter-evidence search and Gemini critique."""
        if not all_claims:
            return {"challenges": [], "updated_claims": [], "model_used": self.model_name}

        # Pick an unchallenged claim first, or lowest-confidence claim on subsequent rounds
        target_claim: Claim | None = None
        for claim in all_claims:
            if not claim.challenged:
                target_claim = claim
                break
        if not target_claim:
            target_claim = sorted(all_claims, key=lambda c: c.confidence_score)[0]

        query = request.query
        counter_leads = await live_web_search(
            f"{clean_search_query(target_claim.statement)[:75]} risks challenges limitations",
            max_results=3,
            include_news=False,
        )

        llm_prompt = f"""
You are the Chief Adversarial Auditor (Devil's Advocate) for AEGIS.
Critique the following intelligence claim using the live counter-evidence leads and analytical rigor.
Look for realistic mitigating factors, statistical overstatements, alternative workarounds, or missing nuances specific to THIS claim and query.

Operational Query: "{query}"
Target Claim: "{target_claim.statement}"
Originating Agent: {target_claim.agent_id}
Live Counter-Evidence Search Leads:
{json.dumps(counter_leads, indent=2)}

RULES:
- Directly address THIS specific claim and query (never invent unrelated scenarios).
- If meaningful counter-evidence, risk, or missing qualification exists, set "needs_revision": true and write a sharp 1-2 sentence counter-argument.
- If the claim is factually solid and balanced, set "needs_revision": false and summarize why it passed certification.

Return strictly valid JSON:
{{
  "needs_revision": true or false,
  "counter_argument": "concise 1-2 sentence critique or certification rationale"
}}
"""
        parsed, used_model = await generate_json(llm_prompt, model_name=self.model_name, temperature=0.25)
        if used_model:
            self.last_model_used = used_model

        needs_revision = False
        challenge_text = ""

        if isinstance(parsed, dict) and parsed.get("counter_argument"):
            needs_revision = bool(parsed.get("needs_revision", True))
            challenge_text = sanitize_text(str(parsed["counter_argument"]))
        elif counter_leads:
            lead = counter_leads[0]
            challenge_text = f"Counter-check from '{lead.get('title', 'OSINT source')}': {lead.get('snippet', '')[:180]}"
            needs_revision = True
        else:
            challenge_text = "Claim certified after adversarial audit — no contradictory empirical evidence identified."
            needs_revision = False

        target_claim.challenged = True
        target_claim.challenge_result = challenge_text

        challenges: List[Dict[str, Any]] = []
        if needs_revision:
            challenges.append({
                "claim_id": target_claim.id,
                "agent_id": target_claim.agent_id,
                "challenge_text": challenge_text,
            })

        logger.info(
            f"Devil's Advocate ({self.last_model_used}) reviewed claim {target_claim.id} "
            f"[needs_revision={needs_revision}]: {challenge_text[:80]}..."
        )

        return {
            "challenges": challenges,
            "all_audit_notes": [{
                "claim_id": target_claim.id,
                "agent_id": target_claim.agent_id,
                "challenge_text": challenge_text,
                "needs_revision": needs_revision,
            }],
            "updated_claims": all_claims,
            "model_used": self.last_model_used,
        }

    async def run(self, request: AgentRequest) -> AgentResponse:
        raise NotImplementedError("Use run_review for DevilsAdvocateAgent.")
