import React, { useEffect, useState } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { FlaskConical, Loader2, Play } from 'lucide-react';
import { apiRequest } from '../services/api';
import { EmptyState, ErrorBanner, LoadingState } from '../components/ui';
import { categoryLabel, formatDateTime } from '../utils/format';
import type { EvaluationResult } from '../types';

interface MemAnalytics {
  creation_over_time: Array<{ date: string; count: number }>;
  update_frequency: Array<{ date: string; updates: number }>;
  by_category: Array<{ category: string; count: number }>;
  by_status: Array<{ status: string; count: number }>;
  contradiction_stats: Array<{ status: string; count: number }>;
  most_accessed_entities: Array<{ entity: string; score: number }>;
}

interface RetAnalytics {
  total_queries: number;
  success_rate: number;
  avg_latency_ms: number;
  avg_results: number;
  source_breakdown: { vector_hits: number; bm25_hits: number; graph_hits: number };
  over_time: Array<{ date: string; queries: number; avg_latency_ms: number; avg_results: number }>;
}

export function AnalyticsPage() {
  const [memData, setMemData] = useState<MemAnalytics | null>(null);
  const [retData, setRetData] = useState<RetAnalytics | null>(null);
  const [evalRes, setEvalRes] = useState<EvaluationResult | null>(null);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);
  const [error, setError] = useState('');

  const load = async (cat = categoryFilter) => {
    setLoading(true);
    setError('');
    try {
      const [m, r, ev] = await Promise.all([
        apiRequest<MemAnalytics>(`/api/analytics/memories${cat ? `?category=${encodeURIComponent(cat)}` : ''}`),
        apiRequest<RetAnalytics>('/api/analytics/retrieval'),
        apiRequest<{ latest: EvaluationResult | null }>('/api/evaluation/latest'),
      ]);
      setMemData(m);
      setRetData(r);
      setEvalRes(ev.latest);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load analytics.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load(categoryFilter);
  }, [categoryFilter]);

  const handleRunEval = async () => {
    setEvaluating(true);
    setError('');
    try {
      const res = await apiRequest<EvaluationResult>('/api/evaluation/run', { method: 'POST' });
      setEvalRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evaluation run failed.');
    } finally {
      setEvaluating(false);
    }
  };

  const compareChart = evalRes
    ? [
        { metric: 'Precision', 'Vector-Only RAG': Math.round((evalRes.metrics_vector_only.precision || 0) * 100), MemoryRAG: Math.round((evalRes.metrics_memoryrag.precision || 0) * 100) },
        { metric: 'Recall', 'Vector-Only RAG': Math.round((evalRes.metrics_vector_only.recall || 0) * 100), MemoryRAG: Math.round((evalRes.metrics_memoryrag.recall || 0) * 100) },
        { metric: 'Relevance', 'Vector-Only RAG': Math.round((evalRes.metrics_vector_only.context_relevance || 0) * 100), MemoryRAG: Math.round((evalRes.metrics_memoryrag.context_relevance || 0) * 100) },
        { metric: 'Faithfulness', 'Vector-Only RAG': Math.round((evalRes.metrics_vector_only.answer_faithfulness || 0) * 100), MemoryRAG: Math.round((evalRes.metrics_memoryrag.answer_faithfulness || 0) * 100) },
        { metric: 'Temporal Acc', 'Vector-Only RAG': Math.round((evalRes.metrics_vector_only.temporal_accuracy || 0) * 100), MemoryRAG: Math.round((evalRes.metrics_memoryrag.temporal_accuracy || 0) * 100) },
        { metric: 'Contradiction', 'Vector-Only RAG': Math.round((evalRes.metrics_vector_only.contradiction_accuracy || 0) * 100), MemoryRAG: Math.round((evalRes.metrics_memoryrag.contradiction_accuracy || 0) * 100) },
      ]
    : [];

  if (loading) return <div className="h-full overflow-y-auto p-6"><LoadingState label="Computing analytics from database..." /></div>;

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-7xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-zinc-100">Memory Analytics & Evaluation</h1>
            <p className="text-xs text-zinc-500">All charts and benchmark metrics are computed dynamically — nothing is hardcoded.</p>
          </div>
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-lg border border-[#24242d] bg-[#0c0c10] px-3 py-1.5 text-xs text-zinc-300"
          >
            <option value="">All categories</option>
            {['preference', 'fact', 'project', 'technical_decision', 'goal', 'learning_interest', 'event', 'relationship'].map((c) => (
              <option key={c} value={c}>{categoryLabel(c)}</option>
            ))}
          </select>
        </div>

        {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

        {/* Retrieval KPIs */}
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <div className="text-[11px] text-zinc-500">Total Retrieval Queries</div>
            <div className="mt-1 font-mono text-2xl font-semibold text-zinc-100">{retData?.total_queries ?? 0}</div>
          </div>
          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <div className="text-[11px] text-zinc-500">Retrieval Success Rate</div>
            <div className="mt-1 font-mono text-2xl font-semibold text-emerald-400">
              {Math.round((retData?.success_rate ?? 0) * 100)}%
            </div>
          </div>
          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <div className="text-[11px] text-zinc-500">Avg Retrieval Latency</div>
            <div className="mt-1 font-mono text-2xl font-semibold text-zinc-100">{retData?.avg_latency_ms ?? 0} ms</div>
          </div>
          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <div className="text-[11px] text-zinc-500">Avg Memories / Query</div>
            <div className="mt-1 font-mono text-2xl font-semibold text-[#5ea8ff]">{retData?.avg_results ?? 0}</div>
          </div>
        </div>

        {/* Analytics Charts */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <h2 className="mb-3 text-xs font-medium text-zinc-200">Memory Creation Over Time</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={memData?.creation_over_time || []}>
                  <CartesianGrid stroke="#1c1c23" strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: '#71717a', fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                  <YAxis tick={{ fill: '#71717a', fontSize: 10 }} allowDecimals={false} />
                  <Tooltip contentStyle={{ backgroundColor: '#111116', border: '1px solid #262630', borderRadius: 8, fontSize: 12 }} />
                  <Bar dataKey="count" name="Memories Created" fill="#5ea8ff" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <h2 className="mb-3 text-xs font-medium text-zinc-200">Retrieval Latency & Volume</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={retData?.over_time || []}>
                  <CartesianGrid stroke="#1c1c23" strokeDasharray="3 3" />
                  <XAxis dataKey="date" tick={{ fill: '#71717a', fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                  <YAxis tick={{ fill: '#71717a', fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#111116', border: '1px solid #262630', borderRadius: 8, fontSize: 12 }} />
                  <Line type="monotone" dataKey="avg_latency_ms" name="Avg Latency (ms)" stroke="#34d399" strokeWidth={2} />
                  <Line type="monotone" dataKey="queries" name="Queries" stroke="#5ea8ff" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <h2 className="mb-3 text-xs font-medium text-zinc-200">Most Accessed Entities</h2>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={memData?.most_accessed_entities || []} layout="vertical">
                  <CartesianGrid stroke="#1c1c23" strokeDasharray="3 3" horizontal={false} />
                  <XAxis type="number" tick={{ fill: '#71717a', fontSize: 10 }} allowDecimals={false} />
                  <YAxis type="category" dataKey="entity" tick={{ fill: '#a1a1aa', fontSize: 10 }} width={110} />
                  <Tooltip contentStyle={{ backgroundColor: '#111116', border: '1px solid #262630', borderRadius: 8, fontSize: 12 }} />
                  <Bar dataKey="score" name="Access Score" fill="#34d399" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <h2 className="mb-3 text-xs font-medium text-zinc-200">Memory States & Contradiction Breakdown</h2>
            <div className="grid grid-cols-2 gap-3 pt-2">
              <div className="space-y-1.5">
                <div className="text-[10px] uppercase tracking-wide text-zinc-500">By State</div>
                {(memData?.by_status || []).map((s) => (
                  <div key={s.status} className="flex items-center justify-between rounded-md border border-[#1c1c23] bg-[#09090c] px-2.5 py-1.5 text-xs">
                    <span className="capitalize text-zinc-300">{s.status}</span>
                    <span className="font-mono text-zinc-100">{s.count}</span>
                  </div>
                ))}
              </div>
              <div className="space-y-1.5">
                <div className="text-[10px] uppercase tracking-wide text-zinc-500">Contradictions</div>
                {(memData?.contradiction_stats || []).length === 0 ? (
                  <p className="text-xs text-zinc-500">None recorded.</p>
                ) : (
                  memData?.contradiction_stats.map((s) => (
                    <div key={s.status} className="flex items-center justify-between rounded-md border border-[#1c1c23] bg-[#09090c] px-2.5 py-1.5 text-xs">
                      <span className="text-zinc-300">{s.status.replace(/_/g, ' ')}</span>
                      <span className="font-mono text-zinc-100">{s.count}</span>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Live Evaluation Benchmark */}
        <div className="rounded-xl border border-[#23232c] bg-[#0c0c10] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2.5">
              <FlaskConical className="h-4 w-4 text-[#5ea8ff]" />
              <div>
                <h2 className="text-sm font-semibold text-zinc-100">Evaluation Lab — Vector-Only RAG vs Full MemoryRAG</h2>
                <p className="text-[11px] text-zinc-500">
                  Executes the real retrieval & contradiction pipeline in an isolated sandbox and reports measured results only.
                </p>
              </div>
            </div>
            <button
              onClick={handleRunEval}
              disabled={evaluating}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#5ea8ff] px-3.5 py-1.5 text-xs font-medium text-[#070709] hover:opacity-90 disabled:opacity-50"
            >
              {evaluating ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              {evaluating ? 'Running Live Eval...' : 'Run Evaluation'}
            </button>
          </div>

          {!evalRes ? (
            <EmptyState
              icon={<FlaskConical className="h-6 w-6" />}
              title="No evaluation run yet"
              description="Click 'Run Evaluation' to benchmark Vector-Only RAG against the full hybrid MemoryRAG pipeline live."
            />
          ) : (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-3 text-[11px] text-zinc-400">
                <span className="rounded border border-[#252530] bg-[#131318] px-2 py-0.5 font-mono">{evalRes.run_mode}</span>
                <span>{evalRes.dataset_size} retrieval queries</span>
                <span>Measured: {formatDateTime(evalRes.created_at)}</span>
                <span className="ml-auto font-mono text-zinc-300">
                  Avg Latency — Vector: {evalRes.metrics_vector_only.avg_latency_ms}ms · MemoryRAG: {evalRes.metrics_memoryrag.avg_latency_ms}ms
                </span>
              </div>

              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={compareChart}>
                    <CartesianGrid stroke="#1c1c23" strokeDasharray="3 3" />
                    <XAxis dataKey="metric" tick={{ fill: '#a1a1aa', fontSize: 11 }} />
                    <YAxis domain={[0, 100]} tick={{ fill: '#71717a', fontSize: 10 }} unit="%" />
                    <Tooltip contentStyle={{ backgroundColor: '#111116', border: '1px solid #262630', borderRadius: 8, fontSize: 12 }} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="Vector-Only RAG" fill="#52525b" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="MemoryRAG" fill="#5ea8ff" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
