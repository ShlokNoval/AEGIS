import { useEffect, useState, useMemo, useCallback } from "react";
import { useSearchParams } from "react-router-dom";
import { Network, Search, Info, RefreshCw, AlertCircle, ZoomIn, ZoomOut, RotateCcw, ArrowRight, Layers } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LoadingSpinner } from "@/components/LoadingSpinner";
import { api, type GraphNode, type GraphLink, type GraphData } from "@/services/api";

const NODE_COLORS: Record<string, { bg: string; border: string; accent: string; badge: string; label: string }> = {
  Organization: { bg: "#0f172a", border: "#3b82f6", accent: "#60a5fa", badge: "bg-blue-500/20 text-blue-300 border-blue-500/40", label: "Organization / Target" },
  Target:       { bg: "#0f172a", border: "#3b82f6", accent: "#60a5fa", badge: "bg-blue-500/20 text-blue-300 border-blue-500/40", label: "Target Actor" },
  Technology:   { bg: "#1e1035", border: "#a855f7", accent: "#c084fc", badge: "bg-purple-500/20 text-purple-300 border-purple-500/40", label: "Technology / Catalyst" },
  Market:       { bg: "#052e23", border: "#10b981", accent: "#34d399", badge: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40", label: "Market / Financial" },
  Risk:         { bg: "#2b0d0d", border: "#ef4444", accent: "#f87171", badge: "bg-red-500/20 text-red-300 border-red-500/40", label: "Risk / Exposure" },
  Chokepoint:   { bg: "#2b0d0d", border: "#ef4444", accent: "#f87171", badge: "bg-red-500/20 text-red-300 border-red-500/40", label: "Chokepoint / Risk" },
  Policy:       { bg: "#2e1f05", border: "#f59e0b", accent: "#fbbf24", badge: "bg-amber-500/20 text-amber-300 border-amber-500/40", label: "Policy / Regulation" },
  Action:       { bg: "#062b33", border: "#06b6d4", accent: "#22d3ee", badge: "bg-cyan-500/20 text-cyan-300 border-cyan-500/40", label: "Strategic Action" },
  Government:   { bg: "#052e23", border: "#14b8a6", accent: "#2dd4bf", badge: "bg-teal-500/20 text-teal-300 border-teal-500/40", label: "Government Authority" },
  Country:      { bg: "#052e23", border: "#14b8a6", accent: "#2dd4bf", badge: "bg-teal-500/20 text-teal-300 border-teal-500/40", label: "Region / Jurisdiction" },
  Person:       { bg: "#172554", border: "#6366f1", accent: "#818cf8", badge: "bg-indigo-500/20 text-indigo-300 border-indigo-500/40", label: "Key Stakeholder" },
  Default:      { bg: "#111827", border: "#6b7280", accent: "#9ca3af", badge: "bg-gray-500/20 text-gray-300 border-gray-500/40", label: "Entity" },
};

const CANVAS_W = 960;
const CANVAS_H = 560;
const CARD_W = 164;
const CARD_H = 52;

/**
 * Deterministic 2D force-directed physics layout preventing card overlaps
 * while grouping causally linked entities smoothly across the SVG viewport.
 */
function computeForceLayout(nodes: GraphNode[], links: GraphLink[]): Record<string, { x: number; y: number }> {
  const pos: Record<string, { x: number; y: number; vx: number; vy: number }> = {};
  const count = Math.max(nodes.length, 1);

  nodes.forEach((n, i) => {
    const angle = (i / count) * Math.PI * 2;
    const rx = 280;
    const ry = 170;
    pos[n.id] = {
      x: CANVAS_W / 2 + Math.cos(angle) * rx,
      y: CANVAS_H / 2 + Math.sin(angle) * ry,
      vx: 0,
      vy: 0,
    };
  });

  for (let iter = 0; iter < 160; iter++) {
    // 1. Repulsion between every pair of cards (elliptical repulsion scaled for wide rectangular cards)
    for (let i = 0; i < nodes.length; i++) {
      for (let j = i + 1; j < nodes.length; j++) {
        const a = pos[nodes[i].id];
        const b = pos[nodes[j].id];
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        if (Math.abs(dx) < 1 && Math.abs(dy) < 1) {
          dx = (i % 2 === 0 ? 1 : -1) * 2;
          dy = (j % 2 === 0 ? 1 : -1) * 2;
        }
        // Account for card aspect ratio (~3:1) so cards never touch horizontally or vertically
        const sx = dx / 1.85;
        const distSq = Math.max(sx * sx + dy * dy, 900);
        const force = 28000 / distSq;
        const dist = Math.sqrt(distSq);
        const fx = (sx / dist) * force * 1.4;
        const fy = (dy / dist) * force;
        a.vx += fx;
        a.vy += fy;
        b.vx -= fx;
        b.vy -= fy;
      }
    }

    // 2. Spring attraction along edges
    for (const link of links) {
      const a = pos[link.source];
      const b = pos[link.target];
      if (!a || !b) continue;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
      const targetLen = 225;
      const k = 0.035;
      const pull = (dist - targetLen) * k;
      const fx = (dx / dist) * pull;
      const fy = (dy / dist) * pull;
      a.vx += fx;
      a.vy += fy;
      b.vx -= fx;
      b.vy -= fy;
    }

    // 3. Gentle center gravity + damping + canvas boundary clamping
    for (const n of nodes) {
      const p = pos[n.id];
      p.vx += (CANVAS_W / 2 - p.x) * 0.014;
      p.vy += (CANVAS_H / 2 - p.y) * 0.018;
      p.vx *= 0.72;
      p.vy *= 0.72;
      p.x = Math.max(CARD_W / 2 + 24, Math.min(CANVAS_W - CARD_W / 2 - 24, p.x + p.vx));
      p.y = Math.max(CARD_H / 2 + 24, Math.min(CANVAS_H - CARD_H / 2 - 24, p.y + p.vy));
    }
  }

  const out: Record<string, { x: number; y: number }> = {};
  for (const n of nodes) {
    out[n.id] = { x: pos[n.id].x, y: pos[n.id].y };
  }
  return out;
}

export function KnowledgeGraph() {
  const [searchParams, setSearchParams] = useSearchParams();
  const urlQueryId = searchParams.get("queryId") || undefined;
  const urlQuery = searchParams.get("query") || undefined;
  const urlScope = searchParams.get("scope") || undefined;

  const [graphData, setGraphData] = useState<GraphData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedType, setSelectedType] = useState<string>("ALL");
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [zoom, setZoom] = useState(1);

  const fetchGraph = useCallback((q?: string, qid?: string, scope?: string) => {
    setLoading(true);
    setError(null);
    api.fetchGraphSubgraph(q, qid, scope)
      .then((data) => {
        setGraphData(data);
        setSelectedType("ALL");
        setSelectedNode(data.nodes.length > 0 ? data.nodes[0] : null);
      })
      .catch((err) => {
        setError(err?.message || "Failed to load Knowledge Graph from backend.");
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    fetchGraph(urlQuery, urlQueryId, urlScope);
  }, [fetchGraph, urlQuery, urlQueryId, urlScope]);

  const nodes = useMemo(() => graphData?.nodes || [], [graphData]);
  const links = useMemo(() => graphData?.links || [], [graphData]);
  const sessions = graphData?.sessions || [];
  const activeQueryId = graphData?.active_query_id;
  const activeQueryText = graphData?.active_query_text;

  const availableTypes = useMemo(() => {
    const set = new Set<string>();
    nodes.forEach(n => { if (n.type) set.add(n.type); });
    return ["ALL", ...Array.from(set)];
  }, [nodes]);

  const filteredNodes = useMemo(() => {
    return nodes.filter((n) => {
      const matchesSearch = !searchQuery || n.name.toLowerCase().includes(searchQuery.toLowerCase()) || n.id.toLowerCase().includes(searchQuery.toLowerCase());
      const matchesType = selectedType === "ALL" || n.type === selectedType;
      return matchesSearch && matchesType;
    });
  }, [nodes, searchQuery, selectedType]);

  const filteredNodeIds = useMemo(() => new Set(filteredNodes.map(n => n.id)), [filteredNodes]);

  const nodePositions = useMemo(() => computeForceLayout(nodes, links), [nodes, links]);

  const nodeMap = useMemo(() => {
    const map: Record<string, GraphNode> = {};
    for (const n of nodes) map[n.id] = n;
    return map;
  }, [nodes]);

  const connectedLinks = useMemo(() => {
    if (!selectedNode) return [];
    return links.filter((l) => l.source === selectedNode.id || l.target === selectedNode.id);
  }, [selectedNode, links]);

  const handleSelectSession = (val: string) => {
    if (val === "CORPUS") {
      setSearchParams({ scope: "corpus" });
    } else {
      const sess = sessions.find(s => s.id === val);
      setSearchParams({
        queryId: val,
        ...(sess?.query_text ? { query: sess.query_text } : {}),
      });
    }
  };

  if (loading) {
    return (
      <div className="py-32 flex justify-center">
        <LoadingSpinner size={48} label="Building Entity Interconnection Graph..." />
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-6 pb-20 animate-in fade-in duration-700">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 border-b border-border/60 pb-4">
        <div className="space-y-1">
          <div className="flex items-center gap-2 flex-wrap">
            <Badge variant="outline" className="bg-primary/10 text-primary border-primary/30 font-mono text-xs">
              CAUSAL ENTITY GRAPH
            </Badge>
            <span className="text-xs font-mono text-emerald-400">
              ENGINE: {graphData?.source === "neo4j_live" ? "NEO4J BOLT LIVE" : "AEGIS PERSISTENT GRAPHRAG"}
            </span>
          </div>
          <h1 className="text-3xl font-bold tracking-tight text-foreground">
            Entity Interconnection & Impact Graph
          </h1>
          <p className="text-xs text-muted-foreground font-mono">
            {urlScope === "corpus"
              ? "Viewing cross-document entities across ingested intelligence dossiers."
              : activeQueryText
              ? `Active Mission Graph: "${activeQueryText}" — showing how target actors, catalysts, market drivers, risks, and actions connect.`
              : "Visualizing extracted entity relationships across AEGIS missions and dossiers."}
          </p>
        </div>

        {/* Mission / Corpus Switcher */}
        <div className="flex items-center gap-2 flex-wrap">
          {sessions.length > 0 && (
            <select
              value={urlScope === "corpus" ? "CORPUS" : (activeQueryId || "CORPUS")}
              onChange={(e) => handleSelectSession(e.target.value)}
              className="max-w-xs bg-secondary/70 border border-border/70 rounded-lg px-3 py-2 text-xs font-mono text-foreground"
              aria-label="Select Knowledge Graph View"
            >
              {sessions.map((s) => (
                <option key={s.id} value={s.id}>
                  Mission: {s.query_text.length > 48 ? s.query_text.slice(0, 48) + "…" : s.query_text} ({s.node_count} nodes)
                </option>
              ))}
              <option value="CORPUS">Corpus Overview (Ingested Dossiers)</option>
            </select>
          )}
          <Badge className="font-mono text-xs bg-secondary/80 text-foreground border-border/80 py-1.5">
            {nodes.length} Entities · {links.length} Links
          </Badge>
        </div>
      </div>

      {error && (
        <Card className="border-red-500/40 bg-red-500/10">
          <CardContent className="p-4 flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-sm text-red-400">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
            <Button size="sm" variant="outline" onClick={() => fetchGraph(urlQuery, urlQueryId, urlScope)} className="gap-1.5 text-xs">
              <RefreshCw className="w-3.5 h-3.5" /> Retry
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Filter & Legend Toolbar */}
      <div className="space-y-3 bg-card/40 p-3.5 rounded-xl border border-border/50 backdrop-blur-sm">
        <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
          <div className="relative w-full sm:w-72">
            <Search className="w-4 h-4 absolute left-3 top-2.5 text-muted-foreground" />
            <Input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search entities in graph..."
              className="pl-9 h-9 text-xs bg-background/60 border-border/60 font-mono"
            />
          </div>

          <div className="flex items-center gap-1.5 flex-wrap w-full sm:w-auto">
            {availableTypes.map((type) => (
              <button
                key={type}
                onClick={() => setSelectedType(type)}
                className={`px-2.5 py-1 rounded-md text-[10px] font-mono uppercase tracking-wider transition-colors ${
                  selectedType === type
                    ? "bg-primary text-primary-foreground font-bold"
                    : "bg-secondary/50 text-muted-foreground hover:text-foreground"
                }`}
              >
                {type}
              </button>
            ))}
          </div>
        </div>

        {/* Visual Color Key */}
        <div className="flex items-center gap-3 flex-wrap pt-2 border-t border-border/30 text-[10px] font-mono text-muted-foreground">
          <span className="uppercase font-bold text-foreground/70">Legend:</span>
          {["Organization", "Technology", "Market", "Risk", "Policy", "Action", "Country"].map(t => {
            const c = NODE_COLORS[t];
            return (
              <span key={t} className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm border" style={{ backgroundColor: c.border, borderColor: c.accent }} />
                <span>{c.label}</span>
              </span>
            );
          })}
        </div>
      </div>

      {/* Main Canvas + Inspector */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <Card className="border-border/60 bg-card/50 backdrop-blur-xl shadow-xl overflow-hidden relative">
            <CardHeader className="py-2.5 px-4 border-b border-border/40 bg-secondary/20 flex flex-row items-center justify-between">
              <span className="text-xs font-mono text-muted-foreground flex items-center gap-1.5">
                <Network className="w-3.5 h-3.5 text-primary" />
                INTERACTIVE CAUSAL NETWORK
              </span>
              <div className="flex items-center gap-1.5">
                <Button variant="ghost" size="sm" onClick={() => setZoom(z => Math.max(0.7, +(z - 0.15).toFixed(2)))} className="h-7 w-7 p-0" title="Zoom Out">
                  <ZoomOut className="w-3.5 h-3.5" />
                </Button>
                <span className="text-[10px] font-mono text-muted-foreground w-10 text-center">{Math.round(zoom * 100)}%</span>
                <Button variant="ghost" size="sm" onClick={() => setZoom(z => Math.min(1.6, +(z + 0.15).toFixed(2)))} className="h-7 w-7 p-0" title="Zoom In">
                  <ZoomIn className="w-3.5 h-3.5" />
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setZoom(1)} className="h-7 w-7 p-0" title="Reset Zoom">
                  <RotateCcw className="w-3.5 h-3.5" />
                </Button>
              </div>
            </CardHeader>

            <CardContent className="p-2 relative overflow-auto">
              {nodes.length === 0 ? (
                <div className="h-[520px] flex flex-col items-center justify-center text-center text-muted-foreground space-y-2 p-6">
                  <Network className="w-10 h-10 opacity-30" />
                  <p className="text-sm font-medium">No entities found for this filter.</p>
                  <p className="text-xs">Run an analysis from the Operation Center to generate an entity interconnection graph.</p>
                </div>
              ) : (
                <svg
                  viewBox={`0 0 ${CANVAS_W} ${CANVAS_H}`}
                  style={{ transform: `scale(${zoom})`, transformOrigin: "center center" }}
                  className="w-full h-[520px] select-none rounded-lg bg-[#0b101b] bg-[radial-gradient(#1e293b_1px,transparent_1px)] [background-size:18px_18px] transition-transform duration-150"
                >
                  <defs>
                    <marker id="arrow-muted" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                      <path d="M 0 1 L 10 5 L 0 9 z" fill="#64748b" />
                    </marker>
                    <marker id="arrow-active" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                      <path d="M 0 1 L 10 5 L 0 9 z" fill="#f59e0b" />
                    </marker>
                  </defs>

                  {/* Directed Links + Always-Readable Relationship Pills */}
                  {links.map((link, idx) => {
                    const src = nodePositions[link.source];
                    const tgt = nodePositions[link.target];
                    if (!src || !tgt) return null;
                    if (!filteredNodeIds.has(link.source) || !filteredNodeIds.has(link.target)) return null;

                    const isConnected = selectedNode && (selectedNode.id === link.source || selectedNode.id === link.target);
                    const dx = tgt.x - src.x;
                    const dy = tgt.y - src.y;
                    const dist = Math.max(Math.sqrt(dx * dx + dy * dy), 1);
                    // Trim end slightly before center so arrowheads point cleanly toward target boundary
                    const endX = tgt.x - (dx / dist) * 32;
                    const endY = tgt.y - (dy / dist) * 24;
                    const midX = (src.x + tgt.x) / 2;
                    const midY = (src.y + tgt.y) / 2;
                    const cleanLabel = link.label.replace(/_/g, " ");

                    return (
                      <g key={idx}>
                        <line
                          x1={src.x}
                          y1={src.y}
                          x2={endX}
                          y2={endY}
                          stroke={isConnected ? "#f59e0b" : "#475569"}
                          strokeWidth={isConnected ? 2.2 : 1.3}
                          opacity={isConnected ? 0.95 : 0.55}
                          markerEnd={isConnected ? "url(#arrow-active)" : "url(#arrow-muted)"}
                        />
                        <g transform={`translate(${midX}, ${midY})`}>
                          <rect
                            x={-Math.min(cleanLabel.length * 3.1 + 6, 62)}
                            y={-9}
                            width={Math.min(cleanLabel.length * 6.2 + 12, 124)}
                            height={16}
                            rx={4}
                            fill={isConnected ? "#2e1f05" : "#0f172a"}
                            stroke={isConnected ? "#f59e0b" : "#334155"}
                            strokeWidth={0.8}
                            opacity={0.92}
                          />
                          <text
                            textAnchor="middle"
                            y={2.5}
                            fill={isConnected ? "#fbbf24" : "#94a3b8"}
                            fontSize="8.5"
                            fontFamily="monospace"
                            fontWeight={isConnected ? "bold" : "normal"}
                          >
                            {cleanLabel.length > 18 ? cleanLabel.slice(0, 17) + "…" : cleanLabel}
                          </text>
                        </g>
                      </g>
                    );
                  })}

                  {/* Readable Entity Cards */}
                  {filteredNodes.map((node) => {
                    const pos = nodePositions[node.id];
                    if (!pos) return null;
                    const isSelected = selectedNode?.id === node.id;
                    const colors = NODE_COLORS[node.type] || NODE_COLORS.Default;
                    const x0 = pos.x - CARD_W / 2;
                    const y0 = pos.y - CARD_H / 2;
                    const displayTitle = node.name.length > 21 ? node.name.slice(0, 19) + "…" : node.name;

                    return (
                      <g
                        key={node.id}
                        transform={`translate(${x0}, ${y0})`}
                        onClick={() => setSelectedNode(node)}
                        className="cursor-pointer"
                      >
                        {isSelected && (
                          <rect
                            x={-4}
                            y={-4}
                            width={CARD_W + 8}
                            height={CARD_H + 8}
                            rx={12}
                            fill="none"
                            stroke="#f59e0b"
                            strokeWidth={2}
                            opacity={0.8}
                          />
                        )}
                        <rect
                          width={CARD_W}
                          height={CARD_H}
                          rx={9}
                          fill={colors.bg}
                          stroke={isSelected ? "#f59e0b" : colors.border}
                          strokeWidth={isSelected ? 2 : 1.3}
                        />
                        {/* Left color bar */}
                        <rect width={5} height={CARD_H} rx={3} fill={colors.border} />

                        {/* Entity Type Micro-Label */}
                        <text
                          x={14}
                          y={18}
                          fill={colors.accent}
                          fontSize="9"
                          fontFamily="monospace"
                          fontWeight="bold"
                        >
                          {node.type.toUpperCase()}
                        </text>

                        {/* Main Entity Title */}
                        <text
                          x={14}
                          y={36}
                          fill="#f8fafc"
                          fontSize="11.5"
                          fontFamily="sans-serif"
                          fontWeight="600"
                        >
                          {displayTitle}
                        </text>
                      </g>
                    );
                  })}
                </svg>
              )}
            </CardContent>
          </Card>

          {/* Plain-English Interconnections Trace */}
          {links.length > 0 && (
            <Card className="border-border/60 bg-card/50 backdrop-blur-xl">
              <CardHeader className="py-3 px-4 border-b border-border/40 bg-secondary/20">
                <CardTitle className="text-xs font-mono uppercase tracking-wider text-foreground flex items-center gap-2">
                  <Layers className="w-3.5 h-3.5 text-primary" />
                  Key Impact Pathways & Entity Interconnections ({links.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="p-4 grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
                {links.slice(0, 14).map((l, idx) => {
                  const srcNode = nodeMap[l.source];
                  const tgtNode = nodeMap[l.target];
                  return (
                    <div
                      key={idx}
                      onClick={() => srcNode && setSelectedNode(srcNode)}
                      className="p-2.5 rounded-lg bg-secondary/25 border border-border/40 hover:border-primary/40 cursor-pointer flex items-center gap-1.5 flex-wrap transition-colors"
                    >
                      <span className="font-semibold text-foreground">{srcNode?.name || l.source}</span>
                      <ArrowRight className="w-3 h-3 text-muted-foreground shrink-0" />
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-primary/15 text-primary font-bold">
                        {l.label}
                      </span>
                      <ArrowRight className="w-3 h-3 text-muted-foreground shrink-0" />
                      <span className="font-semibold text-foreground">{tgtNode?.name || l.target}</span>
                    </div>
                  );
                })}
              </CardContent>
            </Card>
          )}
        </div>

        {/* Entity Inspector Sidebar */}
        <div className="space-y-4">
          <Card className="border-border/60 bg-card/60 backdrop-blur-xl shadow-xl sticky top-6">
            <CardHeader className="py-3 px-5 border-b border-border/40 bg-secondary/20">
              <CardTitle className="text-xs font-mono uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                <Info className="w-3.5 h-3.5 text-primary" />
                Entity Impact Inspector
              </CardTitle>
            </CardHeader>

            <CardContent className="p-5 space-y-4 text-xs font-mono">
              {selectedNode ? (
                <>
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] text-muted-foreground uppercase font-bold">Entity</span>
                      <Badge className={(NODE_COLORS[selectedNode.type] || NODE_COLORS.Default).badge}>
                        {selectedNode.type}
                      </Badge>
                    </div>
                    <h2 className="text-lg font-bold text-foreground font-sans leading-snug">{selectedNode.name}</h2>
                    {selectedNode.description && (
                      <p className="font-sans text-xs text-muted-foreground leading-relaxed pt-1">
                        {selectedNode.description}
                      </p>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-2 py-2.5 border-y border-border/40">
                    <div>
                      <span className="text-[10px] text-muted-foreground uppercase">Scope / Region</span>
                      <div className="text-sm font-semibold text-foreground">{selectedNode.country || "Global"}</div>
                    </div>
                    <div>
                      <span className="text-[10px] text-muted-foreground uppercase">Role Tag</span>
                      <div className="text-xs font-semibold text-primary truncate">{selectedNode.tier || selectedNode.type}</div>
                    </div>
                  </div>

                  <div className="space-y-2">
                    <span className="text-[10px] text-muted-foreground uppercase block font-bold">
                      Connected Relationships ({connectedLinks.length})
                    </span>

                    <div className="space-y-1.5 max-h-72 overflow-y-auto">
                      {connectedLinks.length === 0 ? (
                        <p className="text-muted-foreground text-[11px]">No connected edges in current view.</p>
                      ) : (
                        connectedLinks.map((link, i) => {
                          const isOut = link.source === selectedNode.id;
                          const otherId = isOut ? link.target : link.source;
                          const otherNode = nodeMap[otherId];
                          return (
                            <div
                              key={i}
                              onClick={() => otherNode && setSelectedNode(otherNode)}
                              className="p-2.5 rounded bg-secondary/30 hover:bg-secondary/60 border border-border/40 cursor-pointer space-y-1 transition-colors"
                            >
                              <div className="text-[10px] font-bold text-primary">
                                {isOut ? `${link.label} →` : `← ${link.label}`}
                              </div>
                              <div className="text-xs font-sans font-medium text-foreground">
                                {otherNode?.name || otherId}
                              </div>
                            </div>
                          );
                        })
                      )}
                    </div>
                  </div>
                </>
              ) : (
                <div className="py-12 text-center text-muted-foreground">
                  Click any node card in the graph to inspect its role and causal links.
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
