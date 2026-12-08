import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileCode,
  FileText,
  Loader2,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { downloadExport } from '../api';
import type { Brief, ClaimRecord, SourceEntry } from '../types';
import { CitationBadge } from './CitationBadge';

interface BriefDocumentProps {
  runId: string;
  brief: Brief;
  claims: ClaimRecord[];
  demoMode: boolean;
  onExportError?: (message: string) => void;
}

function renderProseWithCitations(
  text: string,
  sourcesById: Map<number, SourceEntry>,
  claims: ClaimRecord[],
) {
  const parts = text.split(/(\[\d+\])/g);
  return parts.map((part, idx) => {
    const match = part.match(/^\[(\d+)\]$/);
    if (!match) {
      return <React.Fragment key={idx}>{part}</React.Fragment>;
    }
    const cid = Number(match[1]);
    return (
      <CitationBadge
        key={`${idx}-${cid}`}
        citationId={cid}
        source={sourcesById.get(cid)}
        claims={claims}
      />
    );
  });
}

export const BriefDocument: React.FC<BriefDocumentProps> = ({
  runId,
  brief,
  claims,
  demoMode,
  onExportError,
}) => {
  const [downloadingFormat, setDownloadingFormat] = useState<'pdf' | 'md' | 'json' | null>(null);

  const handleDownload = async (format: 'pdf' | 'md' | 'json') => {
    setDownloadingFormat(format);
    try {
      await downloadExport(runId, format, brief.topic.toLowerCase().replace(/[^a-z0-9]+/g, '-'));
    } catch (err) {
      const msg = err instanceof Error ? err.message : `Failed to export ${format.toUpperCase()}`;
      onExportError?.(msg);
    } finally {
      setDownloadingFormat(null);
    }
  };

  const sourcesById = new Map<number, SourceEntry>();
  for (const s of brief.sources) {
    sourcesById.set(s.id, s);
  }

  const fc = brief.fact_check_summary;
  const verifyRate =
    fc.claims_extracted > 0
      ? Math.round((fc.verified / fc.claims_extracted) * 100)
      : 0;
  const distinctDomains = new Set(
    brief.sources.map((s) => s.domain || s.publisher),
  ).size;

  return (
    <div className="space-y-5">
      {/* Fact-Check Score Card & Export Bar */}
      <div className="rounded-2xl border border-[#F8C6D8] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] p-4 flex flex-wrap items-center justify-between gap-4 shadow-sm">
        <div className="flex flex-wrap items-center gap-5">
          <div className="flex items-center gap-3">
            <div className="w-11 h-11 rounded-xl bg-[#FFE0EB] dark:bg-[#BE2C55]/20 border border-[#F8C6D8] dark:border-[#BE2C55]/40 flex items-center justify-center">
              <ShieldCheck className="w-6 h-6 text-[#BE2C55] dark:text-[#FFE0EB]" />
            </div>
            <div>
              <div className="text-xs font-medium text-[#2A0C1B]/65 dark:text-[#FFE0EB]/70">
                Fact-Check Score
              </div>
              <div className="text-lg font-bold text-[#2A0C1B] dark:text-white">
                {fc.verified}/{fc.claims_extracted}{' '}
                <span className="text-sm font-semibold text-[#BE2C55] dark:text-[#FFE0EB]">
                  claims verified ({verifyRate}%)
                </span>
              </div>
            </div>
          </div>

          <div className="h-8 w-px bg-[#FFE0EB] dark:bg-[#BE2C55]/30 hidden sm:block" />

          <div className="flex flex-wrap gap-2.5 text-xs">
            <div className="px-2.5 py-1 rounded-lg bg-[#FFF3F7] dark:bg-[#2A0C1B] text-[#2A0C1B] dark:text-[#FFE0EB] border border-[#FFE0EB] dark:border-[#BE2C55]/25">
              <strong>{distinctDomains}</strong> distinct domains
            </div>
            <div className="px-2.5 py-1 rounded-lg bg-amber-50 dark:bg-amber-950/40 text-amber-800 dark:text-amber-300">
              <strong>{fc.conflicts}</strong> conflict{fc.conflicts === 1 ? '' : 's'}
            </div>
            <div className="px-2.5 py-1 rounded-lg bg-[#FFE0EB]/70 dark:bg-[#BE2C55]/20 text-[#BE2C55] dark:text-[#FFE0EB]">
              <strong>{fc.unverified + fc.dropped}</strong> dropped/rejected
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => handleDownload('pdf')}
            disabled={downloadingFormat !== null}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-[#BE2C55] text-white hover:bg-[#9E2145] transition-colors shadow-sm disabled:opacity-60"
          >
            {downloadingFormat === 'pdf' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Download className="w-3.5 h-3.5" />
            )}
            {downloadingFormat === 'pdf' ? 'Generating PDF...' : 'Download PDF (1 Page)'}
          </button>
          <button
            type="button"
            onClick={() => handleDownload('md')}
            disabled={downloadingFormat !== null}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-[#F8C6D8] dark:border-[#BE2C55]/40 text-[#2A0C1B] dark:text-[#FFE0EB] hover:bg-[#FFF3F7] dark:hover:bg-[#2A0C1B] transition-colors disabled:opacity-60"
          >
            {downloadingFormat === 'md' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FileText className="w-3.5 h-3.5" />
            )}
            Markdown
          </button>
          <button
            type="button"
            onClick={() => handleDownload('json')}
            disabled={downloadingFormat !== null}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border border-[#F8C6D8] dark:border-[#BE2C55]/40 text-[#2A0C1B] dark:text-[#FFE0EB] hover:bg-[#FFF3F7] dark:hover:bg-[#2A0C1B] transition-colors disabled:opacity-60"
          >
            {downloadingFormat === 'json' ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FileCode className="w-3.5 h-3.5" />
            )}
            JSON
          </button>
        </div>
      </div>

      {/* One-Page Analyst Brief Sheet */}
      <article className="brief-paper rounded-2xl border border-[#F8C6D8] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] p-6 sm:p-8 space-y-6">
        {/* Brief Header */}
        <header className="border-b-2 border-[#2A0C1B] dark:border-[#BE2C55] pb-4 flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-widest text-[#BE2C55] dark:text-[#FFE0EB] mb-1">
              <span>Verified One-Page Market Brief</span>
              {demoMode && (
                <span className="px-2 py-0.5 rounded bg-[#FFE0EB] dark:bg-[#2A0C1B] text-[#2A0C1B] dark:text-[#FFE0EB] font-semibold">
                  Demo Dataset
                </span>
              )}
            </div>
            <h2 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-[#2A0C1B] dark:text-white font-serif">
              {brief.title}
            </h2>
          </div>

          <div className="text-right text-xs text-[#2A0C1B]/65 dark:text-[#FFE0EB]/70">
            <div>Generated {new Date(brief.generated_at).toLocaleDateString()}</div>
            <div className="text-[#BE2C55] dark:text-[#FFE0EB] font-semibold">
              100% Citation-Backed Figures
            </div>
          </div>
        </header>

        {/* Executive Summary */}
        <section
          aria-label="Executive Summary"
          className="rounded-xl bg-[#FFF3F7] dark:bg-[#2A0C1B]/80 border-l-4 border-[#BE2C55] p-4"
        >
          <div className="text-[11px] font-bold uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB] mb-1.5">
            Executive Summary
          </div>
          <p className="text-sm sm:text-[15px] leading-relaxed text-[#2A0C1B] dark:text-[#FFE0EB]/95">
            {renderProseWithCitations(brief.executive_summary, sourcesById, claims)}
          </p>
        </section>

        {/* Key Figures Strip */}
        {brief.key_figures.length > 0 && (
          <section aria-label="Key Verified Figures">
            <h3 className="text-xs font-bold uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB]/80 mb-2.5">
              Key Verified Figures
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
              {brief.key_figures.map((kf, idx) => {
                const primarySource = sourcesById.get(kf.citation_ids[0]);
                return (
                  <div
                    key={`${kf.label}-${idx}`}
                    className="rounded-xl border border-[#FFE0EB] dark:border-[#BE2C55]/30 bg-[#FFF3F7]/50 dark:bg-[#2A0C1B]/50 p-3.5 flex flex-col justify-between"
                  >
                    <div className="text-xs font-medium text-[#2A0C1B]/70 dark:text-[#FFE0EB]/75 line-clamp-1">
                      {kf.label}
                    </div>
                    <div className="my-1.5 text-xl font-extrabold text-[#2A0C1B] dark:text-white">
                      {kf.value}{' '}
                      <span className="text-xs font-semibold text-[#BE2C55] dark:text-[#FFE0EB]">
                        {kf.unit}
                      </span>
                    </div>
                    <div className="flex items-center justify-between gap-2 text-[11px] text-[#2A0C1B]/65 dark:text-[#FFE0EB]/70 pt-1.5 border-t border-[#FFE0EB] dark:border-[#BE2C55]/25">
                      <span className="truncate">
                        {kf.period} · {primarySource?.publisher || 'Source'} (
                        {primarySource?.published_date || 'n/a'})
                      </span>
                      <span className="shrink-0">
                        {kf.citation_ids.map((cid) => (
                          <CitationBadge
                            key={cid}
                            citationId={cid}
                            source={sourcesById.get(cid)}
                            claims={claims}
                          />
                        ))}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </section>
        )}

        {/* Analyst Sections */}
        <div className="space-y-4">
          {brief.sections.map((sec, idx) => (
            <section key={`${sec.heading}-${idx}`} className="space-y-1.5">
              <h3 className="text-base font-bold text-[#2A0C1B] dark:text-white border-b border-[#FFE0EB] dark:border-[#BE2C55]/30 pb-1">
                {sec.heading}
              </h3>
              <p className="text-sm leading-relaxed text-[#2A0C1B]/85 dark:text-[#FFE0EB]/85">
                {renderProseWithCitations(sec.text, sourcesById, claims)}
              </p>
            </section>
          ))}
        </div>

        {/* Conflict Callouts */}
        {brief.conflicts.length > 0 && (
          <section
            aria-label="Source Conflicts"
            className="rounded-xl border border-amber-300 dark:border-amber-800/80 bg-amber-50/80 dark:bg-amber-950/30 p-4 space-y-2.5"
          >
            <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-amber-900 dark:text-amber-300">
              <AlertTriangle className="w-4 h-4" />
              Source Discrepancies (&gt;10% Variance Retained)
            </div>
            <div className="space-y-2">
              {brief.conflicts.map((conf, idx) => (
                <div
                  key={`${conf.metric}-${idx}`}
                  className="text-xs text-amber-950 dark:text-amber-100 bg-white/80 dark:bg-[#190610]/80 rounded-lg p-3 border border-amber-200 dark:border-amber-900/60"
                >
                  <div className="font-bold mb-1">{conf.metric}</div>
                  <div className="flex flex-wrap items-center gap-3">
                    {conf.values.map((v, vIdx) => (
                      <div
                        key={vIdx}
                        className="inline-flex items-center gap-1 bg-amber-100/70 dark:bg-amber-900/40 px-2 py-1 rounded"
                      >
                        <span className="font-semibold">{v.publisher}:</span>
                        <span>
                          {v.value} {v.unit} ({v.period})
                        </span>
                        <CitationBadge
                          citationId={v.citation_id}
                          source={sourcesById.get(v.citation_id)}
                          claims={claims}
                        />
                      </div>
                    ))}
                  </div>
                  {conf.note && (
                    <div className="mt-1.5 text-[11px] text-amber-800 dark:text-amber-300">
                      {conf.note}
                    </div>
                  )}
                </div>
              ))}
            </div>
          </section>
        )}

        {/* Limitations */}
        {brief.limitations.length > 0 && (
          <section className="rounded-xl border border-[#FFE0EB] dark:border-[#BE2C55]/25 bg-[#FFF3F7]/60 dark:bg-[#2A0C1B]/50 p-3.5">
            <div className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB]/80 mb-1.5">
              <ShieldAlert className="w-3.5 h-3.5" /> Source Discipline &amp; Limitations
            </div>
            <ul className="list-disc pl-5 space-y-1 text-xs text-[#2A0C1B]/75 dark:text-[#FFE0EB]/75">
              {brief.limitations.map((lim, i) => (
                <li key={i}>{lim}</li>
              ))}
            </ul>
          </section>
        )}

        {/* Sources Footer */}
        <section id="sources" className="border-t border-[#FFE0EB] dark:border-[#BE2C55]/30 pt-4">
          <h3 className="text-xs font-bold uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB]/80 mb-3">
            Cited Evidence Sources ({brief.sources.length})
          </h3>
          <div className="space-y-2">
            {brief.sources.map((src) => {
              const tierBadge =
                src.tier === 1
                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                  : src.tier === 2
                    ? 'bg-[#FFE0EB] text-[#2A0C1B] dark:bg-[#BE2C55]/30 dark:text-[#FFE0EB]'
                    : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300';

              return (
                <div
                  key={src.id}
                  className="flex flex-wrap items-center justify-between gap-2 text-xs py-1.5 px-2.5 rounded-lg hover:bg-[#FFF3F7] dark:hover:bg-[#2A0C1B] transition-colors"
                >
                  <div className="flex flex-wrap items-center gap-2 min-w-0">
                    <span className="font-mono font-bold text-[#2A0C1B] dark:text-white">
                      [{src.id}]
                    </span>
                    <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold ${tierBadge}`}>
                      Tier {src.tier}
                    </span>
                    {src.recency_status === 'stale_flagged' ? (
                      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300">
                        <Clock className="w-2.5 h-2.5" /> &gt;24m old
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-semibold bg-[#FFF3F7] text-[#2A0C1B] dark:bg-[#2A0C1B] dark:text-[#FFE0EB]">
                        <CheckCircle2 className="w-2.5 h-2.5 text-emerald-500" /> Current
                      </span>
                    )}
                    <span className="font-semibold text-[#2A0C1B] dark:text-white">
                      {src.publisher}
                    </span>
                    <span className="text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60">
                      ({src.published_date || 'Date n/a'})
                    </span>
                    <a
                      href={src.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1 text-[#BE2C55] dark:text-[#FFE0EB] hover:underline truncate max-w-md font-medium"
                    >
                      {src.title} <ExternalLink className="w-3 h-3 shrink-0" />
                    </a>
                  </div>
                  <span className="text-[11px] text-[#2A0C1B]/50 dark:text-[#FFE0EB]/50">
                    Accessed {src.accessed_at.slice(0, 10)}
                  </span>
                </div>
              );
            })}
          </div>
        </section>
      </article>
    </div>
  );
};
