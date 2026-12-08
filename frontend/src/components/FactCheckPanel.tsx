import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FileSearch,
  XCircle,
} from 'lucide-react';
import type { ClaimRecord } from '../types';

interface FactCheckPanelProps {
  claims: ClaimRecord[];
}

function HighlightedQuote({
  excerpt,
  quote,
}: {
  excerpt?: string;
  quote: string;
}) {
  if (!excerpt) {
    return (
      <p className="text-xs italic text-[#2A0C1B]/75 dark:text-[#FFE0EB]/75">
        “{quote}”
      </p>
    );
  }
  const normExcerpt = excerpt.replace(/\s+/g, ' ').trim();
  const normQuote = quote.replace(/\s+/g, ' ').trim();
  const idx = normExcerpt.indexOf(normQuote);

  if (idx === -1) {
    return (
      <div className="space-y-1.5">
        <div className="text-[11px] font-medium text-[#BE2C55] dark:text-[#FFE0EB]">
          Quote NOT found verbatim in stored evidence text:
        </div>
        <div className="text-xs font-mono bg-[#FFE0EB]/60 dark:bg-[#BE2C55]/20 border border-[#BE2C55]/40 rounded p-2 text-[#2A0C1B] dark:text-[#FFE0EB]">
          “{normQuote}”
        </div>
        <div className="text-[11px] text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60 line-clamp-3">
          Stored text: {normExcerpt}
        </div>
      </div>
    );
  }

  const start = Math.max(0, idx - 80);
  const end = Math.min(normExcerpt.length, idx + normQuote.length + 80);
  const before = (start > 0 ? '...' : '') + normExcerpt.slice(start, idx);
  const match = normExcerpt.slice(idx, idx + normQuote.length);
  const after =
    normExcerpt.slice(idx + normQuote.length, end) +
    (end < normExcerpt.length ? '...' : '');

  return (
    <p className="text-xs leading-relaxed text-[#2A0C1B]/80 dark:text-[#FFE0EB]/80 bg-[#FFF3F7] dark:bg-[#2A0C1B] border border-[#FFE0EB] dark:border-[#BE2C55]/30 rounded-lg p-2.5">
      <span>{before}</span>
      <mark className="bg-[#FFE0EB] dark:bg-[#BE2C55]/50 text-[#2A0C1B] dark:text-white px-1 rounded font-semibold">
        {match}
      </mark>
      <span>{after}</span>
    </p>
  );
}

export const FactCheckPanel: React.FC<FactCheckPanelProps> = ({ claims }) => {
  const [filter, setFilter] = useState<'all' | 'verified' | 'rejected' | 'conflict'>('all');
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const filtered = useMemo(() => {
    if (filter === 'verified') {
      return claims.filter((c) => c.verification_status === 'verified');
    }
    if (filter === 'rejected') {
      return claims.filter((c) => c.verification_status !== 'verified');
    }
    if (filter === 'conflict') {
      return claims.filter((c) => Boolean(c.conflict_group_id));
    }
    return claims;
  }, [claims, filter]);

  const counts = useMemo(
    () => ({
      all: claims.length,
      verified: claims.filter((c) => c.verification_status === 'verified').length,
      rejected: claims.filter((c) => c.verification_status !== 'verified').length,
      conflict: claims.filter((c) => Boolean(c.conflict_group_id)).length,
    }),
    [claims],
  );

  return (
    <div className="rounded-2xl border border-[#F8C6D8] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <FileSearch className="w-4 h-4 text-[#BE2C55] dark:text-[#FFE0EB]" />
          <h3 className="text-base font-bold text-[#2A0C1B] dark:text-white">
            Claim Verification Ledger
          </h3>
        </div>

        <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Claim filters">
          {(
            [
              ['all', `All (${counts.all})`],
              ['verified', `Verified (${counts.verified})`],
              ['rejected', `Unverified / Dropped (${counts.rejected})`],
              ['conflict', `Conflicts (${counts.conflict})`],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setFilter(key)}
              className={`px-3 py-1 rounded-lg text-xs font-semibold transition-colors ${
                filter === key
                  ? 'bg-[#BE2C55] text-white'
                  : 'bg-[#FFF3F7] text-[#2A0C1B] hover:bg-[#FFE0EB] dark:bg-[#2A0C1B] dark:text-[#FFE0EB] dark:hover:bg-[#3E1529]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <div className="text-sm text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60 py-8 text-center">
          No claims match the selected filter.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="border-b border-[#FFE0EB] dark:border-[#BE2C55]/30 text-[11px] uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB]/75">
                <th className="py-2.5 pr-3">Status</th>
                <th className="py-2.5 pr-3">Figure</th>
                <th className="py-2.5 pr-3">Period</th>
                <th className="py-2.5 pr-3">Source</th>
                <th className="py-2.5 pr-3">Claim &amp; Evidence</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#FFE0EB]/60 dark:divide-[#BE2C55]/20 text-xs">
              {filtered.map((claim) => {
                const isVerified = claim.verification_status === 'verified';
                const isExpanded = expandedId === claim.claim_id;

                return (
                  <tr key={claim.claim_id} className="align-top">
                    <td className="py-3 pr-3 whitespace-nowrap">
                      <div className="flex flex-col gap-1">
                        {isVerified ? (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 w-fit">
                            <CheckCircle2 className="w-3 h-3" /> verified
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-[#FFE0EB] text-[#BE2C55] dark:bg-[#BE2C55]/25 dark:text-[#FFE0EB] w-fit">
                            <XCircle className="w-3 h-3" /> {claim.verification_status}
                          </span>
                        )}
                        {claim.conflict_group_id && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300 w-fit">
                            <AlertTriangle className="w-3 h-3" /> conflict
                          </span>
                        )}
                      </div>
                    </td>

                    <td className="py-3 pr-3 whitespace-nowrap font-semibold text-[#2A0C1B] dark:text-white">
                      {claim.value}{' '}
                      <span className="font-normal text-[#BE2C55] dark:text-[#FFE0EB]/80">
                        {claim.unit}
                      </span>
                    </td>

                    <td className="py-3 pr-3 whitespace-nowrap text-[#2A0C1B]/75 dark:text-[#FFE0EB]/80">
                      {claim.year_or_period}
                    </td>

                    <td className="py-3 pr-3">
                      <div className="font-medium text-[#2A0C1B] dark:text-white">
                        {claim.publisher}
                      </div>
                      <div className="flex items-center gap-1.5 mt-0.5">
                        <span
                          className={`px-1.5 py-0.2 rounded text-[10px] font-semibold ${
                            claim.tier === 1
                              ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
                              : claim.tier === 2
                                ? 'bg-[#FFE0EB] text-[#2A0C1B] dark:bg-[#BE2C55]/30 dark:text-[#FFE0EB]'
                                : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300'
                          }`}
                        >
                          Tier {claim.tier}
                        </span>
                        <a
                          href={claim.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-0.5 text-[#BE2C55] dark:text-[#FFE0EB] hover:underline"
                        >
                          link <ExternalLink className="w-2.5 h-2.5" />
                        </a>
                      </div>
                    </td>

                    <td className="py-3 pr-2 max-w-md">
                      <div className="text-[#2A0C1B] dark:text-[#FFE0EB]">
                        {claim.statement}
                      </div>
                      <div className="text-[11px] text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60 mt-1">
                        {claim.verification_details}
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          setExpandedId(isExpanded ? null : claim.claim_id)
                        }
                        className="mt-1.5 text-[11px] font-semibold text-[#BE2C55] dark:text-[#FFE0EB] hover:underline"
                      >
                        {isExpanded
                          ? 'Hide stored evidence match'
                          : 'Inspect verbatim quote in source text'}
                      </button>

                      {isExpanded && (
                        <div className="mt-2">
                          <HighlightedQuote
                            excerpt={claim.evidence_excerpt}
                            quote={claim.supporting_quote}
                          />
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
