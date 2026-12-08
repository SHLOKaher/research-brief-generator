import type {
  ClaimRecord,
  ErrorPayload,
  HealthResponse,
  RunHistoryItem,
  RunRecord,
} from './types';

export class ApiError extends Error {
  code: string;
  details?: Record<string, unknown>;

  constructor(payload: ErrorPayload, status?: number) {
    super(payload.message || `Request failed (${status})`);
    this.code = payload.code || 'API_ERROR';
    this.details = payload.details;
  }
}

async function parseError(resp: Response): Promise<ApiError> {
  try {
    const data = await resp.json();
    if (data && typeof data.message === 'string') {
      return new ApiError(data, resp.status);
    }
  } catch {
    // ignore
  }
  return new ApiError({ code: `HTTP_${resp.status}`, message: resp.statusText || 'Request failed' }, resp.status);
}

export async function fetchHealth(): Promise<HealthResponse> {
  const resp = await fetch('/api/health');
  if (!resp.ok) throw await parseError(resp);
  return resp.json();
}

export async function startBriefRun(body: {
  topic: string;
  region?: string;
  time_range?: string;
  max_sources?: number;
  demo_mode?: boolean;
}): Promise<{ run_id: string; status: string; demo_mode: boolean; stream_url: string }> {
  const resp = await fetch('/api/briefs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!resp.ok) throw await parseError(resp);
  return resp.json();
}

export async function fetchRun(runId: string): Promise<RunRecord> {
  const resp = await fetch(`/api/briefs/${encodeURIComponent(runId)}`);
  if (!resp.ok) throw await parseError(resp);
  return resp.json();
}

export async function fetchClaims(runId: string): Promise<{ run_id: string; claims: ClaimRecord[] }> {
  const resp = await fetch(`/api/briefs/${encodeURIComponent(runId)}/claims`);
  if (!resp.ok) throw await parseError(resp);
  return resp.json();
}

export async function fetchHistory(): Promise<{ items: RunHistoryItem[] }> {
  const resp = await fetch('/api/briefs');
  if (!resp.ok) throw await parseError(resp);
  return resp.json();
}

export async function deleteBriefRun(runId: string): Promise<{ deleted: boolean; run_id: string }> {
  const resp = await fetch(`/api/briefs/${encodeURIComponent(runId)}`, {
    method: 'DELETE',
  });
  if (!resp.ok) throw await parseError(resp);
  return resp.json();
}

export async function clearAllHistory(): Promise<{ deleted_count: number }> {
  const resp = await fetch('/api/briefs', {
    method: 'DELETE',
  });
  if (!resp.ok) throw await parseError(resp);
  return resp.json();
}

export function getExportUrl(runId: string, format: 'pdf' | 'md' | 'json'): string {
  return `/api/briefs/${encodeURIComponent(runId)}/export?format=${format}`;
}

export async function downloadExport(
  runId: string,
  format: 'pdf' | 'md' | 'json',
  fallbackBaseName = 'research-brief',
): Promise<void> {
  const resp = await fetch(getExportUrl(runId, format));
  if (!resp.ok) throw await parseError(resp);

  const blob = await resp.blob();
  const disposition = resp.headers.get('content-disposition') || '';
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const filename = match?.[1] || `${fallbackBaseName}.${format}`;

  const objectUrl = URL.createObjectURL(blob);
  try {
    const link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
  } finally {
    setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
  }
}
