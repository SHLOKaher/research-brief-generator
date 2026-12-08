import React, { useState } from 'react';
import { ExternalLink, ShieldCheck } from 'lucide-react';
import type { ClaimRecord, SourceEntry } from '../types';

interface CitationBadgeProps {
  citationId: number;
  source?: SourceEntry;
  claims: ClaimRecord[];
}

export const CitationBadge: React.FC<CitationBadgeProps> = ({
  citationId,
  source,
  claims,
}) => {
  const [open, setOpen] = useState(false);

  const matchingClaim =
    claims.find(
      (c) =>
        source &&
        c.source_url === source.url &&
        c.verification_status === 'verified',
    ) || claims.find((c) => source && c.source_url === source.url);

  const tierLabel =
    source?.tier === 1
      ? 'Tier 1 · Official/Filing'
      : source?.tier === 2
        ? 'Tier 2 · Industry/News'
        : 'Tier 3 · Context';

  const tierClass =
    source?.tier === 1
      ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300'
      : source?.tier === 2
        ? 'bg-[#FFE0EB] text-[#2A0C1B] dark:bg-[#BE2C55]/25 dark:text-[#FFE0EB]'
        : 'bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300';

  return (
    <span
      className="relative inline-block align-baseline mx-0.5"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <a
        href={source?.url || '#sources'}
        target={source?.url ? '_blank' : undefined}
        rel="noopener noreferrer"
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        aria-label={
          source
            ? `Citation ${citationId}: ${source.publisher} (${source.published_date || 'n/a'})`
            : `Citation ${citationId}`
        }
        className="inline-flex items-center justify-center -translate-y-1 text-[11px] font-bold px-1.5 py-0.2 rounded bg-[#FFE0EB] text-[#2A0C1B] hover:bg-[#BE2C55] hover:text-white dark:bg-[#BE2C55]/30 dark:text-[#FFE0EB] dark:hover:bg-[#BE2C55] dark:hover:text-white transition-colors cursor-pointer no-underline"
      >
        [{citationId}]
      </a>

      {open && source && (
        <span
          role="tooltip"
          className="block absolute z-50 left-1/2 -translate-x-1/2 bottom-full mb-2 w-80 max-w-[88vw] rounded-xl border border-[#FFE0EB] dark:border-[#BE2C55]/40 bg-white dark:bg-[#190610] p-3.5 shadow-xl text-left text-xs leading-relaxed pointer-events-none"
        >
          <span className="flex items-center justify-between gap-2 mb-1.5">
            <span className="font-semibold text-[#2A0C1B] dark:text-[#FFE0EB] truncate">
              {source.publisher}
            </span>
            <span className={`px-1.5 py-0.5 rounded text-[10px] font-semibold shrink-0 ${tierClass}`}>
              {tierLabel}
            </span>
          </span>

          <span className="text-[11px] text-slate-500 dark:text-pink-200/70 mb-2 flex items-center justify-between">
            <span>Published: {source.published_date || 'Date n/a'}</span>
            <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400 font-medium">
              <ShieldCheck className="w-3 h-3" /> Verified
            </span>
          </span>

          {matchingClaim && (
            <span className="block border-l-2 border-[#BE2C55] pl-2.5 py-1 italic text-slate-700 dark:text-pink-100 bg-[#FFF3F7] dark:bg-[#2A0C1B] rounded-r text-[11px]">
              “{matchingClaim.supporting_quote}”
            </span>
          )}

          <span className="mt-2 flex items-center gap-1 text-[11px] text-[#BE2C55] dark:text-[#FFE0EB] font-medium truncate">
            <ExternalLink className="w-3 h-3 shrink-0" />
            <span className="truncate">{source.url}</span>
          </span>
        </span>
      )}
    </span>
  );
};
