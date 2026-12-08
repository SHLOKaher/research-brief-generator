import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  Cpu,
  FileCheck2,
  GitCompare,
  Globe2,
  Moon,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
  Trash2,
  X,
  Zap,
} from 'lucide-react';
import {
  ApiError,
  clearAllHistory,
  deleteBriefRun,
  fetchClaims,
  fetchHealth,
  fetchHistory,
  fetchRun,
  startBriefRun,
} from './api';
import { BriefDocument } from './components/BriefDocument';
import { FactCheckPanel } from './components/FactCheckPanel';
import { HistoryView } from './components/HistoryView';
import { TimelinePanel } from './components/TimelinePanel';
import type {
  ClaimRecord,
  HealthResponse,
  RunHistoryItem,
  RunRecord,
  TraceEvent,
} from './types';

const HERO_SLIDES = [
  {
    headline: 'Verified Market Research Briefs',
    subtitle:
      'Every number, percentage, and currency figure is linked to a Tier 1/2 source and deterministically checked against a verbatim quote.',
    example: 'Global Electric Vehicle Charging Infrastructure Market',
  },
  {
    headline: 'Zero Unverifiable Figures',
    subtitle:
      'Claims that fail verbatim quote, unit, or timeframe verification are dropped automatically—never hallucinated or padded.',
    example: 'Global Grid-Scale Battery Storage Market',
  },
  {
    headline: 'Live Cross-Source Conflict Detection',
    subtitle:
      'Diverging forecasts over 10% are surfaced side-by-side with full provenance and exported to a crisp one-page A4 PDF.',
    example: 'Enterprise Generative AI Software Market',
  },
];

const FEATURE_CARDS = [
  {
    title: 'EV Infrastructure',
    description:
      'Charging point deployments, DC fast-charger utilization, NEVI funding, and grid bottlenecks.',
    topic: 'Global Electric Vehicle Charging Infrastructure Market',
    icon: Zap,
  },
  {
    title: 'Grid Storage',
    description:
      'Utility-scale BESS installations, LFP chemistry share, turnkey $/kWh costs, and 2030 forecasts.',
    topic: 'Global Grid-Scale Battery Storage Market',
    icon: BarChart3,
  },
  {
    title: 'Enterprise AI',
    description:
      'Enterprise GenAI software spend, hyperscaler CapEx filings, adoption rates, and governance.',
    topic: 'Enterprise Generative AI Software Market',
    icon: Cpu,
  },
  {
    title: 'Semiconductors',
    description:
      'Wafer fab equipment spending, regional capacity trends, leading suppliers, and supply risks.',
    topic: 'Global Semiconductor Equipment Market',
    icon: Globe2,
  },
];

const COUNTRY_OPTIONS = [
  'India',
  'United States',
  'United Kingdom',
  'Germany',
  'Japan',
  'China',
  'France',
  'Canada',
  'Australia',
  'Singapore',
  'United Arab Emirates',
  'Brazil',
];

export default function App() {
  const [dark, setDark] = useState(false);
  const [tab, setTab] = useState<'workspace' | 'history'>('workspace');
  const [subTab, setSubTab] = useState<'brief' | 'ledger'>('brief');
  const [heroSlide, setHeroSlide] = useState(0);

  const [topic, setTopic] = useState('');
  const [scopeMode, setScopeMode] = useState<'global' | 'country'>('global');
  const [country, setCountry] = useState('India');
  const [timeRange, setTimeRange] = useState('2024-2026 Current');
  const [demoMode, setDemoMode] = useState(false);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [isRunning, setIsRunning] = useState(false);
  const [activeRunId, setActiveRunId] = useState<string | null>(null);
  const [traceEvents, setTraceEvents] = useState<TraceEvent[]>([]);
  const [activeRun, setActiveRun] = useState<RunRecord | null>(null);
  const [claims, setClaims] = useState<ClaimRecord[]>([]);

  const [history, setHistory] = useState<RunHistoryItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [confirmClearAll, setConfirmClearAll] = useState(false);
  const [errorToast, setErrorToast] = useState<string | null>(null);

  const sseRef = useRef<EventSource | null>(null);
  const workspaceRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    document.documentElement.classList.toggle('dark', dark);
  }, [dark]);

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const res = await fetchHistory();
      setHistory(res.items);
    } catch (err) {
      setErrorToast(err instanceof Error ? err.message : 'Failed to load history');
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth()
      .then((h) => {
        setHealth(h);
        setDemoMode(h.demo_mode);
      })
      .catch(() => {
        // Backend might still be starting
      });
    loadHistory();
  }, [loadHistory]);

  useEffect(() => {
    if (tab === 'history') {
      loadHistory();
    }
  }, [tab, loadHistory]);

  const loadRunDetails = useCallback(async (runId: string) => {
    try {
      const [runData, claimsData] = await Promise.all([
        fetchRun(runId),
        fetchClaims(runId),
      ]);
      setActiveRun(runData);
      setActiveRunId(runId);
      setTraceEvents(runData.trace || []);
      setClaims(claimsData.claims || []);
      if (runData.error) {
        setErrorToast(runData.error.message);
      }
    } catch (err) {
      setErrorToast(err instanceof Error ? err.message : 'Failed to load brief');
    }
  }, []);

  const handleGenerate = async (overrideTopic?: string) => {
    const targetTopic = (overrideTopic ?? topic).trim();
    if (overrideTopic !== undefined) {
      setTopic(overrideTopic);
    }

    if (scopeMode === 'country' && !country.trim()) {
      setErrorToast('Please select or enter a country for country-wise data.');
      return;
    }
    const effectiveRegion = scopeMode === 'global' ? 'Global' : country.trim();

    setErrorToast(null);
    setTab('workspace');
    setSubTab('brief');

    if (sseRef.current) {
      sseRef.current.close();
      sseRef.current = null;
    }

    try {
      setIsRunning(true);
      setActiveRun(null);
      setClaims([]);
      setTraceEvents([]);

      const started = await startBriefRun({
        topic: targetTopic,
        region: effectiveRegion,
        time_range: timeRange.trim() || undefined,
        max_sources: 8,
        demo_mode: demoMode,
      });

      setActiveRunId(started.run_id);
      setTimeout(() => {
        workspaceRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }, 120);

      const es = new EventSource(started.stream_url);
      sseRef.current = es;

      es.addEventListener('trace', (e: MessageEvent) => {
        try {
          const evt: TraceEvent = JSON.parse(e.data);
          setTraceEvents((prev) =>
            prev.some((x) => x.event_id === evt.event_id) ? prev : [...prev, evt],
          );
        } catch {
          // ignore
        }
      });

      es.addEventListener('done', async (e: MessageEvent) => {
        es.close();
        sseRef.current = null;
        setIsRunning(false);
        try {
          const donePayload = JSON.parse(e.data);
          if (donePayload?.error?.message) {
            setErrorToast(donePayload.error.message);
          }
        } catch {
          // ignore
        }
        await loadRunDetails(started.run_id);
        loadHistory();
      });

      es.onerror = async () => {
        es.close();
        sseRef.current = null;
        setIsRunning(false);
        await loadRunDetails(started.run_id);
      };
    } catch (err) {
      setIsRunning(false);
      if (err instanceof ApiError) {
        setErrorToast(err.message);
      } else {
        setErrorToast(err instanceof Error ? err.message : 'Failed to start research run');
      }
    }
  };

  const handleDeleteRun = async (runId: string) => {
    try {
      await deleteBriefRun(runId);
      setHistory((prev) => prev.filter((item) => item.run_id !== runId));
      if (activeRunId === runId) {
        setActiveRun(null);
        setActiveRunId(null);
        setTraceEvents([]);
        setClaims([]);
      }
    } catch (err) {
      setErrorToast(err instanceof Error ? err.message : 'Failed to delete brief');
    }
  };

  const handleClearAllHistory = async () => {
    try {
      await clearAllHistory();
      setHistory([]);
      setConfirmClearAll(false);
      setActiveRun(null);
      setActiveRunId(null);
      setTraceEvents([]);
      setClaims([]);
    } catch (err) {
      setErrorToast(err instanceof Error ? err.message : 'Failed to clear history');
    }
  };

  useEffect(() => {
    return () => {
      sseRef.current?.close();
    };
  }, []);

  const currentSlide = HERO_SLIDES[heroSlide];

  return (
    <div className="min-h-screen flex flex-col bg-white dark:bg-[#14050D]">
      {/* HERO BANNER WITH FLOATING WHITE NAVBAR (matching reference structure) */}
      <section className="relative overflow-hidden hero-cherry-bg text-white pb-14 pt-6">
        {/* Subtle decorative network / molecular SVG backdrop */}
        <svg
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full opacity-20"
          viewBox="0 0 1200 500"
          preserveAspectRatio="xMidYMid slice"
        >
          <g stroke="#FFE0EB" strokeWidth="1.2" fill="none">
            <circle cx="150" cy="140" r="48" />
            <circle cx="290" cy="240" r="24" />
            <circle cx="980" cy="130" r="62" />
            <circle cx="1070" cy="310" r="34" />
            <circle cx="840" cy="360" r="20" />
            <line x1="190" y1="168" x2="270" y2="224" />
            <line x1="930" y1="168" x2="854" y2="344" />
            <line x1="1016" y1="180" x2="1058" y2="278" />
          </g>
        </svg>

        <div className="relative max-w-6xl mx-auto px-4 sm:px-6 space-y-10">
          {/* Floating White Navigation Box */}
          <header className="rounded-xl bg-white dark:bg-[#190610] text-[#2A0C1B] dark:text-[#FFE0EB] shadow-xl border border-[#FFE0EB]/60 dark:border-[#BE2C55]/30 px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
            <button
              type="button"
              onClick={() => setTab('workspace')}
              className="flex items-center gap-3 text-left"
            >
              <div className="w-9 h-9 rounded-full bg-[#FFE0EB] dark:bg-[#BE2C55]/25 border border-[#BE2C55]/30 flex items-center justify-center text-[#BE2C55] dark:text-[#FFE0EB]">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <div>
                <div className="font-bold text-sm tracking-tight text-[#2A0C1B] dark:text-white">
                  VeritasBrief
                </div>
                <div className="text-[11px] text-[#BE2C55] dark:text-[#FFE0EB]/75 font-medium">
                  Verified Market Intelligence
                </div>
              </div>
            </button>

            <nav className="flex items-center gap-1 sm:gap-5">
              <button
                type="button"
                onClick={() => setTab('workspace')}
                className={`text-[11px] font-bold uppercase tracking-wider px-2.5 py-1.5 rounded-lg transition-colors ${
                  tab === 'workspace'
                    ? 'text-[#BE2C55] bg-[#FFE0EB]/70 dark:bg-[#BE2C55]/25 dark:text-[#FFE0EB]'
                    : 'text-[#2A0C1B]/75 dark:text-[#FFE0EB]/75 hover:text-[#BE2C55]'
                }`}
              >
                Brief Studio
              </button>
              <button
                type="button"
                onClick={() => {
                  setTab('workspace');
                  workspaceRef.current?.scrollIntoView({ behavior: 'smooth' });
                }}
                className="hidden sm:inline-block text-[11px] font-bold uppercase tracking-wider px-2.5 py-1.5 rounded-lg text-[#2A0C1B]/75 dark:text-[#FFE0EB]/75 hover:text-[#BE2C55] transition-colors"
              >
                Research Output
              </button>
              <button
                type="button"
                onClick={() => setTab('history')}
                className={`text-[11px] font-bold uppercase tracking-wider px-2.5 py-1.5 rounded-lg transition-colors ${
                  tab === 'history'
                    ? 'text-[#BE2C55] bg-[#FFE0EB]/70 dark:bg-[#BE2C55]/25 dark:text-[#FFE0EB]'
                    : 'text-[#2A0C1B]/75 dark:text-[#FFE0EB]/75 hover:text-[#BE2C55]'
                }`}
              >
                History ({history.length})
              </button>

              <button
                type="button"
                onClick={() => setDark((d) => !d)}
                aria-label="Toggle dark mode"
                className="p-2 rounded-lg border border-[#FFE0EB] dark:border-[#BE2C55]/40 text-[#2A0C1B] dark:text-[#FFE0EB] hover:bg-[#FFF3F7] dark:hover:bg-[#2A0C1B] transition-colors"
              >
                {dark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
              </button>
            </nav>
          </header>

          {/* Centered Hero Headline + Search Generator */}
          <div className="text-center max-w-3xl mx-auto space-y-4 pt-2">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white/10 border border-[#FFE0EB]/25 text-[11px] font-semibold text-[#FFE0EB] tracking-wide">
              <FileCheck2 className="w-3.5 h-3.5 text-[#FFE0EB]" />
              {health?.gemini_configured
                ? `Live AI (${health.model}) · ${health.search_provider.toUpperCase()} Search`
                : 'Demo Mode Ready · Zero API Keys Needed'}
            </div>

            <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-white">
              {currentSlide.headline}
            </h1>
            <p className="text-sm sm:text-base text-[#FFE0EB]/90 max-w-2xl mx-auto leading-relaxed">
              {currentSlide.subtitle}
            </p>
          </div>

          {/* Centered Topic Form Card */}
          <div className="max-w-5xl mx-auto rounded-2xl bg-white/95 dark:bg-[#190610]/95 backdrop-blur p-4 sm:p-5 shadow-2xl border border-[#FFE0EB]/60 dark:border-[#BE2C55]/40 text-[#2A0C1B] dark:text-[#FFE0EB]">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleGenerate();
              }}
              className="grid grid-cols-1 md:grid-cols-12 gap-3"
            >
              <div className="md:col-span-5">
                <label
                  htmlFor="topic-input"
                  className="block text-[10px] font-bold uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB]/80 mb-1"
                >
                  Market Topic
                </label>
                <div className="relative">
                  <Search className="w-4 h-4 text-[#BE2C55]/70 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    id="topic-input"
                    type="text"
                    value={topic}
                    onChange={(e) => setTopic(e.target.value)}
                    placeholder={`e.g., ${currentSlide.example}`}
                    className="w-full rounded-xl border border-[#F8C6D8] dark:border-[#BE2C55]/40 bg-white dark:bg-[#14050D] pl-9 pr-3.5 py-2.5 text-sm text-[#2A0C1B] dark:text-white placeholder:text-[#2A0C1B]/40 dark:placeholder:text-[#FFE0EB]/40 focus:outline-none focus:ring-2 focus:ring-[#BE2C55]"
                  />
                </div>
              </div>

              <div className="md:col-span-3">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB]/80">
                    Data Scope
                  </span>
                  <div
                    role="group"
                    aria-label="Geographic data scope"
                    className="inline-flex rounded-md bg-[#FFE0EB]/70 dark:bg-[#2A0C1B] p-0.5 text-[10px] font-bold"
                  >
                    <button
                      type="button"
                      onClick={() => setScopeMode('global')}
                      className={`px-1.5 py-0.5 rounded transition-colors ${
                        scopeMode === 'global'
                          ? 'bg-[#BE2C55] text-white'
                          : 'text-[#2A0C1B]/70 dark:text-[#FFE0EB]/70'
                      }`}
                    >
                      Global
                    </button>
                    <button
                      type="button"
                      onClick={() => setScopeMode('country')}
                      className={`px-1.5 py-0.5 rounded transition-colors ${
                        scopeMode === 'country'
                          ? 'bg-[#BE2C55] text-white'
                          : 'text-[#2A0C1B]/70 dark:text-[#FFE0EB]/70'
                      }`}
                    >
                      Country-wise
                    </button>
                  </div>
                </div>
                {scopeMode === 'global' ? (
                  <div className="w-full rounded-xl border border-[#F8C6D8] dark:border-[#BE2C55]/40 bg-[#FFF3F7]/70 dark:bg-[#14050D] px-3 py-2.5 text-sm text-[#2A0C1B]/80 dark:text-[#FFE0EB]/85 flex items-center gap-2">
                    <Globe2 className="w-4 h-4 text-[#BE2C55] shrink-0" />
                    <span className="truncate">Global Market Data</span>
                  </div>
                ) : (
                  <>
                    <input
                      id="region-input"
                      type="text"
                      list="country-suggestions"
                      aria-label="Country name"
                      value={country}
                      onChange={(e) => setCountry(e.target.value)}
                      placeholder="Select or type country..."
                      className="w-full rounded-xl border border-[#F8C6D8] dark:border-[#BE2C55]/40 bg-white dark:bg-[#14050D] px-3 py-2.5 text-sm text-[#2A0C1B] dark:text-white focus:outline-none focus:ring-2 focus:ring-[#BE2C55]"
                    />
                    <datalist id="country-suggestions">
                      {COUNTRY_OPTIONS.map((c) => (
                        <option key={c} value={c} />
                      ))}
                    </datalist>
                  </>
                )}
              </div>

              <div className="md:col-span-2">
                <label
                  htmlFor="timerange-input"
                  className="block text-[10px] font-bold uppercase tracking-wider text-[#BE2C55] dark:text-[#FFE0EB]/80 mb-1"
                >
                  Time Range
                </label>
                <select
                  id="timerange-input"
                  value={timeRange}
                  onChange={(e) => setTimeRange(e.target.value)}
                  className="w-full rounded-xl border border-[#F8C6D8] dark:border-[#BE2C55]/40 bg-white dark:bg-[#14050D] px-3 py-2.5 text-sm text-[#2A0C1B] dark:text-white focus:outline-none focus:ring-2 focus:ring-[#BE2C55]"
                >
                  <option value="2024-2026 Current">2024–2026 Current</option>
                  <option value="Last 12 Months">Last 12 Months</option>
                  <option value="Historical Context">Include Historical (&gt;5y)</option>
                </select>
              </div>

              <div className="md:col-span-2 flex items-end">
                <button
                  type="submit"
                  disabled={isRunning}
                  className="w-full inline-flex items-center justify-center gap-2 rounded-xl bg-[#BE2C55] hover:bg-[#9E2145] text-white font-semibold text-sm px-4 py-2.5 shadow-md transition-colors disabled:opacity-50"
                >
                  <Sparkles className="w-4 h-4" />
                  {isRunning ? 'Running...' : 'Generate Brief'}
                </button>
              </div>
            </form>

            <div className="flex flex-wrap items-center justify-between gap-2 mt-3 pt-2.5 border-t border-[#FFE0EB] dark:border-[#BE2C55]/25">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-semibold text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60">
                  Quick topics:
                </span>
                {HERO_SLIDES.map((s) => (
                  <button
                    key={s.example}
                    type="button"
                    disabled={isRunning}
                    onClick={() => handleGenerate(s.example)}
                    className="px-2.5 py-0.5 rounded-full text-xs font-medium bg-[#FFE0EB] hover:bg-[#BE2C55] text-[#2A0C1B] hover:text-white dark:bg-[#2A0C1B] dark:text-[#FFE0EB] dark:hover:bg-[#BE2C55] transition-colors disabled:opacity-50"
                  >
                    {s.example}
                  </button>
                ))}
              </div>

              <label className="inline-flex items-center gap-2 text-xs font-medium text-[#2A0C1B] dark:text-[#FFE0EB] cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={demoMode}
                  onChange={(e) => setDemoMode(e.target.checked)}
                  className="rounded border-[#BE2C55] text-[#BE2C55] focus:ring-[#BE2C55]"
                />
                <span>Demo Mode (cached dataset)</span>
              </label>
            </div>
          </div>

          {/* 3 Carousel Indicator Dots (matching reference hero bottom) */}
          <div className="flex items-center justify-center gap-2.5 pt-1">
            {HERO_SLIDES.map((_, idx) => (
              <button
                key={idx}
                type="button"
                aria-label={`Hero slide ${idx + 1}`}
                onClick={() => setHeroSlide(idx)}
                className={`h-2.5 rounded-full transition-all ${
                  heroSlide === idx
                    ? 'w-7 bg-[#FFE0EB]'
                    : 'w-2.5 bg-white/40 hover:bg-[#FFE0EB]/75'
                }`}
              />
            ))}
          </div>
        </div>
      </section>

      {/* Friendly Toast */}
      {errorToast && (
        <div role="alert" className="max-w-6xl mx-auto w-full px-4 sm:px-6 pt-6">
          <div className="rounded-xl border border-[#BE2C55]/40 bg-[#FFE0EB] dark:bg-[#2A0C1B] px-4 py-3 flex items-center justify-between gap-3 text-xs text-[#2A0C1B] dark:text-[#FFE0EB] shadow-sm">
            <div className="flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-[#BE2C55]" />
              <span>{errorToast}</span>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {topic.trim() && (
                <button
                  type="button"
                  onClick={() => handleGenerate()}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#BE2C55] text-white font-semibold hover:bg-[#9E2145]"
                >
                  <RefreshCw className="w-3 h-3" /> Retry
                </button>
              )}
              <button
                type="button"
                onClick={() => setErrorToast(null)}
                aria-label="Dismiss error"
                className="p-1 hover:opacity-75"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* 4-COLUMN WHITE PILLAR / QUICK-START CARDS (matching reference middle strip) */}
      {tab === 'workspace' && (
        <section className="bg-white dark:bg-[#14050D] py-12 border-b border-[#FFE0EB] dark:border-[#BE2C55]/20">
          <div className="max-w-6xl mx-auto px-4 sm:px-6">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-5">
              {FEATURE_CARDS.map((card) => {
                const Icon = card.icon;
                return (
                  <div
                    key={card.title}
                    className="rounded-2xl border border-[#FFE0EB] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] p-6 text-center flex flex-col items-center justify-between shadow-sm hover:shadow-md hover:border-[#BE2C55]/60 transition-all"
                  >
                    <div className="space-y-3 flex flex-col items-center">
                      <div className="w-12 h-12 rounded-2xl bg-[#FFF3F7] dark:bg-[#2A0C1B] border border-[#FFE0EB] dark:border-[#BE2C55]/30 flex items-center justify-center text-[#BE2C55] dark:text-[#FFE0EB]">
                        <Icon className="w-6 h-6" strokeWidth={1.75} />
                      </div>
                      <h2 className="text-base font-bold text-[#2A0C1B] dark:text-white">
                        {card.title}
                      </h2>
                      <p className="text-xs leading-relaxed text-[#2A0C1B]/65 dark:text-[#FFE0EB]/70">
                        {card.description}
                      </p>
                    </div>

                    <button
                      type="button"
                      disabled={isRunning}
                      onClick={() => handleGenerate(card.topic)}
                      className="mt-5 px-4 py-1.5 rounded-lg text-xs font-semibold bg-[#FFE0EB] hover:bg-[#BE2C55] text-[#2A0C1B] hover:text-white dark:bg-[#2A0C1B] dark:text-[#FFE0EB] dark:hover:bg-[#BE2C55] transition-colors disabled:opacity-50"
                    >
                      Generate Brief
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      )}

      {/* LOWER CAROUSEL-PINK TINTED SECTION: WORKSPACE OR LATEST BRIEFS / HISTORY */}
      <main
        ref={workspaceRef}
        className="flex-1 bg-[#FFF3F7] dark:bg-[#1D0813] py-10"
      >
        <div className="max-w-6xl mx-auto px-4 sm:px-6 space-y-6">
          {tab === 'history' ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold text-[#2A0C1B] dark:text-white">
                    Brief Archive
                  </h2>
                  <p className="text-xs text-[#2A0C1B]/65 dark:text-[#FFE0EB]/70">
                    Every generated brief persists its evidence pages, deterministic claim ledger, and execution trace.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={loadHistory}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#F8C6D8] dark:border-[#BE2C55]/40 bg-white dark:bg-[#190610] text-xs font-semibold text-[#2A0C1B] dark:text-[#FFE0EB] hover:bg-[#FFE0EB] transition-colors"
                  >
                    <RefreshCw className="w-3.5 h-3.5" /> Refresh
                  </button>
                  {history.length > 0 && !confirmClearAll && (
                    <button
                      type="button"
                      onClick={() => setConfirmClearAll(true)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl border border-[#BE2C55]/40 bg-white dark:bg-[#190610] text-xs font-semibold text-[#BE2C55] dark:text-[#FFE0EB] hover:bg-[#BE2C55] hover:text-white transition-colors"
                    >
                      <Trash2 className="w-3.5 h-3.5" /> Clear All
                    </button>
                  )}
                  {confirmClearAll && (
                    <div className="inline-flex items-center gap-1.5 bg-[#FFE0EB] dark:bg-[#2A0C1B] border border-[#BE2C55] rounded-xl px-2.5 py-1">
                      <span className="text-xs font-semibold text-[#2A0C1B] dark:text-[#FFE0EB]">
                        Delete all {history.length}?
                      </span>
                      <button
                        type="button"
                        onClick={handleClearAllHistory}
                        className="px-2 py-0.5 rounded-lg bg-[#BE2C55] text-white text-xs font-semibold hover:bg-[#9E2145]"
                      >
                        Confirm
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmClearAll(false)}
                        className="px-2 py-0.5 rounded-lg text-xs font-medium text-[#2A0C1B] dark:text-[#FFE0EB] hover:underline"
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              </div>
              <HistoryView
                items={history}
                loading={historyLoading}
                onSelectRun={async (runId) => {
                  setTab('workspace');
                  await loadRunDetails(runId);
                }}
                onDeleteRun={handleDeleteRun}
                onError={(msg) => setErrorToast(msg)}
              />
            </div>
          ) : isRunning || traceEvents.length > 0 || activeRun ? (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
              <div className="lg:col-span-4 lg:sticky lg:top-6">
                <TimelinePanel events={traceEvents} isRunning={isRunning} />
              </div>

              <div className="lg:col-span-8 space-y-4">
                {isRunning && !activeRun?.brief && (
                  <div className="rounded-2xl border border-[#F8C6D8] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] p-8 space-y-4">
                    <div className="h-7 w-2/3 bg-[#FFE0EB]/60 dark:bg-[#2A0C1B] rounded-lg animate-pulse" />
                    <div className="h-20 bg-[#FFE0EB]/60 dark:bg-[#2A0C1B] rounded-xl animate-pulse" />
                    <div className="grid grid-cols-3 gap-3">
                      <div className="h-24 bg-[#FFE0EB]/60 dark:bg-[#2A0C1B] rounded-xl animate-pulse" />
                      <div className="h-24 bg-[#FFE0EB]/60 dark:bg-[#2A0C1B] rounded-xl animate-pulse" />
                      <div className="h-24 bg-[#FFE0EB]/60 dark:bg-[#2A0C1B] rounded-xl animate-pulse" />
                    </div>
                    <div className="h-36 bg-[#FFE0EB]/60 dark:bg-[#2A0C1B] rounded-xl animate-pulse" />
                  </div>
                )}

                {activeRun?.brief && activeRunId && (
                  <>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => setSubTab('brief')}
                        className={`px-4 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
                          subTab === 'brief'
                            ? 'bg-[#BE2C55] text-white shadow-sm'
                            : 'bg-white dark:bg-[#190610] border border-[#F8C6D8] dark:border-[#BE2C55]/30 text-[#2A0C1B] dark:text-[#FFE0EB]'
                        }`}
                      >
                        One-Page Analyst Brief
                      </button>
                      <button
                        type="button"
                        onClick={() => setSubTab('ledger')}
                        className={`px-4 py-1.5 rounded-xl text-xs font-semibold transition-colors ${
                          subTab === 'ledger'
                            ? 'bg-[#BE2C55] text-white shadow-sm'
                            : 'bg-white dark:bg-[#190610] border border-[#F8C6D8] dark:border-[#BE2C55]/30 text-[#2A0C1B] dark:text-[#FFE0EB]'
                        }`}
                      >
                        Fact-Check Ledger ({claims.length} claims)
                      </button>
                    </div>

                    {subTab === 'brief' ? (
                      <BriefDocument
                        runId={activeRunId}
                        brief={activeRun.brief}
                        claims={claims}
                        demoMode={activeRun.demo_mode}
                        onExportError={(msg) => setErrorToast(msg)}
                      />
                    ) : (
                      <FactCheckPanel claims={claims} />
                    )}
                  </>
                )}
              </div>
            </div>
          ) : (
            /* 3-Column "Latest Verified Briefs" section matching reference image bottom band */
            <div className="space-y-5">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-[#2A0C1B] dark:text-white">
                  {history.length > 0 ? 'Latest Verified Briefs' : 'How Verification Works'}
                </h2>
                {history.length > 0 && (
                  <button
                    type="button"
                    onClick={() => setTab('history')}
                    className="text-xs font-semibold text-[#BE2C55] dark:text-[#FFE0EB] hover:underline inline-flex items-center gap-1"
                  >
                    View all archive <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>

              {history.length > 0 ? (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                  {history.slice(0, 3).map((item) => (
                    <button
                      key={item.run_id}
                      type="button"
                      onClick={() => loadRunDetails(item.run_id)}
                      className="text-left rounded-2xl border border-[#F8C6D8] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] overflow-hidden shadow-sm hover:shadow-md hover:border-[#BE2C55] transition-all flex flex-col justify-between group"
                    >
                      <div className="h-28 hero-cherry-bg p-4 flex flex-col justify-between">
                        <span className="inline-flex items-center gap-1 w-fit px-2 py-0.5 rounded-full text-[10px] font-semibold bg-[#FFE0EB] text-[#2A0C1B]">
                          <ShieldCheck className="w-3 h-3 text-[#BE2C55]" />
                          {item.fact_check_summary
                            ? `${item.fact_check_summary.verified}/${item.fact_check_summary.claims_extracted} Verified`
                            : item.status}
                        </span>
                        <span className="text-xs font-medium text-[#FFE0EB]/90 truncate">
                          {item.source_count} cited sources · {item.demo_mode ? 'Demo' : 'Live'}
                        </span>
                      </div>
                      <div className="p-4 space-y-1.5">
                        <div className="font-bold text-sm text-[#BE2C55] dark:text-[#FFE0EB] group-hover:underline line-clamp-2">
                          {item.title || item.topic}
                        </div>
                        <div className="text-[11px] text-[#2A0C1B]/60 dark:text-[#FFE0EB]/60">
                          {new Date(item.created_at).toLocaleString()}
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                  {[
                    {
                      icon: Search,
                      title: '1. Multi-Source Discovery',
                      body: 'Plans 4–6 sub-questions, queries live search or cached demo evidence, and enforces Tier 1/2 source discipline.',
                    },
                    {
                      icon: ShieldCheck,
                      title: '2. Deterministic Verification',
                      body: 'Checks every numeric claim, unit, and period against a verbatim quote (<=40 words) stored in SQLite.',
                    },
                    {
                      icon: GitCompare,
                      title: '3. Conflict Check & 1-Page PDF',
                      body: 'Surfaces >10% source disagreements side-by-side and enforces citation backing on every number before A4 PDF export.',
                    },
                  ].map((step) => {
                    const StepIcon = step.icon;
                    return (
                      <div
                        key={step.title}
                        className="rounded-2xl border border-[#F8C6D8] dark:border-[#BE2C55]/30 bg-white dark:bg-[#190610] overflow-hidden shadow-sm"
                      >
                        <div className="h-24 hero-cherry-bg flex items-center justify-center">
                          <StepIcon className="w-8 h-8 text-[#FFE0EB]" />
                        </div>
                        <div className="p-4 space-y-1">
                          <h3 className="text-sm font-bold text-[#BE2C55] dark:text-[#FFE0EB]">
                            {step.title}
                          </h3>
                          <p className="text-xs text-[#2A0C1B]/70 dark:text-[#FFE0EB]/75 leading-relaxed">
                            {step.body}
                          </p>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
