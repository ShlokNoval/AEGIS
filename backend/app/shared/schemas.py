from typing import List, Optional, Any, Dict
from pydantic import BaseModel, Field
from datetime import datetime
from .constants import SourceTier


class SourceCitation(BaseModel):
    model_config = {"extra": "ignore"}
    id: str
    url: Optional[str] = None
    title: str
    tier: SourceTier
    trust_score: float = Field(default=0.80, ge=0.0, le=1.0)
    snippet: str
    accessed_at: datetime = Field(default_factory=datetime.utcnow)


class Claim(BaseModel):
    model_config = {"protected_namespaces": ()}
    id: str
    statement: str
    confidence_score: float = Field(ge=0.0, le=1.0)
    sources: List[SourceCitation]
    challenged: bool = False
    challenge_result: Optional[str] = None
    challenge_note: Optional[str] = None
    revised: bool = False
    agent_id: str
    model_used: Optional[str] = None


class AgentRequest(BaseModel):
    query: str
    session_id: str
    max_rounds: int = 2
    source_tier: int = 2
    graph_hops: int = 2
    active_agents: List[str] = Field(default_factory=lambda: ["recon", "financial", "geopolitical"])


class AgentResponse(BaseModel):
    model_config = {"protected_namespaces": ()}
    agent_id: str
    status: str
    claims: List[Claim]
    raw_output: str
    execution_time_ms: int
    model_used: Optional[str] = None


class WSMessage(BaseModel):
    event_type: str  # e.g., "agent_started", "claim_challenged", "briefing_ready"
    agent_id: Optional[str] = None
    payload: Dict[str, Any]
    timestamp: datetime = Field(default_factory=datetime.utcnow)
