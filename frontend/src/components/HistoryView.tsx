import React, { useState } from 'react';
import {
  ArrowRight,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  Loader2,
  ShieldCheck,
  Trash2,
  XCircle,
} from 'lucide-react';
import { downloadExport } from '../api';
import type { RunHistoryItem } from '../types';

interface HistoryViewProps {
  items: RunHistoryItem[];
  loading: boolean;
  onSelectRun: (runId: string) => void;
  onDeleteRun: (runId: string) => Promise<void>;
  onError?: (message: string) => void;
}

export const HistoryView: React.FC<HistoryViewProps> = ({
  items,
  loading,
  onSelectRun,
  onDeleteRun,
  onError,
}) => {
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3].map((i) => (
          <div
            key={i}
            className="h-20 rounded-2xl bg-white dark:bg-[#190610] border border-[#FFE0EB] dark:border-[#BE2C55]/25 animate-pulse"
          />
        ))}
      </div>
    );
  }

  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-[#F8C6D8] dark:border-[#BE2C55]/40 bg-white dark:bg-[#190610] p-12 text-center">
        <FileText className="w-8 h-8 text-[#BE2C55] mx-auto mb-2" />
        <h3 className="text-sm font-semibold text-[#2A0C1B] dark:text-white">
          No briefs generated yet
        </h3>
        <p className="text-xs text-[#2A0C1B]/65 dark:text-[#FFE0EB]/65 mt-1">
          Run your first market topic from the Brief Studio to populate the archive.
        </p>
      </div>
    );
  }

  const handleDelete = async (e: React.MouseEvent, runId: string) => {
    e.stopPropagation();
    setDeletingId(runId);
    try {
      await onDeleteRun(runId);
    } finally {
      setDeletingId(null);
    }
  };

  const handleDownloadPdf = async (e: React.MouseEvent, item: RunHistoryItem) => {
    e.stopPropagation();
    setDownloadingId(item.run_id);
    try {
      await downloadExport(item.run_id, 'pdf', item.topic.toLowerCase().replace(/[^a-z0-9]+/g, '-'));
    } catch (err) {
      onError?.(err instanceof Error ? err.message : 'Failed to download PDF');
    } finally {
      setDownloadingId(null);
    }
  };

  return (
    <div className="space-y-3">
      {items.map((item) => (
        <div
          key={item.run_id}
          className="w-full rounded-2xl border border-[#FFE0EB] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] p-4 hover:border-[#BE2C55] transition-all flex flex-wrap items-center justify-between gap-4 shadow-sm"
        >
          <button
            type="button"
            onClick={() => onSelectRun(item.run_id)}
            className="flex-1 min-w-0 text-left space-y-1 group"
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold text-sm text-[#2A0C1B] dark:text-white truncate group-hover:text-[#BE2C55] dark:group-hover:text-[#FFE0EB] transition-colors">
                {item.title || item.topic}
              </span>
              {item.demo_mode && (
                <span className="px-2 py-0.5 rounded text-[10px] font-semibold bg-[#FFE0EB] text-[#2A0C1B] dark:bg-[#2A0C1B] dark:text-[#FFE0EB]">
                  Demo
                </span>
              )}
              {item.status === 'completed' ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                  <CheckCircle2 className="w-3 h-3" /> Completed
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium bg-[#FFE0EB] text-[#BE2C55] dark:bg-[#BE2C55]/25 dark:text-[#FFE0EB]">
                  <XCircle className="w-3 h-3" /> {item.status}
                </span>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-3 text-xs text-[#2A0C1B]/65 dark:text-[#FFE0EB]/65">
              <span className="inline-flex items-center gap-1">
                <Clock className="w-3 h-3" />
                {new Date(item.created_at).toLocaleString()}
              </span>
              {item.fact_check_summary && (
                <span className="inline-flex items-center gap-1 text-[#BE2C55] dark:text-[#FFE0EB] font-semibold">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  {item.fact_check_summary.verified}/{item.fact_check_summary.claims_extracted}{' '}
                  verified · {item.source_count} sources
                </span>
              )}
            </div>
          </button>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            {item.status === 'completed' && (
              <button
                type="button"
                onClick={(e) => handleDownloadPdf(e, item)}
                disabled={downloadingId === item.run_id}
                aria-label={`Download PDF for ${item.title || item.topic}`}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#BE2C55] text-white hover:bg-[#9E2145] transition-colors disabled:opacity-50"
              >
                {downloadingId === item.run_id ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Download className="w-3.5 h-3.5" />
                )}
                PDF
              </button>
            )}
            <button
              type="button"
              onClick={() => onSelectRun(item.run_id)}
              className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold bg-[#FFE0EB] hover:bg-[#BE2C55] text-[#2A0C1B] hover:text-white dark:bg-[#2A0C1B] dark:text-[#FFE0EB] dark:hover:bg-[#BE2C55] transition-colors"
            >
              Open Brief <ArrowRight className="w-3.5 h-3.5" />
            </button>
            <button
              type="button"
              onClick={(e) => handleDelete(e, item.run_id)}
              disabled={deletingId === item.run_id}
              aria-label={`Delete brief ${item.title || item.topic}`}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium border border-[#F8C6D8] dark:border-[#BE2C55]/40 text-[#BE2C55] dark:text-[#FFE0EB] hover:bg-[#BE2C55] hover:text-white hover:border-[#BE2C55] transition-colors disabled:opacity-50"
            >
              <Trash2 className="w-3.5 h-3.5" />
              {deletingId === item.run_id ? 'Deleting...' : 'Delete'}
            </button>
          </div>
        </div>
      ))}
    </div>
  );
};
