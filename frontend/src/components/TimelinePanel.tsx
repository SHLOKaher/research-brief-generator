import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Loader2,
  SkipForward,
  XCircle,
} from 'lucide-react';
import type { TraceEvent } from '../types';

interface TimelinePanelProps {
  events: TraceEvent[];
  isRunning: boolean;
}

const STEP_LABELS: Record<string, string> = {
  init: 'Initialization',
  plan_research: 'Plan Sub-Questions',
  web_search: 'Web Search',
  fetch_page: 'Fetch & Source Discipline',
  extract_claims: 'Extract Claims',
  verify_claim: 'Deterministic Fact-Check',
  cross_check: 'Cross-Check Conflicts',
  compose_brief: 'Compose & Validate Brief',
  completed: 'Run Completed',
  error: 'Error',
};

export const TimelinePanel: React.FC<TimelinePanelProps> = ({ events, isRunning }) => {
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  const toggle = (id: string) =>
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));

  return (
    <div className="rounded-2xl border border-[#F8C6D8] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] p-4 shadow-sm">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-bold text-[#2A0C1B] dark:text-white">
            Live Research &amp; Verification Trace
          </h3>
          {isRunning && (
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#BE2C55] dark:text-[#FFE0EB] bg-[#FFE0EB] dark:bg-[#BE2C55]/25 px-2.5 py-0.5 rounded-full">
              <Loader2 className="w-3 h-3 animate-spin" /> Running
            </span>
          )}
        </div>
        <span className="text-xs text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60">
          {events.length} step{events.length === 1 ? '' : 's'}
        </span>
      </div>

      {events.length === 0 && isRunning && (
        <div className="space-y-2 py-2">
          {[1, 2, 3].map((i) => (
            <div
              key={i}
              className="h-11 rounded-xl bg-[#FFE0EB]/40 dark:bg-[#2A0C1B] animate-pulse"
            />
          ))}
        </div>
      )}

      <div className="space-y-2 max-h-[540px] overflow-y-auto pr-1">
        {events.map((evt) => {
          const isOpen = !!expandedIds[evt.event_id];
          const hasDetails = evt.details && Object.keys(evt.details).length > 0;

          const icon =
            evt.status === 'completed' ? (
              <CheckCircle2 className="w-4 h-4 text-emerald-500 shrink-0" />
            ) : evt.status === 'warning' ? (
              <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
            ) : evt.status === 'skipped' ? (
              <SkipForward className="w-4 h-4 text-[#BE2C55]/60 shrink-0" />
            ) : evt.status === 'error' ? (
              <XCircle className="w-4 h-4 text-rose-500 shrink-0" />
            ) : (
              <Loader2 className="w-4 h-4 text-[#BE2C55] animate-spin shrink-0" />
            );

          return (
            <div
              key={evt.event_id}
              className="rounded-xl border border-[#FFE0EB] dark:border-[#BE2C55]/25 bg-[#FFF3F7]/60 dark:bg-[#2A0C1B]/60 transition-colors"
            >
              <button
                type="button"
                onClick={() => hasDetails && toggle(evt.event_id)}
                disabled={!hasDetails}
                className="w-full flex items-start gap-2.5 p-2.5 text-left disabled:cursor-default"
              >
                <span className="mt-0.5">{icon}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-xs font-semibold text-[#2A0C1B] dark:text-white">
                      {STEP_LABELS[evt.step] || evt.step}
                      {evt.tool_name && evt.tool_name !== evt.step && (
                        <span className="ml-1.5 font-mono text-[10px] font-normal text-[#BE2C55] dark:text-[#FFE0EB]/75">
                          ({evt.tool_name})
                        </span>
                      )}
                    </span>
                    <div className="flex items-center gap-2 text-[11px] text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60">
                      {evt.duration_ms !== null && evt.duration_ms !== undefined && (
                        <span className="inline-flex items-center gap-1 font-mono">
                          <Clock className="w-3 h-3" />
                          {evt.duration_ms}ms
                        </span>
                      )}
                      {hasDetails &&
                        (isOpen ? (
                          <ChevronDown className="w-3.5 h-3.5" />
                        ) : (
                          <ChevronRight className="w-3.5 h-3.5" />
                        ))}
                    </div>
                  </div>
                  <p className="text-xs text-[#2A0C1B]/80 dark:text-[#FFE0EB]/85 mt-0.5 break-words">
                    {evt.message}
                  </p>
                </div>
              </button>

              {isOpen && hasDetails && (
                <div className="px-3 pb-3 pt-1 border-t border-[#FFE0EB] dark:border-[#BE2C55]/25">
                  <pre className="text-[11px] font-mono text-[#2A0C1B]/80 dark:text-[#FFE0EB]/85 whitespace-pre-wrap break-words bg-white dark:bg-[#14050D] p-2 rounded-lg border border-[#FFE0EB] dark:border-[#BE2C55]/25 overflow-x-auto">
                    {JSON.stringify(evt.details, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
};
