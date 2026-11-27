import { useState, useEffect, useRef } from 'react';
import { api } from '@/services/api';

export type AgentEventType =
  | 'system'
  | 'agent'
  | 'claim'
  | 'challenge'
  | 'graph'
  | 'agent_started'
  | 'agent_claim'
  | 'agent_revising'
  | 'debate_challenge'
  | 'debate_response'
  | 'debate_revision'
  | 'synthesis_complete';

export interface AgentEvent {
  id: number;
  type: AgentEventType;
  displayType: 'system' | 'agent' | 'claim' | 'challenge' | 'graph';
  text: string;
  time: string;
  agentId?: string;
  agentName?: string;
  model?: string;
  statement?: string;
  confidence?: number;
  sources?: string[];
  challengeText?: string;
  targetAgent?: string;
  targetAgentName?: string;
}

const DISPLAY_TYPE_MAP: Record<string, AgentEvent['displayType']> = {
  agent_started: 'agent',
  agent_claim: 'claim',
  agent_revising: 'agent',
  debate_challenge: 'challenge',
  debate_response: 'challenge',
  debate_revision: 'agent',
  synthesis_complete: 'system',
  agent: 'agent',
  claim: 'claim',
  challenge: 'challenge',
  graph: 'graph',
  system: 'system',
};

export function useAgentStream(queryId: string | undefined) {
  const [events, setEvents] = useState<AgentEvent[]>([]);
  const [progress, setProgress] = useState(5);
  const [isComplete, setIsComplete] = useState(false);
  const [streamError, setStreamError] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const wsConnectedRef = useRef(false);

  const addEvent = (rawType: string, text: string, extras?: Partial<AgentEvent>) => {
    const displayType = DISPLAY_TYPE_MAP[rawType] || 'system';
    setEvents(prev => {
      if (prev.length > 0 && prev[prev.length - 1].text === text) return prev;
      return [
        ...prev,
        {
          id: Date.now() + Math.random(),
          type: rawType as AgentEventType,
          displayType,
          text,
          time: new Date().toLocaleTimeString([], {
            hour12: false,
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
          }),
          ...extras,
        },
      ];
    });
  };

  useEffect(() => {
    if (!queryId) return;

    setEvents([]);
    setProgress(5);
    setIsComplete(false);
    setStreamError(null);

    addEvent('system', 'Connecting to AEGIS Live Telemetry Uplink...');

    const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:8000/ws';
    try {
      const ws = new WebSocket(`${WS_URL}/${queryId}`);
      wsRef.current = ws;

      ws.onopen = () => {
        wsConnectedRef.current = true;
        addEvent('system', '🔗 Connected to AEGIS Live Telemetry Uplink.');
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          const rawType = data.event || data.type || 'system';
          const text = data.message || '';

          if (text) {
            addEvent(rawType, text, {
              agentId: data.agent_id,
              agentName: data.agent_name,
              model: data.model,
              statement: data.statement,
              confidence: data.confidence,
              sources: data.sources,
              challengeText: data.challenge_text,
              targetAgent: data.target_agent,
              targetAgentName: data.target_agent_name,
            });
          }

          if (data.progress) {
            setProgress(prev => Math.max(prev, data.progress));
          }

          if (data.status === 'failed' || data.event === 'error') {
            setStreamError(data.message || 'Orchestration pipeline failed.');
            if (pollingRef.current) clearInterval(pollingRef.current);
            return;
          }

          if (data.status === 'completed' || data.progress >= 100 || data.event === 'completed') {
            setIsComplete(true);
            setProgress(100);
            if (pollingRef.current) clearInterval(pollingRef.current);
          }
        } catch {
          addEvent('system', event.data);
        }
      };

      ws.onerror = () => {
        if (!wsConnectedRef.current) {
          addEvent('system', '📡 Telemetry WebSocket reconnecting — polling backend status...');
        }
      };

      ws.onclose = () => {
        wsConnectedRef.current = false;
      };
    } catch {
      addEvent('system', '📡 Polling backend status...');
    }

    pollingRef.current = setInterval(async () => {
      try {
        const res = await api.fetchQueryResult(queryId);
        if (res && res.status === 'completed') {
          if (pollingRef.current) clearInterval(pollingRef.current);
          setProgress(100);
          addEvent('system', '✅ Strategic dossier compiled. Final briefing ready.');
          setIsComplete(true);
        } else if (res && res.status === 'failed') {
          if (pollingRef.current) clearInterval(pollingRef.current);
          setStreamError(res.error || 'Analysis failed inside backend orchestrator.');
        }
      } catch {
        // Session may still be initializing
      }
    }, 1500);

    return () => {
      if (wsRef.current) wsRef.current.close();
      if (pollingRef.current) clearInterval(pollingRef.current);
    };
  }, [queryId]);

  return { events, progress, isComplete, streamError };
}
