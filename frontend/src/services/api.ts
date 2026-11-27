const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000/api';

export const SESSION_STORAGE_KEY = 'aegis_session';

export interface AuthUser {
  id: string;
  email: string;
  full_name?: string;
  role: string;
  clearance: string;
  created_at?: string;
}

export interface AuthSession {
  user: AuthUser;
  access_token: string;
}

export function getStoredSession(): AuthSession | null {
  try {
    const raw = localStorage.getItem(SESSION_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed?.access_token && parsed?.user?.email) return parsed;
    return null;
  } catch {
    return null;
  }
}

export function setStoredSession(session: AuthSession) {
  localStorage.setItem(SESSION_STORAGE_KEY, JSON.stringify(session));
}

export function clearStoredSession() {
  localStorage.removeItem(SESSION_STORAGE_KEY);
}

function authHeaders(): Record<string, string> {
  const session = getStoredSession();
  const headers: Record<string, string> = { 'Content-Type': 'application/json' };
  if (session?.access_token) {
    headers['Authorization'] = `Bearer ${session.access_token}`;
  }
  return headers;
}

export interface SourceCitation {
  id?: string;
  title: string;
  url?: string;
  tier: number | string;
  trust_score: number;
  snippet?: string;
}

export interface Claim {
  id: string;
  statement: string;
  confidence_score: number;
  agent_id: string;
  model_used?: string;
  challenged?: boolean;
  revised?: boolean;
  challenge_result?: string;
  challenge_note?: string;
  sources: SourceCitation[];
}

export interface ConfidenceMetrics {
  overall_score?: number;
  global_score?: number;
  evidence_richness?: number;
  consensus_score?: number;
  challenge_survival_rate?: number;
}

export interface PredictiveScenario {
  name: string;
  probability: number;
  impact: "LOW" | "MODERATE" | "HIGH" | "CRITICAL" | "SEVERE" | string;
  description: string;
  timeline: string;
}

export interface TimelineHorizons {
  horizon_30d?: string;
  horizon_90d?: string;
  horizon_180d?: string;
}

export interface RiskDimension {
  category: string;
  severity: "CRITICAL" | "HIGH" | "MODERATE" | "LOW" | string;
  likelihood?: "HIGH" | "MEDIUM" | "LOW" | string;
  impact_driver?: string;
  analysis: string;
}

export interface MarketImpactOutlook {
  revenue_and_margin_outlook?: string;
  competitive_landscape?: string;
  operational_and_workforce_shift?: string;
  opportunity_vectors?: string;
}

export interface ActionRoadmapItem {
  action: string;
  priority: string;
  timeframe: string;
  rationale: string;
}

export interface BriefingData {
  title?: string;
  executive_summary?: string;
  key_findings?: string[];
  risk_assessment?: RiskDimension[];
  market_impact?: MarketImpactOutlook;
  scenarios?: PredictiveScenario[];
  timeline_horizons?: TimelineHorizons;
  recommendations?: string[];
  action_roadmap?: ActionRoadmapItem[];
  claims?: Claim[];
  models_used?: Record<string, string>;
  sections?: Array<{ title: string; content: string }>;
}

export interface DebateEntry {
  round: number;
  type: "challenge_target" | "challenge_response" | "revision";
  agent_id?: string;
  agent_name?: string;
  model?: string;
  target_agent?: string;
  target_agent_name?: string;
  target_statement?: string;
  target_confidence?: number;
  challenge_text?: string;
  challenged_agent?: string;
  challenged_agent_name?: string;
  statement?: string;
  confidence?: number;
}

export interface AgentTraceEvent {
  type?: string;
  time?: string;
  agent_id?: string;
  agent_name?: string;
  model?: string;
  message?: string;
  statement?: string;
  confidence?: number;
  sources?: string[];
  challenge_text?: string;
  target_agent_name?: string;
  target_statement?: string;
}

export interface GraphNode {
  id: string;
  name: string;
  type: string;
  country?: string;
  tier?: string;
  description?: string;
}

export interface GraphLink {
  source: string;
  target: string;
  label: string;
}

export interface GraphSession {
  id: string;
  query_text: string;
  created_at: string;
  node_count: number;
}

export interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
  source?: string;
  active_query_id?: string | null;
  active_query_text?: string | null;
  sessions?: GraphSession[];
}

export interface QueryResult {
  query_id: string;
  status: "processing" | "completed" | "failed";
  error?: string;
  query_text: string;
  briefing: BriefingData;
  confidence: ConfidenceMetrics;
  claims: Claim[];
  challenges?: Array<{ claim_id: string; challenge_text?: string; challenge?: string; status?: string }>;
  debate_transcript?: DebateEntry[];
  agent_events?: AgentTraceEvent[];
  models_used?: Record<string, string>;
  graph_data?: GraphData;
  analysis_mode?: "gemini" | "retrieval_only" | string;
  llm_configured?: boolean;
  created_at?: string;
}

export interface HistoryRecord {
  id: string;
  query_text: string;
  status: "processing" | "completed" | "failed";
  created_at: string;
}

export interface SystemConfig {
  models: Record<string, string>;
  parameters: {
    max_debate_rounds: number;
    min_source_tier: number;
    graph_traversal_hops: number;
    timeout_seconds: number;
  };
  status: {
    vector_store?: string;
    vector_chunks?: number;
    knowledge_graph?: string;
    graph_entities?: number;
    graph_relations?: number;
    neo4j?: string;
    chromadb?: string;
    database?: string;
    supabase?: string;
    llm?: string;
    [key: string]: string | number | undefined;
  };
  llm_configured?: boolean;
}

export const api = {
  async register(email: string, password: string, fullName = ''): Promise<AuthSession> {
    const response = await fetch(`${API_BASE_URL}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, full_name: fullName }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.detail || `Registration failed (${response.status})`);
    }
    setStoredSession(payload);
    return payload;
  },

  async login(email: string, password: string): Promise<AuthSession> {
    const response = await fetch(`${API_BASE_URL}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(payload.detail || `Login failed (${response.status})`);
    }
    setStoredSession(payload);
    return payload;
  },

  async getMe(): Promise<AuthUser | null> {
    const session = getStoredSession();
    if (!session?.access_token) return null;
    const response = await fetch(`${API_BASE_URL}/auth/me`, {
      headers: { Authorization: `Bearer ${session.access_token}` },
    });
    if (!response.ok) {
      clearStoredSession();
      return null;
    }
    const payload = await response.json();
    return payload.user as AuthUser;
  },

  async logout(): Promise<void> {
    try {
      await fetch(`${API_BASE_URL}/auth/logout`, {
        method: 'POST',
        headers: authHeaders(),
      });
    } finally {
      clearStoredSession();
    }
  },

  async submitQuery(
    query: string,
    agents: string[],
    options?: { max_rounds?: number; source_tier?: number; graph_hops?: number }
  ): Promise<{ message: string; query_id: string }> {
    const response = await fetch(`${API_BASE_URL}/query?query=${encodeURIComponent(query)}`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify({
        query,
        agents,
        max_rounds: options?.max_rounds ?? 2,
        source_tier: options?.source_tier ?? 2,
        graph_hops: options?.graph_hops ?? 2,
      }),
    });
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `API error: ${response.statusText}`);
    }
    return response.json();
  },

  async fetchHistory(limit = 20, offset = 0): Promise<HistoryRecord[]> {
    const response = await fetch(`${API_BASE_URL}/history?limit=${limit}&offset=${offset}`);
    if (!response.ok) {
      throw new Error(`API error: ${response.statusText}`);
    }
    const data = await response.json();
    return data.history as HistoryRecord[];
  },

  async fetchQueryResult(queryId: string): Promise<QueryResult> {
    const response = await fetch(`${API_BASE_URL}/query/${queryId}`);
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}));
      throw new Error(payload.detail || `Failed to fetch query result: ${response.statusText}`);
    }
    return response.json();
  },

  async fetchGraphSubgraph(query?: string, queryId?: string, scope?: string): Promise<GraphData> {
    const params = new URLSearchParams();
    if (query) params.set('query', query);
    if (queryId) params.set('query_id', queryId);
    if (scope) params.set('scope', scope);
    const qs = params.toString();
    const url = qs ? `${API_BASE_URL}/graph/subgraph?${qs}` : `${API_BASE_URL}/graph/subgraph`;
    const response = await fetch(url);
    if (!response.ok) {
      throw new Error(`Failed to fetch graph data: ${response.statusText}`);
    }
    return response.json();
  },

  async fetchSystemConfig(): Promise<SystemConfig> {
    const response = await fetch(`${API_BASE_URL}/config`);
    if (!response.ok) {
      throw new Error(`Failed to fetch system configuration: ${response.statusText}`);
    }
    return response.json();
  },

  async updateSystemConfig(updates: {
    max_debate_rounds?: number;
    min_source_tier?: number;
    graph_traversal_hops?: number;
  }): Promise<{ status: string; parameters: SystemConfig['parameters'] }> {
    const response = await fetch(`${API_BASE_URL}/config`, {
      method: 'POST',
      headers: authHeaders(),
      body: JSON.stringify(updates),
    });
    if (!response.ok) {
      throw new Error(`Failed to save configuration: ${response.statusText}`);
    }
    return response.json();
  },
};
