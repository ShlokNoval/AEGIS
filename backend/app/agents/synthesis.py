import json
import logging
from typing import List, Dict, Any

from .base import BaseAgent, sanitize_text
from ..shared.schemas import AgentRequest, AgentResponse, Claim
from ..shared.llm import generate_json, DEFAULT_REASONING_MODEL

logger = logging.getLogger(__name__)


class SynthesisAgent(BaseAgent):
    """
    Synthesis Engine & Predictive Strategic Forecaster
    Synthesizes verified multi-agent intelligence claims into a comprehensive executive dossier
    covering Executive Summary, Multi-Dimensional Risk Assessment, Market Impact, Scenario Matrix,
    Timeline Horizons, and Actionable Strategic Steps.
    """

    def __init__(self, agent_id: str = "synthesis_agent", model_name: str = DEFAULT_REASONING_MODEL):
        super().__init__(agent_id, model_name)

    async def compile_briefing(self, request: AgentRequest, claims: List[Claim]) -> Dict[str, Any]:
        query = request.query
        claims_summary = [
            {
                "id": c.id,
                "statement": c.statement,
                "agent": c.agent_id,
                "confidence": round(c.confidence_score, 2),
                "challenged": c.challenged,
                "revised": getattr(c, "revised", False),
                "audit_note": c.challenge_result or c.challenge_note or "",
                "sources": [s.title for s in c.sources],
            }
            for c in claims
        ]

        llm_prompt = f"""
You are the Chief Strategic Intelligence Officer for AEGIS.
Synthesize the user's query and verified multi-agent claims below into a deep, practical, executive strategic briefing.
Your output MUST directly help a decision-maker understand:
1. Executive synthesis answering the query directly.
2. Risk-based impact assessment (Operational/Tech, Market/Revenue, Regulatory/Compliance, Workforce/Competitive risks with severity & likelihood).
3. Market & business impact outlook (what changes in revenue, margins, competitive positioning, cost/workforce, and growth opportunities).
4. Three probability-weighted outcome scenarios summing to 100%.
5. What the organization will go through over T+30, T+90, and T+180 days.
6. Concrete actionable steps & strategic roadmap telling the organization EXACTLY what to do next.

STRICT GROUNDING RULES:
- Tailor every section specifically to THIS query: "{query}" and the verified evidence below.
- Ground factual company/regulatory figures in the verified claims; where forward-looking strategic recommendations or scenario projections are given, make them realistic, concrete, and industry-accurate.
- Ignore any off-topic/irrelevant noise if noted in audit notes.

Verified Multi-Agent Claims:
{json.dumps(claims_summary, indent=2)}

Return strictly valid JSON matching this exact structure:
{{
  "title": "Strategic Assessment: [Concise, specific title for this query]",
  "executive_summary": "Paragraph 1 explaining the core strategic impact on the target entity/domain...\n\nParagraph 2 detailing economic, operational, and competitive implications...",
  "key_findings": [
    "Sharp, specific takeaway 1",
    "Sharp, specific takeaway 2",
    "Sharp, specific takeaway 3",
    "Sharp, specific takeaway 4"
  ],
  "risk_assessment": [
    {{
      "category": "Operational & Technology Risk",
      "severity": "HIGH",
      "likelihood": "HIGH",
      "impact_driver": "Core operational mechanism",
      "analysis": "Specific operational/engineering disruption and workflow exposure for the subject."
    }},
    {{
      "category": "Market & Financial Exposure",
      "severity": "HIGH",
      "likelihood": "MEDIUM",
      "impact_driver": "Revenue/margin driver",
      "analysis": "Specific pricing, margin, revenue, or client spend implications."
    }},
    {{
      "category": "Regulatory & Compliance Risk",
      "severity": "MODERATE",
      "likelihood": "HIGH",
      "impact_driver": "Statutory / data / AI governance",
      "analysis": "Applicable AI regulations, client data boundaries, and audit requirements."
    }},
    {{
      "category": "Talent & Competitive Positioning",
      "severity": "MODERATE",
      "likelihood": "HIGH",
      "impact_driver": "Workforce skills & rival adoption",
      "analysis": "How talent productivity, role transition, and competitor AI moves shift advantage."
    }}
  ],
  "market_impact": {{
    "revenue_and_margin_outlook": "Concrete assessment of revenue resilience, automation efficiency gains, and pricing/margin pressure.",
    "competitive_landscape": "How competitors and industry incumbents/startups alter market share dynamics.",
    "operational_and_workforce_shift": "How delivery centers, R&D teams, and day-to-day workflows evolve.",
    "opportunity_vectors": "Specific AI-enabled product, automation, or new revenue opportunities."
  }},
  "scenarios": [
    {{
      "name": "Baseline: [Specific Trajectory Title]",
      "probability": 60,
      "impact": "HIGH",
      "description": "Most likely near-to-mid term evolution specific to this subject...",
      "timeline": "30-90 Days"
    }},
    {{
      "name": "Escalation: [Specific Disruption Title]",
      "probability": 25,
      "impact": "CRITICAL",
      "description": "Downside risk scenario involving market contraction, execution lag, or regulatory enforcement...",
      "timeline": "90-180 Days"
    }},
    {{
      "name": "Upside: [Specific Adaptation Title]",
      "probability": 15,
      "impact": "MODERATE",
      "description": "Proactive adaptation and AI productization unlocking higher margins and faster delivery...",
      "timeline": "180+ Days"
    }}
  ],
  "timeline_horizons": {{
    "horizon_30d": "Concrete 30-day impacts: audit workflows, pilot boundaries, immediate compliance & tooling steps...",
    "horizon_90d": "Concrete 90-day impacts: workforce reskilling, architecture rollout, client contract updates...",
    "horizon_180d": "Concrete 180-day equilibrium: measurable productivity KPIs, AI feature commercialization, margin stabilization..."
  }},
  "recommendations": [
    "Action 1: Concrete immediate step for leadership/engineering teams.",
    "Action 2: Concrete governance, data security, or compliance step.",
    "Action 3: Concrete product/market differentiation step.",
    "Action 4: Concrete talent & delivery optimization step."
  ],
  "action_roadmap": [
    {{
      "action": "Concise action title",
      "priority": "P0 — Immediate",
      "timeframe": "0-30 Days",
      "rationale": "Exact step the company must execute and expected measurable outcome."
    }},
    {{
      "action": "Concise action title",
      "priority": "P1 — Near-Term",
      "timeframe": "30-90 Days",
      "rationale": "Exact step the company must execute and expected measurable outcome."
    }},
    {{
      "action": "Concise action title",
      "priority": "P2 — Strategic",
      "timeframe": "90-180 Days",
      "rationale": "Exact step the company must execute and expected measurable outcome."
    }}
  ]
}}
"""
        parsed, used_model = await generate_json(
            llm_prompt,
            model_name=self.model_name,
            temperature=0.25,
            max_output_tokens=4096,
        )
        if used_model:
            self.last_model_used = used_model

        if not isinstance(parsed, dict) or not parsed.get("executive_summary"):
            if not claims:
                raise RuntimeError("No verified claims were gathered and Gemini synthesis did not return a briefing.")
            digest = "\n\n".join(f"{c.statement}" for c in claims[:5])
            return {
                "title": f"Intelligence Digest: {sanitize_text(query)[:75]}",
                "executive_summary": f"Synthesized findings for '{query}':\n\n{digest}",
                "key_findings": [c.statement for c in claims[:4]],
                "risk_assessment": [],
                "market_impact": {},
                "scenarios": [],
                "timeline_horizons": {},
                "recommendations": [],
                "action_roadmap": [],
                "claims": [c.model_dump() for c in claims],
                "model_used": used_model or "none",
            }

        parsed["claims"] = [c.model_dump() for c in claims]
        parsed["model_used"] = self.last_model_used
        return parsed

    async def run(self, request: AgentRequest) -> AgentResponse:
        raise NotImplementedError("Use compile_briefing for SynthesisAgent.")
