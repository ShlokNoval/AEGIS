import asyncio
import os
import sys
import uuid

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.confidence.engine import ConfidenceEngine
from app.database import local_db
from app.orchestrator.workflow import create_workflow
from app.shared.constants import SourceTier
from app.shared.schemas import AgentRequest, Claim, SourceCitation


def test_confidence_engine_scoring():
    engine = ConfidenceEngine()
    source = SourceCitation(
        id="s1",
        title="BIS Directive",
        tier=SourceTier.TIER_1,
        snippet="Mandatory export licensing",
        trust_score=0.95,
    )
    claim = Claim(
        id="c1",
        statement="ASML DUV export controls limit Chinese sub-7nm yields",
        confidence_score=0.85,
        sources=[source],
        agent_id="recon_agent",
    )

    score = engine.score_claim(claim, challenge_survived=True)
    assert 0.1 <= score <= 1.0
    assert score > 0.85


def test_global_confidence_metrics():
    engine = ConfidenceEngine()
    source = SourceCitation(
        id="s1",
        title="BIS Directive",
        tier=SourceTier.TIER_1,
        snippet="Mandatory export licensing",
        trust_score=0.95,
    )
    claims = [
        Claim(
            id="c1",
            statement="Statement 1",
            confidence_score=0.90,
            sources=[source],
            agent_id="recon_agent",
        ),
        Claim(
            id="c2",
            statement="Statement 2",
            confidence_score=0.80,
            sources=[source],
            agent_id="financial_agent",
        ),
    ]

    metrics = engine.global_confidence(claims)
    assert "global_score" in metrics
    assert "evidence_richness" in metrics
    assert "consensus_score" in metrics
    assert "challenge_survival_rate" in metrics
    assert metrics["global_score"] > 0


def test_local_db_auth_and_persistence():
    email = f"pytest_{uuid.uuid4().hex[:8]}@aegis.test"
    reg, err = local_db.register_user(email=email, password="secure_password_123", full_name="Pytest Operative")
    assert err is None
    assert reg and reg["access_token"]

    user = local_db.get_user_by_token(reg["access_token"])
    assert user and user["email"] == email

    bad_login, bad_err = local_db.authenticate_user(email=email, password="wrong_password")
    assert bad_login is None
    assert bad_err is not None

    good_login, good_err = local_db.authenticate_user(email=email, password="secure_password_123")
    assert good_err is None
    assert good_login and good_login["user"]["email"] == email

    local_db.logout_token(good_login["access_token"])


def test_workflow_execution():
    async def _run():
        app = create_workflow()
        request = AgentRequest(
            query="Impact of semiconductor export controls",
            session_id="test_pytest",
            max_rounds=1,
        )
        state = {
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
        return await app.ainvoke(state)

    result = asyncio.run(_run())
    briefing = result.get("final_briefing", {})
    assert "title" in briefing
    assert "executive_summary" in briefing
    assert len(briefing.get("claims", [])) > 0
    assert len(briefing.get("scenarios", [])) >= 1
