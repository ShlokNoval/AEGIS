import { useEffect, useMemo, useState } from "react";
import { useParams, useNavigate, useLocation } from "react-router-dom";
import {
  Shield,
  Brain,
  FileText,
  AlertTriangle,
  Download,
  Printer,
  Network,
  ArrowLeft,
  Layers,
  Target,
  Info,
  X,
  Lock,
  Sparkles,
  TrendingUp,
  Clock,
  Compass,
  ShieldCheck,
  Activity,
  MessageSquare,
  ChevronDown,
  ChevronUp,
  Cpu,
  BarChart3,
  ShieldAlert,
  CheckCircle2,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ConfidenceBadge } from "@/components/ConfidenceBadge";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { api, type QueryResult, type Claim, type SourceCitation, type DebateEntry, type AgentTraceEvent } from "@/services/api";
import { cn } from "@/lib/utils";

const AGENT_COLORS: Record<string, { text: string; bg: string; border: string; label: string }> = {
  recon_agent: { text: "text-blue-400", bg: "bg-blue-500/10", border: "border-blue-500/30", label: "Recon Operative" },
  financial_agent: { text: "text-emerald-400", bg: "bg-emerald-500/10", border: "border-emerald-500/30", label: "Financial Operative" },
  geopolitical_agent: { text: "text-purple-400", bg: "bg-purple-500/10", border: "border-purple-500/30", label: "Geopolitical Operative" },
  devils_advocate: { text: "text-red-400", bg: "bg-red-500/10", border: "border-red-500/30", label: "Devil's Advocate" },
  synthesis_agent: { text: "text-amber-400", bg: "bg-amber-500/10", border: "border-amber-500/30", label: "Synthesis Engine" },
};

const agentStyle = (agentId?: string) =>
  AGENT_COLORS[agentId || ""] || { text: "text-foreground/80", bg: "bg-secondary/30", border: "border-border/40", label: agentId || "Operative" };

function modelBadgeClass(model?: string) {
  if (!model) return "bg-secondary/40 text-muted-foreground border-border/40";
  if (model.includes("3.5") || model.includes("3-flash") || model.includes("pro")) return "bg-purple-500/20 text-purple-300 border-purple-500/40";
  return "bg-blue-500/20 text-blue-300 border-blue-500/40";
}

function severityBadgeClass(sev?: string) {
  const s = (sev || "").toUpperCase();
  if (s === "CRITICAL" || s === "SEVERE") return "bg-red-500/15 text-red-400 border-red-500/35";
  if (s === "HIGH") return "bg-amber-500/15 text-amber-400 border-amber-500/35";
  if (s === "MODERATE" || s === "MEDIUM") return "bg-blue-500/15 text-blue-400 border-blue-500/35";
  return "bg-emerald-500/15 text-emerald-400 border-emerald-500/35";
}

function DebateTranscriptPanel({ transcript }: { transcript: DebateEntry[] }) {
  const [open, setOpen] = useState(true);
  if (!transcript || transcript.length === 0) return null;

  return (
    <Card className="border-border/60 shadow-xl bg-card/60 backdrop-blur-xl overflow-hidden">
      <CardHeader className="border-b border-border/50 pb-4 bg-secondary/20">
        <button onClick={() => setOpen(v => !v)} className="flex items-center justify-between w-full text-left">
          <CardTitle className="flex items-center text-lg text-foreground">
            <MessageSquare className="w-5 h-5 mr-3 text-red-400" />
            Adversarial Debate Transcript
            <Badge variant="outline" className="ml-3 text-[10px] font-mono bg-red-500/10 text-red-400 border-red-500/30">
              {transcript.length} ENTRIES
            </Badge>
          </CardTitle>
          {open ? <ChevronUp className="w-4 h-4 text-muted-foreground shrink-0" /> : <ChevronDown className="w-4 h-4 text-muted-foreground shrink-0" />}
        </button>
      </CardHeader>

      {open && (
        <CardContent className="p-5 space-y-3">
          {transcript.map((entry, i) => {
            if (entry.type === "challenge_target") {
              const targetStyle = agentStyle(entry.target_agent);
              return (
                <div key={i} className="p-3.5 rounded-xl border border-red-500/30 bg-red-500/5 space-y-2">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[10px] font-mono font-bold text-red-400 bg-red-500/10 border border-red-500/30 px-1.5 py-0.5 rounded">
                      ⚔️ ROUND {entry.round} — DA TARGETING
                    </span>
                    <span className={cn("text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border", targetStyle.text, targetStyle.bg, targetStyle.border)}>
                      {entry.target_agent_name || entry.target_agent}
                    </span>
                    {entry.target_confidence !== undefined && (
                      <span className="text-[10px] font-mono text-muted-foreground">
                        Claim confidence: {entry.target_confidence}%
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-red-900/80 dark:text-red-200/90 italic leading-snug">
                    Claim under review: "{entry.target_statement}"
                  </p>
                </div>
              );
            }

            if (entry.type === "challenge_response") {
              return (
                <div key={i} className="ml-4 p-3.5 rounded-xl border border-amber-500/30 bg-amber-500/5 space-y-1.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-[10px] font-mono font-bold text-red-400 bg-red-500/10 border border-red-500/30 px-1.5 py-0.5 rounded">
                      💬 DA COUNTER-ARGUMENT
                    </span>
                    {entry.model && (
                      <span className={cn("text-[10px] font-mono px-1.5 py-0.5 rounded border", modelBadgeClass(entry.model))}>
                        {entry.model}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-amber-900/90 dark:text-amber-200/90 leading-relaxed italic">
                    "{entry.challenge_text}"
                  </p>
                </div>
              );
            }

            if (entry.type === "revision") {
              const revStyle = agentStyle(entry.agent_id);
              return (
                <div key={i} className="ml-4 p-3.5 rounded-xl border border-blue-500/25 bg-blue-500/5 space-y-1.5">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={cn("text-[10px] font-mono font-bold px-1.5 py-0.5 rounded border", revStyle.text, revStyle.bg, revStyle.border)}>
                      {entry.agent_name || entry.agent_id}
                    </span>
                    <span className="text-[10px] font-mono font-bold text-blue-400 bg-blue-500/10 border border-blue-500/30 px-1.5 py-0.5 rounded">
                      ✅ REVISED CLAIM
                    </span>
                    {entry.confidence !== undefined && (
                      <span className="text-[10px] font-mono text-blue-400 font-bold">
                        → Conf {entry.confidence}%
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-foreground/85 leading-snug">{entry.statement}</p>
                </div>
              );
            }

            return null;
          })}
        </CardContent>
      )}
    </Card>
  );
}

function AgentWorkPanel({ events, analysisMode }: { events: AgentTraceEvent[]; analysisMode?: string }) {
  const modeLabel = analysisMode === "gemini" ? "GEMINI LLM" : "RETRIEVAL ONLY";

  return (
    <Card className="border-border/60 bg-card/60 shadow-xl backdrop-blur-xl">
      <CardHeader className="border-b border-border/50 bg-secondary/20 pb-4">
        <CardTitle className="flex items-center justify-between gap-3 text-lg text-foreground">
          <span className="flex items-center gap-3">
            <Activity className="h-5 w-5 text-primary" />
            Agent Work & Evidence Trail
          </span>
          <Badge variant="outline" className="shrink-0 text-[10px] font-mono text-muted-foreground">
            {modeLabel}
          </Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2 p-5">
        {events.length === 0 ? (
          <p className="text-sm text-muted-foreground">No agent event trace was recorded for this session.</p>
        ) : (
          events.map((event, index) => {
            const style = agentStyle(event.agent_id);
            const detail = event.statement || event.challenge_text || event.message || "Agent event recorded.";
            return (
              <div key={`${event.time || "event"}-${index}`} className="rounded-xl border border-border/50 bg-secondary/20 p-3.5">
                <div className="mb-1.5 flex flex-wrap items-center gap-2">
                  <span className="text-[10px] font-mono text-muted-foreground">{event.time || "--:--:--"}</span>
                  <span className={cn("rounded border px-1.5 py-0.5 text-[10px] font-bold", style.text, style.bg, style.border)}>
                    {event.agent_name || event.agent_id || "System"}
                  </span>
                  {event.model && <span className="rounded border border-border/50 px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground">{event.model}</span>}
                  {event.confidence !== undefined && <span className="text-[10px] font-mono font-bold text-emerald-500">CONF {event.confidence}%</span>}
                </div>
                <p className="text-sm leading-relaxed text-foreground/90">{detail}</p>
                {event.sources && event.sources.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {event.sources.map((source, sourceIndex) => (
                      <span key={`${source}-${sourceIndex}`} className="rounded-md border border-border/40 bg-card/70 px-2 py-1 text-[10px] text-muted-foreground">{source}</span>
                    ))}
                  </div>
                )}
              </div>
            );
          })
        )}
      </CardContent>
    </Card>
  );
}

function DAuditCard({ challenges, transcript, daModel }: {
  challenges?: QueryResult["challenges"];
  transcript?: DebateEntry[];
  daModel?: string;
}) {
  const pairs: Array<{ target: DebateEntry; response?: DebateEntry; revision?: DebateEntry }> = [];
  if (transcript && transcript.length > 0) {
    const targets = transcript.filter(e => e.type === "challenge_target");
    targets.forEach(target => {
      const response = transcript.find(e => e.type === "challenge_response" && e.round === target.round);
      const revision = transcript.find(e => e.type === "revision" && e.round === target.round);
      pairs.push({ target, response, revision });
    });
  }

  const hasDynamicData = pairs.length > 0;
  const fallbackChallenges = !hasDynamicData && challenges && challenges.length > 0 ? challenges : null;

  if (!hasDynamicData && !fallbackChallenges) {
    return (
      <Card className="border-red-500/30 bg-card/40 backdrop-blur-xl shadow-lg">
        <CardHeader className="pb-3 border-b border-border/50 bg-red-500/5">
          <CardTitle className="text-sm font-bold uppercase tracking-wider flex items-center text-red-400">
            <AlertTriangle className="w-4 h-4 mr-2 text-red-400" />
            Devil's Advocate Audit
          </CardTitle>
        </CardHeader>
        <CardContent className="p-4 text-xs text-muted-foreground leading-relaxed">
          <p>All claims passed initial verification with no adversarial revisions triggered.</p>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="border-red-500/30 bg-card/40 backdrop-blur-xl shadow-lg">
      <CardHeader className="pb-3 border-b border-border/50 bg-red-500/5">
        <CardTitle className="text-sm font-bold uppercase tracking-wider flex items-center text-red-400">
          <AlertTriangle className="w-4 h-4 mr-2 text-red-400" />
          Devil's Advocate Audit
        </CardTitle>
      </CardHeader>
      <CardContent className="p-4 space-y-4 text-xs">
        <p className="text-muted-foreground leading-relaxed">
          Adversarial verification executed with <span className="text-purple-600 dark:text-purple-400 font-mono">{daModel || "gemini-3.5-flash"}</span>.
        </p>

        {hasDynamicData && pairs.map((pair, i) => {
          const targetStyle = agentStyle(pair.target.target_agent);
          return (
            <div key={i} className="space-y-2">
              <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 space-y-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[10px] font-mono uppercase text-red-400 font-bold">⚔️ Challenge {i + 1}</span>
                  <span className={cn("text-[10px] font-mono px-1.5 py-0.5 rounded border", targetStyle.text, targetStyle.bg, targetStyle.border)}>
                    {pair.target.target_agent_name}
                  </span>
                </div>
                <p className="text-[11px] text-red-900/80 dark:text-red-200/85 italic leading-snug line-clamp-3">
                  "{pair.target.target_statement}"
                </p>
              </div>

              {pair.response && (
                <div className="p-3 rounded-lg bg-amber-500/10 border border-amber-500/20 space-y-1">
                  <div className="text-[10px] font-mono uppercase text-amber-400 font-bold">💬 DA Counter-Argument</div>
                  <p className="text-[11px] text-amber-900/90 dark:text-amber-200/90 italic leading-snug">
                    "{pair.response.challenge_text}"
                  </p>
                </div>
              )}

              {pair.revision && (
                <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/20 space-y-1">
                  <div className="text-[10px] font-mono uppercase text-emerald-400 font-bold">
                    ✅ Agent Revision
                    {pair.revision.confidence !== undefined && (
                      <span className="ml-2 text-blue-600 dark:text-blue-400">→ Conf {pair.revision.confidence}%</span>
                    )}
                  </div>
                  <p className="text-[11px] text-emerald-900/90 dark:text-emerald-200/90 leading-snug line-clamp-3">
                    {pair.revision.statement}
                  </p>
                </div>
              )}
            </div>
          );
        })}

        {fallbackChallenges && fallbackChallenges.map((ch, i) => (
          <div key={i} className="space-y-2">
            <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/20 space-y-1">
              <div className="text-[10px] font-mono uppercase text-red-400 font-bold">Challenge Vector {String(i + 1).padStart(2, "0")}</div>
              <p className="text-[11px] text-red-200/90 leading-snug">{ch.challenge_text || ch.challenge}</p>
            </div>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

export function Results() {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const navigate = useNavigate();

  const [data, setData] = useState<QueryResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedSource, setSelectedSource] = useState<SourceCitation | null>(null);
  const [selectedClaimForSource, setSelectedClaimForSource] = useState<Claim | null>(null);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    setError(null);

    api.fetchQueryResult(id)
      .then(res => setData(res))
      .catch(err => setError(err.message || "Failed to load results."))
      .finally(() => setLoading(false));
  }, [id]);

  const sourceStats = useMemo(() => {
    const buckets: Record<number, { count: number; trustSum: number }> = {
      1: { count: 0, trustSum: 0 },
      2: { count: 0, trustSum: 0 },
      3: { count: 0, trustSum: 0 },
    };
    const claims = data?.claims || [];
    for (const c of claims) {
      for (const s of c.sources || []) {
        const tierNum = typeof s.tier === "number" ? s.tier : parseInt(String(s.tier).replace("Tier ", ""), 10) || 2;
        const clamped = tierNum <= 1 ? 1 : tierNum >= 3 ? 3 : 2;
        buckets[clamped].count += 1;
        buckets[clamped].trustSum += Number(s.trust_score || 0.8);
      }
    }
    return [
      { tier: 1, dot: "bg-emerald-400", label: "Tier 1: Official & Regulatory", badgeClass: "bg-emerald-500/20 text-emerald-400", ...buckets[1] },
      { tier: 2, dot: "bg-blue-400", label: "Tier 2: Major Media & Financials", badgeClass: "bg-blue-500/20 text-blue-400", ...buckets[2] },
      { tier: 3, dot: "bg-amber-400", label: "Tier 3: Open OSINT & Forums", badgeClass: "bg-amber-500/20 text-amber-400", ...buckets[3] },
    ];
  }, [data]);

  const modelRoster = useMemo(() => {
    const map: Record<string, string> = { ...(data?.models_used || data?.briefing?.models_used || {}) };
    const events = data?.agent_events || (data?.briefing as any)?.agent_events || [];
    for (const ev of events) {
      if (ev.agent_id && ev.model && !map[ev.agent_id]) {
        map[ev.agent_id] = ev.model;
      }
    }
    return Object.entries(map).map(([agentId, model]) => ({
      agentId,
      model,
      name: agentStyle(agentId).label,
      textClass: agentStyle(agentId).text,
    }));
  }, [data]);

  const asPct = (v: number | undefined): number | null => {
    if (v === undefined || v === null || Number.isNaN(v)) return null;
    return v <= 1 && v > 0 ? Math.round(v * 100) : Math.round(v);
  };

  const handleExportMarkdown = () => {
    if (!data) return;
    const conf = data.confidence || {};
    const fmt = (v?: number) => {
      const p = asPct(v);
      return p === null ? "N/A" : `${p}%`;
    };
    const m = data.briefing?.market_impact || {};
    const md = `# AEGIS STRATEGIC INTELLIGENCE DOSSIER
OPERATION ID: ${data.query_id}
DATE: ${new Date().toISOString()}
CLASSIFICATION: STRATEGIC / VERIFIED
QUERY: "${data.query_text}"

=======================================================
EXECUTIVE SUMMARY:
${data.briefing?.executive_summary || "No summary generated."}

=======================================================
KEY STRATEGIC FINDINGS:
${(data.briefing?.key_findings || []).map((f, i) => `${i + 1}. ${f}`).join("\n")}

=======================================================
RISK-BASED IMPACT ANALYSIS:
${(data.briefing?.risk_assessment || []).map(r => `- [${r.severity} | Likelihood: ${r.likelihood || "N/A"}] ${r.category}: ${r.analysis}`).join("\n")}

=======================================================
MARKET & BUSINESS IMPACT OUTLOOK:
- Revenue & Margin Outlook: ${m.revenue_and_margin_outlook || "N/A"}
- Competitive Landscape: ${m.competitive_landscape || "N/A"}
- Operational & Workforce Shift: ${m.operational_and_workforce_shift || "N/A"}
- Opportunity Vectors: ${m.opportunity_vectors || "N/A"}

=======================================================
PREDICTIVE OUTCOME SCENARIOS:
${(data.briefing?.scenarios || []).map((s, i) => `[Scenario ${i + 1}] ${s.name} (Probability: ${s.probability}%, Impact: ${s.impact}, Horizon: ${s.timeline})\n  ${s.description}`).join("\n\n")}

=======================================================
STRATEGIC TIMELINE HORIZONS:
T+30 Days:  ${data.briefing?.timeline_horizons?.horizon_30d || "N/A"}
T+90 Days:  ${data.briefing?.timeline_horizons?.horizon_90d || "N/A"}
T+180 Days: ${data.briefing?.timeline_horizons?.horizon_180d || "N/A"}

=======================================================
ACTIONABLE STRATEGIC STEPS:
${(data.briefing?.recommendations || []).map((r, i) => `${i + 1}. ${r}`).join("\n")}
${(data.briefing?.action_roadmap || []).map(a => `- [${a.priority} | ${a.timeframe}] ${a.action}: ${a.rationale}`).join("\n")}

=======================================================
VERIFIED CLAIMS & EVIDENCE:
${(data.claims || []).map((c, i) => `
[Claim ${i + 1}] Confidence: ${Math.round(c.confidence_score <= 1 ? c.confidence_score * 100 : c.confidence_score)}% | Agent: ${c.agent_id}
Statement: "${c.statement}"
Challenged: ${c.challenged ? "YES - " + (c.challenge_note || c.challenge_result || "Audited") : "NO"}
Sources:
${c.sources.map(s => `  - ${s.title} (${s.url || "Internal Dossier"}) (Tier ${typeof s.tier === "string" ? s.tier.replace("Tier ", "") : s.tier}, Trust: ${s.trust_score})\n    "${s.snippet || ""}"`).join("\n")}
`).join("\n")}

=======================================================
CONFIDENCE METRICS:
Global Confidence: ${fmt(conf.global_score ?? conf.overall_score)}
Evidence Richness: ${fmt(conf.evidence_richness)}
Consensus Score: ${fmt(conf.consensus_score)}
Challenge Survival Rate: ${fmt(conf.challenge_survival_rate)}
`;

    const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `AEGIS-DOSSIER-${data.query_id.slice(0, 8)}.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) {
    return (
      <div className="py-32 flex flex-col items-center justify-center">
        <LoadingSpinner size={48} label="Loading Strategic Intelligence Dossier..." />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="py-32 flex flex-col items-center justify-center space-y-4 text-center">
        <AlertTriangle className="w-12 h-12 text-amber-400" />
        <h2 className="text-xl font-bold text-foreground">Unable to Load Dossier</h2>
        <p className="text-muted-foreground text-sm max-w-md">{error || "The session data could not be retrieved."}</p>
        <div className="flex gap-3">
          <Button variant="outline" onClick={() => window.location.reload()} className="text-xs">Retry</Button>
          <Button variant="ghost" onClick={() => navigate("/app")} className="text-xs">
            <ArrowLeft className="w-3.5 h-3.5 mr-1" /> Back to Dashboard
          </Button>
        </div>
      </div>
    );
  }

  const briefing = data.briefing;
  const claims = data.claims || [];
  const confidence = data.confidence || {};

  const formatMetric = (value?: number) => {
    const pct = asPct(value);
    return pct === null ? "N/A" : `${pct}%`;
  };

  const globalScore = asPct(confidence.global_score ?? confidence.overall_score);
  const evidenceRichness = asPct(confidence.evidence_richness);
  const consensusScore = asPct(confidence.consensus_score);
  const survivalRate = asPct(confidence.challenge_survival_rate);

  const debateTranscript = data.debate_transcript || (data.briefing as any)?.debate_transcript || [];
  const agentEvents = data.agent_events || (data.briefing as any)?.agent_events || [];
  const daModel = (data.models_used || data.briefing?.models_used)?.devils_advocate;
  const queryTitle = data.query_text || location.state?.query || "";
  const summaryParagraphs = (briefing?.executive_summary || "").split(/\n\s*\n/).filter(Boolean);

  const risks = briefing?.risk_assessment || [];
  const market = briefing?.market_impact;
  const hasMarketData = Boolean(
    market && (market.revenue_and_margin_outlook || market.competitive_landscape || market.operational_and_workforce_shift || market.opportunity_vectors)
  );
  const horizons = briefing?.timeline_horizons;
  const hasHorizons = Boolean(horizons && (horizons.horizon_30d || horizons.horizon_90d || horizons.horizon_180d));
  const roadmap = briefing?.action_roadmap || [];
  const recs = briefing?.recommendations || [];

  return (
    <div className="max-w-6xl mx-auto space-y-10 pb-20 animate-in fade-in duration-700">
      {/* Banner */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-border/60 pb-5">
        <div className="space-y-2">
          <div className="flex items-center gap-2 flex-wrap font-mono text-xs">
            <span className="bg-red-500/15 text-red-400 border border-red-500/30 px-2.5 py-0.5 rounded font-bold tracking-widest uppercase flex items-center gap-1.5">
              <Lock className="w-3 h-3" />
              INTELLIGENCE BRIEFING // VERIFIED
            </span>
            <Badge variant="outline" className="text-[10px] font-mono text-muted-foreground">
              {data.llm_configured || data.analysis_mode === "gemini" ? "GEMINI LLM ACTIVE" : "RETRIEVAL MODE"}
            </Badge>
            <span className="text-muted-foreground">ID: {id}</span>
          </div>
          <h1 className="text-3xl md:text-4xl font-black tracking-tight text-foreground">
            {briefing?.title || "Executive Intelligence Dossier"}
          </h1>
          <p className="text-sm font-mono text-muted-foreground">OBJECTIVE: "{queryTitle}"</p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <Button variant="outline" size="sm" onClick={handleExportMarkdown} className="text-xs font-mono gap-1.5 bg-card/50 hover:bg-secondary border-border/80">
            <Download className="w-3.5 h-3.5" /> Export Dossier (.md)
          </Button>
          <Button variant="outline" size="sm" onClick={() => window.print()} className="text-xs font-mono gap-1.5 bg-card/50 hover:bg-secondary border-border/80">
            <Printer className="w-3.5 h-3.5" /> Print
          </Button>
          <Button
            size="sm"
            onClick={() => navigate(`/app/graph?queryId=${encodeURIComponent(data.query_id)}&query=${encodeURIComponent(queryTitle)}`)}
            className="text-xs font-mono gap-1.5 bg-primary hover:bg-primary/90 text-primary-foreground font-semibold"
          >
            <Network className="w-3.5 h-3.5" /> Knowledge Graph
          </Button>
        </div>
      </div>

      {/* Confidence Radar */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Card className="bg-card/50 border-border/60 backdrop-blur-xl">
          <CardContent className="p-4 flex items-center justify-between">
            <div className="space-y-0.5">
              <span className="text-[10px] font-mono uppercase text-muted-foreground font-semibold">Global Confidence</span>
              <div className="text-3xl font-black text-primary">{formatMetric(globalScore ?? undefined)}</div>
            </div>
            <div className="h-10 w-10 rounded-full border-2 border-primary/40 flex items-center justify-center bg-primary/10">
              <Shield className="w-5 h-5 text-primary" />
            </div>
          </CardContent>
        </Card>
        <Card className="bg-card/50 border-border/60 backdrop-blur-xl">
          <CardContent className="p-4 flex items-center justify-between">
            <div className="space-y-0.5">
              <span className="text-[10px] font-mono uppercase text-muted-foreground font-semibold">Evidence Richness</span>
              <div className="text-3xl font-black text-emerald-400">{formatMetric(evidenceRichness ?? undefined)}</div>
            </div>
            <div className="h-10 w-10 rounded-full border-2 border-emerald-500/40 flex items-center justify-center bg-emerald-500/10">
              <Layers className="w-5 h-5 text-emerald-400" />
            </div>
          </CardContent>
        </Card>
        <Card className="bg-card/50 border-border/60 backdrop-blur-xl">
          <CardContent className="p-4 flex items-center justify-between">
            <div className="space-y-0.5">
              <span className="text-[10px] font-mono uppercase text-muted-foreground font-semibold">Agent Consensus</span>
              <div className="text-3xl font-black text-purple-400">{formatMetric(consensusScore ?? undefined)}</div>
            </div>
            <div className="h-10 w-10 rounded-full border-2 border-purple-500/40 flex items-center justify-center bg-purple-500/10">
              <Brain className="w-5 h-5 text-purple-400" />
            </div>
          </CardContent>
        </Card>
        <Card className="bg-card/50 border-border/60 backdrop-blur-xl">
          <CardContent className="p-4 flex items-center justify-between">
            <div className="space-y-0.5">
              <span className="text-[10px] font-mono uppercase text-muted-foreground font-semibold">DA Survival Rate</span>
              <div className="text-3xl font-black text-amber-400">{formatMetric(survivalRate ?? undefined)}</div>
            </div>
            <div className="h-10 w-10 rounded-full border-2 border-amber-500/40 flex items-center justify-center bg-amber-500/10">
              <Target className="w-5 h-5 text-amber-400" />
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Main Content + Sidebar */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
        <div className="lg:col-span-2 space-y-6">
          {/* Executive Synthesis */}
          <Card className="border-border/60 shadow-xl bg-card/60 backdrop-blur-xl">
            <CardHeader className="border-b border-border/50 pb-4 bg-secondary/20">
              <CardTitle className="flex items-center text-lg text-foreground">
                <FileText className="w-5 h-5 mr-3 text-primary" />
                Executive Synthesis Briefing
              </CardTitle>
            </CardHeader>
            <CardContent className="p-6 space-y-5 text-foreground/90 leading-relaxed text-sm md:text-base">
              {summaryParagraphs.length > 0 ? (
                summaryParagraphs.map((para, pIdx) => <p key={pIdx}>{para}</p>)
              ) : (
                <p className="text-muted-foreground italic">No executive summary was produced for this briefing.</p>
              )}

              {briefing?.key_findings && briefing.key_findings.length > 0 && (
                <div className="p-4 rounded-xl border border-primary/30 bg-primary/5 space-y-2">
                  <h4 className="font-semibold text-primary text-sm flex items-center gap-2">
                    <Sparkles className="w-4 h-4 text-primary" /> Key Strategic Takeaways
                  </h4>
                  <ul className="space-y-1.5 text-xs md:text-sm text-foreground/90 list-disc list-inside">
                    {briefing.key_findings.map((f, i) => <li key={i}>{f}</li>)}
                  </ul>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Risk-Based Impact Analysis */}
          {risks.length > 0 && (
            <Card className="border-border/60 shadow-xl bg-card/60 backdrop-blur-xl overflow-hidden">
              <CardHeader className="border-b border-border/50 pb-4 bg-secondary/20 flex flex-row items-center justify-between">
                <CardTitle className="flex items-center text-lg text-foreground">
                  <ShieldAlert className="w-5 h-5 mr-3 text-red-400" />
                  Risk-Based Impact Assessment
                </CardTitle>
                <Badge variant="outline" className="font-mono text-[10px] uppercase bg-red-500/10 text-red-400 border-red-500/30">
                  {risks.length} RISK DIMENSIONS
                </Badge>
              </CardHeader>
              <CardContent className="p-6 grid grid-cols-1 md:grid-cols-2 gap-4">
                {risks.map((risk, idx) => (
                  <div key={idx} className="p-4 rounded-xl border border-border/50 bg-secondary/20 space-y-2.5 flex flex-col justify-between">
                    <div className="space-y-2">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <span className="text-xs font-bold text-foreground">{risk.category}</span>
                        <Badge variant="outline" className={cn("text-[10px] font-mono uppercase", severityBadgeClass(risk.severity))}>
                          {risk.severity} RISK
                        </Badge>
                      </div>
                      {risk.impact_driver && (
                        <div className="text-[10px] font-mono text-primary uppercase tracking-wider">
                          DRIVER: {risk.impact_driver}
                        </div>
                      )}
                      <p className="text-xs text-muted-foreground leading-relaxed">{risk.analysis}</p>
                    </div>
                    {risk.likelihood && (
                      <div className="pt-2 border-t border-border/30 flex items-center justify-between text-[10px] font-mono text-muted-foreground">
                        <span>LIKELIHOOD:</span>
                        <span className="font-semibold text-foreground">{risk.likelihood}</span>
                      </div>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {/* Market & Competitive Impact Outlook */}
          {hasMarketData && market && (
            <Card className="border-border/60 shadow-xl bg-card/60 backdrop-blur-xl overflow-hidden">
              <CardHeader className="border-b border-border/50 pb-4 bg-secondary/20 flex flex-row items-center justify-between">
                <CardTitle className="flex items-center text-lg text-foreground">
                  <BarChart3 className="w-5 h-5 mr-3 text-blue-400" />
                  Market, Financial & Organizational Impact
                </CardTitle>
                <Badge variant="outline" className="font-mono text-[10px] uppercase bg-blue-500/10 text-blue-400 border-blue-500/30">
                  MARKET INTELLIGENCE
                </Badge>
              </CardHeader>
              <CardContent className="p-6 grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                {market.revenue_and_margin_outlook && (
                  <div className="p-4 rounded-xl border border-emerald-500/25 bg-emerald-500/5 space-y-1.5">
                    <div className="text-[10px] font-mono font-bold uppercase text-emerald-400">Revenue & Margin Exposure</div>
                    <p className="text-foreground/90 leading-relaxed">{market.revenue_and_margin_outlook}</p>
                  </div>
                )}
                {market.competitive_landscape && (
                  <div className="p-4 rounded-xl border border-purple-500/25 bg-purple-500/5 space-y-1.5">
                    <div className="text-[10px] font-mono font-bold uppercase text-purple-400">Competitive Positioning</div>
                    <p className="text-foreground/90 leading-relaxed">{market.competitive_landscape}</p>
                  </div>
                )}
                {market.operational_and_workforce_shift && (
                  <div className="p-4 rounded-xl border border-amber-500/25 bg-amber-500/5 space-y-1.5">
                    <div className="text-[10px] font-mono font-bold uppercase text-amber-400">Workforce & Delivery Impact</div>
                    <p className="text-foreground/90 leading-relaxed">{market.operational_and_workforce_shift}</p>
                  </div>
                )}
                {market.opportunity_vectors && (
                  <div className="p-4 rounded-xl border border-blue-500/25 bg-blue-500/5 space-y-1.5">
                    <div className="text-[10px] font-mono font-bold uppercase text-blue-400">Strategic Growth Opportunities</div>
                    <p className="text-foreground/90 leading-relaxed">{market.opportunity_vectors}</p>
                  </div>
                )}
              </CardContent>
            </Card>
          )}

          {/* Scenario Matrix, Timeline Horizons, & Future Steps */}
          {(briefing?.scenarios?.length || hasHorizons || roadmap.length || recs.length) ? (
            <Card className="border-border/60 shadow-xl bg-card/60 backdrop-blur-xl overflow-hidden">
              <CardHeader className="border-b border-border/50 pb-4 bg-secondary/20 flex flex-row items-center justify-between">
                <CardTitle className="flex items-center text-lg text-foreground">
                  <TrendingUp className="w-5 h-5 mr-3 text-emerald-400" />
                  Outcome Scenarios & Future Action Roadmap
                </CardTitle>
                <Badge variant="outline" className="font-mono text-[10px] uppercase bg-emerald-500/10 text-emerald-400 border-emerald-500/30">
                  FORECAST & NEXT STEPS
                </Badge>
              </CardHeader>
              <CardContent className="p-6 space-y-6">
                {briefing?.scenarios && briefing.scenarios.length > 0 && (
                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    {briefing.scenarios.map((sc, scIdx) => {
                      const isHighProb = sc.probability >= 50;
                      const isCrit = sc.impact === "CRITICAL" || sc.impact === "SEVERE";
                      return (
                        <div
                          key={scIdx}
                          className={cn(
                            "p-4 rounded-xl border flex flex-col justify-between space-y-3",
                            isHighProb ? "bg-emerald-500/5 border-emerald-500/30 ring-1 ring-emerald-500/20" :
                            isCrit ? "bg-red-500/5 border-red-500/30" :
                            "bg-secondary/20 border-border/40"
                          )}
                        >
                          <div className="space-y-2">
                            <div className="flex items-center justify-between gap-2">
                              <span className={cn("text-2xl font-black font-mono", isHighProb ? "text-emerald-400" : isCrit ? "text-red-400" : "text-blue-400")}>
                                {sc.probability}%
                              </span>
                              <div className="flex items-center gap-1.5">
                                <Badge variant="outline" className={cn("text-[9px] font-mono uppercase px-1.5 py-0.5", severityBadgeClass(sc.impact))}>
                                  {sc.impact}
                                </Badge>
                                <span className="text-[10px] font-mono text-muted-foreground flex items-center gap-0.5">
                                  <Clock className="w-2.5 h-2.5" /> {sc.timeline}
                                </span>
                              </div>
                            </div>
                            <h5 className="text-xs font-bold text-foreground leading-tight">{sc.name}</h5>
                            <p className="text-[11px] text-muted-foreground leading-relaxed">{sc.description}</p>
                          </div>
                          <div className="pt-2 border-t border-border/30 flex items-center justify-between text-[10px] font-mono text-muted-foreground">
                            <span>CONFIDENCE WEIGHT:</span>
                            <span className="font-semibold text-foreground">{sc.probability >= 50 ? "PRIMARY TRAJECTORY" : "ALTERNATIVE PATH"}</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {hasHorizons && horizons && (
                  <div className="p-4 rounded-xl border border-border/50 bg-secondary/15 space-y-3">
                    <div className="flex items-center justify-between text-xs font-mono">
                      <span className="text-foreground font-semibold flex items-center gap-2">
                        <Compass className="w-3.5 h-3.5 text-primary" /> Operational Transition Timeline
                      </span>
                      <span className="text-muted-foreground text-[10px]">T+0 TO T+180 DAYS</span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                      {[
                        { label: "T+30 DAYS: IMMEDIATE PHASE", color: "text-primary", value: horizons.horizon_30d },
                        { label: "T+90 DAYS: TRANSITION", color: "text-amber-400", value: horizons.horizon_90d },
                        { label: "T+180 DAYS: EQUILIBRIUM", color: "text-emerald-400", value: horizons.horizon_180d },
                      ].filter(item => item.value).map(({ label, color, value }) => (
                        <div key={label} className="p-3 rounded-lg bg-card/60 border border-border/40 space-y-1">
                          <div className={cn("text-[10px] font-mono font-bold flex items-center gap-1", color)}>
                            <Activity className="w-3 h-3" /> {label}
                          </div>
                          <p className="text-muted-foreground text-[11px] leading-snug">{value}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Actionable Next Steps Roadmap */}
                {(roadmap.length > 0 || recs.length > 0) && (
                  <div className="space-y-3 pt-1">
                    <span className="text-xs font-mono font-semibold text-foreground uppercase tracking-wider flex items-center gap-1.5">
                      <ShieldCheck className="w-4 h-4 text-emerald-400" /> Recommended Next Steps (What To Do Next)
                    </span>

                    {roadmap.length > 0 && (
                      <div className="space-y-2.5">
                        {roadmap.map((step, sIdx) => (
                          <div key={sIdx} className="p-3.5 rounded-xl bg-secondary/30 border border-border/40 flex flex-col sm:flex-row sm:items-start justify-between gap-2">
                            <div className="space-y-1">
                              <div className="flex items-center gap-2 flex-wrap">
                                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                                <span className="font-bold text-xs text-foreground">{step.action}</span>
                              </div>
                              <p className="text-xs text-muted-foreground leading-relaxed pl-5">{step.rationale}</p>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0 pl-5 sm:pl-0">
                              <Badge variant="outline" className="text-[10px] font-mono bg-primary/10 text-primary border-primary/30">
                                {step.priority}
                              </Badge>
                              <Badge variant="outline" className="text-[10px] font-mono text-muted-foreground">
                                {step.timeframe}
                              </Badge>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}

                    {recs.length > 0 && (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
                        {recs.map((rec, rIdx) => (
                          <div key={rIdx} className="p-3 rounded-lg bg-secondary/20 border border-border/30 text-foreground/85 text-xs flex items-start gap-2">
                            <span className="font-mono font-bold text-primary shrink-0">0{rIdx + 1}.</span>
                            <span>{rec}</span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </CardContent>
            </Card>
          ) : null}

          {/* Verified Claims */}
          <div className="space-y-4 pt-2">
            <div className="flex items-center justify-between">
              <h2 className="text-xl font-bold tracking-tight text-foreground flex items-center gap-2">
                <Shield className="w-5 h-5 text-primary" />
                Verified Intelligence Claims ({claims.length})
              </h2>
              <span className="text-xs font-mono text-muted-foreground">CLICK SOURCE TO INSPECT EXCERPT</span>
            </div>

            <div className="space-y-3">
              {claims.map(claim => {
                const style = agentStyle(claim.agent_id);
                return (
                  <Card key={claim.id} className="border-border/60 bg-card/40 hover:bg-card/70 transition-all backdrop-blur-sm">
                    <CardContent className="p-5 space-y-3">
                      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
                        <div className="space-y-2 flex-1">
                          <div className="flex items-center gap-2 flex-wrap">
                            <Badge variant="secondary" className={cn("text-[10px] font-mono uppercase border", style.text, style.bg, style.border)}>
                              {claim.agent_id.replace("_agent", "")} Operative
                            </Badge>
                            {claim.challenged && (
                              <Badge variant="outline" className="text-[10px] font-mono border-red-500/50 text-red-400 bg-red-500/10 flex items-center gap-1">
                                <AlertTriangle className="w-3 h-3" /> {claim.revised ? "DA Challenged & Revised" : "DA Audited"}
                              </Badge>
                            )}
                          </div>
                          <p className="font-medium text-sm md:text-base text-foreground leading-snug">{claim.statement}</p>
                          {(claim.challenge_note || claim.challenge_result) && (
                            <div className="p-2.5 rounded-md bg-amber-500/10 border border-amber-500/20 text-amber-800 dark:text-amber-300 text-xs font-mono">
                              <span className="font-bold">Devil's Advocate Audit: </span>
                              {claim.challenge_note || claim.challenge_result}
                            </div>
                          )}
                        </div>
                        <div className="shrink-0 self-start sm:self-auto">
                          <ConfidenceBadge score={Math.round(claim.confidence_score <= 1 ? claim.confidence_score * 100 : claim.confidence_score)} />
                        </div>
                      </div>

                      <div className="pt-2 border-t border-border/30 flex flex-wrap items-center gap-2">
                        <span className="text-[10px] font-mono text-muted-foreground uppercase">Backing Evidence:</span>
                        {claim.sources.map((s, sIdx) => (
                          <button
                            key={sIdx}
                            onClick={() => {
                              setSelectedSource(s);
                              setSelectedClaimForSource(claim);
                            }}
                            className="text-xs bg-secondary/60 hover:bg-secondary border border-border/50 text-foreground/80 hover:text-primary px-2.5 py-1 rounded-md transition-colors flex items-center gap-1.5 cursor-pointer font-mono"
                          >
                            <span className={`w-1.5 h-1.5 rounded-full ${(typeof s.tier === "number" ? s.tier : parseInt(String(s.tier).replace("Tier ", ""), 10)) === 1 ? "bg-emerald-400" : "bg-blue-400"}`} />
                            <span className="truncate max-w-[200px]">{s.title}</span>
                            <Info className="w-3 h-3 text-muted-foreground shrink-0" />
                          </button>
                        ))}
                      </div>
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right Sidebar */}
        <div className="space-y-6">
          <DAuditCard challenges={data.challenges} transcript={debateTranscript} daModel={daModel} />

          {modelRoster.length > 0 && (
            <Card className="border-border/60 bg-card/40 backdrop-blur-xl">
              <CardHeader className="pb-3 border-b border-border/50">
                <CardTitle className="text-sm font-bold uppercase tracking-wider text-foreground flex items-center gap-2">
                  <Cpu className="w-4 h-4 text-primary" /> Active Model Roster
                </CardTitle>
              </CardHeader>
              <CardContent className="p-4 space-y-2 text-xs">
                {modelRoster.map(a => (
                  <div key={a.agentId} className="flex items-center justify-between p-2 rounded-lg bg-secondary/20">
                    <span className={cn("font-mono text-[11px] font-bold", a.textClass)}>{a.name}</span>
                    <span className={cn("text-[10px] font-mono px-1.5 py-0.5 rounded border", modelBadgeClass(a.model))}>
                      {a.model}
                    </span>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          <Card className="border-border/60 bg-card/40 backdrop-blur-xl">
            <CardHeader className="pb-3 border-b border-border/50">
              <CardTitle className="text-sm font-bold uppercase tracking-wider text-foreground">
                Source Credibility Breakdown
              </CardTitle>
            </CardHeader>
            <CardContent className="p-4 space-y-3 text-xs">
              {sourceStats.map(t => {
                const avgTrust = t.count > 0 ? (t.trustSum / t.count).toFixed(2) : "—";
                return (
                  <div key={t.label} className="flex items-center justify-between p-2 rounded-lg bg-secondary/30">
                    <div className="flex items-center gap-2">
                      <span className={cn("w-2 h-2 rounded-full", t.dot)} />
                      <span className="font-semibold text-foreground">{t.label}</span>
                    </div>
                    <Badge className={cn("font-mono text-[10px]", t.badgeClass)}>
                      {t.count} · AVG {avgTrust}
                    </Badge>
                  </div>
                );
              })}
            </CardContent>
          </Card>

          <Button onClick={() => navigate("/app")} variant="outline" className="w-full text-xs font-mono gap-2 border-border/80">
            <ArrowLeft className="w-3.5 h-3.5" /> Launch Another Mission
          </Button>
        </div>
      </div>

      <AgentWorkPanel events={agentEvents} analysisMode={data.analysis_mode} />

      {debateTranscript.length > 0 && <DebateTranscriptPanel transcript={debateTranscript} />}

      {selectedSource && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-background/80 backdrop-blur-md animate-in fade-in duration-200">
          <Card className="max-w-xl w-full border-border/80 bg-card/95 shadow-2xl overflow-hidden ring-1 ring-white/10">
            <CardHeader className="border-b border-border/60 py-4 px-6 flex flex-row items-center justify-between">
              <CardTitle className="text-sm font-mono flex items-center gap-2 text-primary uppercase">
                <Info className="w-4 h-4 text-primary" /> Evidence Citation Inspector
              </CardTitle>
              <button onClick={() => setSelectedSource(null)} className="text-muted-foreground hover:text-foreground p-1 rounded-md">
                <X className="w-4 h-4" />
              </button>
            </CardHeader>
            <CardContent className="p-6 space-y-4 text-xs font-mono">
              <div className="space-y-1">
                <span className="text-[10px] text-muted-foreground uppercase">Document / Source Title:</span>
                <h3 className="text-base font-bold text-foreground">{selectedSource.title}</h3>
                {selectedSource.url && (
                  <a href={selectedSource.url} target="_blank" rel="noreferrer" className="text-[11px] text-primary hover:underline break-all block">
                    {selectedSource.url}
                  </a>
                )}
              </div>
              <div className="grid grid-cols-2 gap-3 py-2 border-y border-border/40">
                <div>
                  <span className="text-[10px] text-muted-foreground uppercase">Source Credibility Tier:</span>
                  <div className="text-sm font-bold text-emerald-400">
                    {(() => {
                      const t = typeof selectedSource.tier === "number" ? selectedSource.tier : parseInt(String(selectedSource.tier).replace("Tier ", ""), 10) || 2;
                      return `Tier ${t} (${t === 1 ? "Official / Regulatory" : t === 2 ? "Major Media / Market" : "Open OSINT"})`;
                    })()}
                  </div>
                </div>
                <div>
                  <span className="text-[10px] text-muted-foreground uppercase">Quantified Trust Score:</span>
                  <div className="text-sm font-bold text-primary">
                    {Math.round(selectedSource.trust_score * 100)}% ({selectedSource.trust_score})
                  </div>
                </div>
              </div>
              <div className="space-y-1.5">
                <span className="text-[10px] text-muted-foreground uppercase">Backing Snippet / Excerpt:</span>
                <div className="p-3.5 rounded-lg bg-secondary/40 border border-border/50 text-foreground/90 font-sans text-xs leading-relaxed italic">
                  "{selectedSource.snippet || "No excerpt available."}"
                </div>
              </div>
              {selectedClaimForSource && (
                <div className="space-y-1 text-[11px] text-muted-foreground font-sans">
                  <span className="font-mono text-[10px] text-primary uppercase block">Supports Claim:</span>
                  "{selectedClaimForSource.statement}"
                </div>
              )}
              <div className="pt-2 flex justify-end">
                <Button size="sm" onClick={() => setSelectedSource(null)} className="text-xs">Close Inspector</Button>
              </div>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
