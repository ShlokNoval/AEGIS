import { useEffect, useState } from "react";
import { Cpu, Database, Save, Check, AlertCircle } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { api, type SystemConfig } from "@/services/api";

export function AgentConfig() {
  const [config, setConfig] = useState<SystemConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [saving, setSaving] = useState(false);

  const [maxRounds, setMaxRounds] = useState(2);
  const [sourceTier, setSourceTier] = useState(2);
  const [graphHops, setGraphHops] = useState(2);

  useEffect(() => {
    setLoading(true);
    api.fetchSystemConfig()
      .then((cfg) => {
        setConfig(cfg);
        setMaxRounds(cfg.parameters.max_debate_rounds ?? 2);
        setSourceTier(cfg.parameters.min_source_tier ?? 2);
        setGraphHops(cfg.parameters.graph_traversal_hops ?? 2);
      })
      .catch((err) => setError(err?.message || "Failed to load live system configuration."))
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async () => {
    setSaving(true);
    setError(null);
    try {
      await api.updateSystemConfig({
        max_debate_rounds: maxRounds,
        min_source_tier: sourceTier,
        graph_traversal_hops: graphHops,
      });
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (err: any) {
      setError(err?.message || "Failed to persist configuration.");
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="py-32 flex justify-center">
        <LoadingSpinner size={48} label="Reading Live Swarm Configuration..." />
      </div>
    );
  }

  const models = config?.models || {};
  const status = config?.status || {};

  return (
    <div className="max-w-5xl mx-auto space-y-8 pb-20 animate-in fade-in duration-700">
      <div className="border-b border-border/60 pb-4 space-y-1">
        <Badge variant="outline" className="bg-primary/10 text-primary border-primary/30 font-mono text-xs mb-1">
          OPERATIONAL CONFIGURATION
        </Badge>
        <h1 className="text-3xl font-bold tracking-tight text-foreground">
          Swarm Parameters & Knowledge Base Telemetry
        </h1>
        <p className="text-xs text-muted-foreground font-mono">
          Live Gemini model routing, persistent vector/graph store counts, and adversarial loop settings.
        </p>
      </div>

      {error && (
        <div className="flex items-center gap-2 rounded-lg border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-400">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Live Model Routing Matrix */}
        <Card className="border-border/60 bg-card/60 backdrop-blur-xl shadow-lg">
          <CardHeader className="pb-3 border-b border-border/50 bg-secondary/20">
            <CardTitle className="text-sm font-mono uppercase text-foreground flex items-center gap-2">
              <Cpu className="w-4 h-4 text-primary" />
              Live LLM Model Routing Matrix
            </CardTitle>
          </CardHeader>

          <CardContent className="p-5 space-y-3 font-mono text-xs">
            {[
              { name: "Reconnaissance Operative", role: "DuckDuckGo OSINT + ChromaDB RAG", key: "recon", badge: "bg-blue-500/20 text-blue-400 border-blue-500/30" },
              { name: "Financial Operative", role: "Yahoo Finance live market telemetry", key: "financial", badge: "bg-emerald-500/20 text-emerald-400 border-emerald-500/30" },
              { name: "Geopolitical Operative", role: "Policy intelligence + entity graph", key: "geopolitical", badge: "bg-purple-500/20 text-purple-400 border-purple-500/30" },
              { name: "Devil's Advocate Agent", role: "Counter-evidence adversarial audit", key: "devils_advocate", badge: "bg-amber-500/20 text-amber-400 border-amber-500/30" },
              { name: "Synthesis Engine", role: "Strategic dossier & predictive outlook", key: "synthesis", badge: "bg-amber-500/20 text-amber-400 border-amber-500/30" },
            ].map(item => (
              <div key={item.key} className="flex items-center justify-between p-3 rounded-lg bg-secondary/30 border border-border/40">
                <div>
                  <div className="font-semibold text-foreground">{item.name}</div>
                  <div className="text-[10px] text-muted-foreground">{item.role}</div>
                </div>
                <Badge className={item.badge}>{models[item.key] || "unconfigured"}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>

        {/* Live Persistence Telemetry & Parameter Controls */}
        <Card className="border-border/60 bg-card/60 backdrop-blur-xl shadow-lg">
          <CardHeader className="pb-3 border-b border-border/50 bg-secondary/20">
            <CardTitle className="text-sm font-mono uppercase text-foreground flex items-center gap-2">
              <Database className="w-4 h-4 text-emerald-400" />
              Live Infrastructure Telemetry
            </CardTitle>
          </CardHeader>

          <CardContent className="p-5 space-y-4 text-xs font-mono">
            <div className="space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Vector Store:</span>
                <span className="text-emerald-400 font-bold text-right">
                  {status.vector_store || `${status.vector_chunks ?? 0} Chunks`}
                </span>
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Knowledge Graph:</span>
                <span className="text-primary font-bold text-right">
                  {status.knowledge_graph || `${status.graph_entities ?? 0} Entities`}
                </span>
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Application DB:</span>
                <span className="text-purple-400 font-bold text-right">
                  {status.database || "SQLite Persistent"}
                </span>
              </div>

              <div className="flex items-center justify-between gap-2">
                <span className="text-muted-foreground">Gemini LLM API:</span>
                <span className={status.llm === "active" ? "text-emerald-400 font-bold" : "text-red-400 font-bold"}>
                  {status.llm === "active" ? "ACTIVE" : "UNCONFIGURED"}
                </span>
              </div>
            </div>

            <div className="pt-3 border-t border-border/40 space-y-3">
              <span className="text-[10px] uppercase text-muted-foreground font-bold">Persisted Default Parameters</span>

              <div className="space-y-1.5">
                <label className="text-foreground text-[11px]">Maximum Debate Loop Iterations</label>
                <select
                  value={maxRounds}
                  onChange={(e) => setMaxRounds(Number(e.target.value))}
                  className="w-full bg-secondary/50 border border-border/60 rounded px-3 py-1.5 text-foreground font-mono"
                >
                  <option value={1}>1 Round (Fast execution)</option>
                  <option value={2}>2 Rounds (Standard adversarial verification)</option>
                  <option value={3}>3 Rounds (Maximum scrutiny)</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-foreground text-[11px]">Default Source Credibility Filter</label>
                <select
                  value={sourceTier}
                  onChange={(e) => setSourceTier(Number(e.target.value))}
                  className="w-full bg-secondary/50 border border-border/60 rounded px-3 py-1.5 text-foreground font-mono"
                >
                  <option value={1}>Tier 1 Strict (Government & Statutory)</option>
                  <option value={2}>Tier 1 & Tier 2 (Recommended)</option>
                  <option value={3}>All Available Tiers</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-foreground text-[11px]">Knowledge Graph Traversal Depth</label>
                <select
                  value={graphHops}
                  onChange={(e) => setGraphHops(Number(e.target.value))}
                  className="w-full bg-secondary/50 border border-border/60 rounded px-3 py-1.5 text-foreground font-mono"
                >
                  <option value={1}>1-Hop Direct Relations</option>
                  <option value={2}>2-Hop Transitive Expansion</option>
                </select>
              </div>
            </div>

            <div className="pt-2">
              <Button
                onClick={handleSave}
                disabled={saving}
                className="w-full text-xs font-mono gap-1.5 bg-primary hover:bg-primary/90 text-primary-foreground font-semibold"
              >
                {saved ? (
                  <>
                    <Check className="w-3.5 h-3.5 text-emerald-400" />
                    Parameters Saved to Database
                  </>
                ) : (
                  <>
                    <Save className="w-3.5 h-3.5" />
                    {saving ? "Saving..." : "Save Configuration"}
                  </>
                )}
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
