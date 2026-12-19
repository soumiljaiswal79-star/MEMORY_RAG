import React, { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  Clock,
  Database,
  MessageSquare,
  Network,
  Sparkles,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { apiRequest } from '../services/api';
import { CategoryBadge, DemoBadge, EmptyState, ErrorBanner, LoadingState, StatusBadge } from '../components/ui';
import { categoryLabel, formatDate } from '../utils/format';
import { useAuth } from '../contexts/AuthContext';
import type { NavKey } from '../components/AppShell';

interface OverviewData {
  counts: {
    total_memories: number;
    active_memories: number;
    historical_memories: number;
    total_conversations: number;
    entities_identified: number;
    graph_nodes: number;
    graph_connections: number;
    contradictions_total: number;
    contradictions_open: number;
    retrieval_activity: number;
  };
  categories: Array<{ category: string; count: number }>;
  timeline: Array<{ date: string; memories: number; retrievals: number }>;
  recent_memories: Array<{ memory_id: string; content: string; category: string; status: string; importance_score: number; is_demo: boolean; updated_at: string }>;
  frequently_retrieved: Array<{ memory_id: string; content: string; category: string; access_count: number; importance_score: number }>;
  recent_conversations: Array<{ id: string; title: string; message_count: number; is_demo: boolean; updated_at: string }>;
}

export function OverviewPage({ onNavigate, onOpenConversation }: { onNavigate: (k: NavKey) => void; onOpenConversation: (id: string) => void }) {
  const { integrations } = useAuth();
  const [data, setData] = useState<OverviewData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [seeding, setSeeding] = useState(false);

  const load = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await apiRequest<OverviewData>('/api/analytics/overview');
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load overview.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSeedDemo = async () => {
    setSeeding(true);
    try {
      await apiRequest('/api/demo/seed', { method: 'POST' });
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to seed demo data.');
    } finally {
      setSeeding(false);
    }
  };

  if (loading) return <div className="h-full overflow-y-auto p-6"><LoadingState label="Loading memory overview..." /></div>;

  const c = data?.counts;
  const kpis = [
    { label: 'Total Memories', value: c?.total_memories ?? 0, sub: `${c?.active_memories ?? 0} active · ${c?.historical_memories ?? 0} historical`, icon: <Database className="h-4 w-4" /> },
    { label: 'Conversations', value: c?.total_conversations ?? 0, sub: 'Persisted cross-session', icon: <MessageSquare className="h-4 w-4" /> },
    { label: 'Entities Identified', value: c?.entities_identified ?? 0, sub: `${c?.graph_connections ?? 0} graph connections`, icon: <Network className="h-4 w-4" /> },
    { label: 'Contradictions', value: c?.contradictions_total ?? 0, sub: `${c?.contradictions_open ?? 0} open for review`, icon: <AlertTriangle className={`h-4 w-4 ${(c?.contradictions_open ?? 0) > 0 ? 'text-amber-400' : ''}`} /> },
    { label: 'Retrieval Activity', value: c?.retrieval_activity ?? 0, sub: 'Hybrid BM25 + vector runs', icon: <Activity className="h-4 w-4" /> },
  ];

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-7xl space-y-6 p-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-zinc-100">Overview</h1>
            <p className="text-xs text-zinc-500">Live counts queried directly from the persistent database.</p>
          </div>
          <div className="flex items-center gap-2">
            {(c?.total_memories ?? 0) === 0 && (
              <button
                onClick={handleSeedDemo}
                disabled={seeding}
                className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/15"
              >
                <Sparkles className="h-3.5 w-3.5" />
                {seeding ? 'Loading...' : 'Load Demo Data'}
              </button>
            )}
            <button
              onClick={() => onNavigate('chat')}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#5ea8ff] px-3 py-1.5 text-xs font-medium text-[#070709] hover:opacity-90"
            >
              Start Chat
              <ArrowUpRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

        {/* Integration honesty strip */}
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-[#1e1e25] bg-[#0b0b0e] px-3.5 py-2.5">
          <span className="text-[11px] font-medium text-zinc-400">Runtime services:</span>
          {Object.values(integrations).map((comp) => (
            <span
              key={comp.name}
              title={comp.detail}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] ${
                comp.mode === 'real'
                  ? 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400'
                  : 'border-amber-500/20 bg-amber-500/10 text-amber-300'
              }`}
            >
              <span className={`h-1.5 w-1.5 rounded-full ${comp.mode === 'real' ? 'bg-emerald-400' : 'bg-amber-400'}`} />
              {comp.name}: {comp.mode}
            </span>
          ))}
        </div>

        {/* KPI Grid */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {kpis.map((kpi, idx) => (
            <motion.div
              key={kpi.label}
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.2, delay: idx * 0.03 }}
              className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4"
            >
              <div className="flex items-center justify-between text-zinc-500">
                <span className="text-[11px] font-medium uppercase tracking-wide">{kpi.label}</span>
                {kpi.icon}
              </div>
              <div className="mt-2 font-mono text-2xl font-semibold text-zinc-100">{kpi.value}</div>
              <div className="mt-1 text-[11px] text-zinc-500">{kpi.sub}</div>
            </motion.div>
          ))}
        </div>

        {/* Charts */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4 lg:col-span-2">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-medium text-zinc-200">Memory & Retrieval Activity Timeline</h2>
              <span className="text-[11px] text-zinc-500">Last 14 active days</span>
            </div>
            {(data?.timeline.length ?? 0) === 0 ? (
              <EmptyState icon={<Activity className="h-6 w-6" />} title="No activity yet" description="Send a chat message or load demo data to populate the timeline." />
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={data?.timeline}>
                    <defs>
                      <linearGradient id="memGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#5ea8ff" stopOpacity={0.28} />
                        <stop offset="95%" stopColor="#5ea8ff" stopOpacity={0} />
                      </linearGradient>
                      <linearGradient id="retGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#34d399" stopOpacity={0.22} />
                        <stop offset="95%" stopColor="#34d399" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid stroke="#1c1c23" strokeDasharray="3 3" />
                    <XAxis dataKey="date" tick={{ fill: '#71717a', fontSize: 10 }} tickFormatter={(v) => String(v).slice(5)} />
                    <YAxis tick={{ fill: '#71717a', fontSize: 10 }} allowDecimals={false} />
                    <Tooltip contentStyle={{ backgroundColor: '#111116', border: '1px solid #262630', borderRadius: 8, fontSize: 12 }} />
                    <Area type="monotone" dataKey="memories" name="Memories Created" stroke="#5ea8ff" fill="url(#memGrad)" strokeWidth={1.8} />
                    <Area type="monotone" dataKey="retrievals" name="Retrievals" stroke="#34d399" fill="url(#retGrad)" strokeWidth={1.8} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <h2 className="mb-3 text-xs font-medium text-zinc-200">Category Distribution</h2>
            {(data?.categories.length ?? 0) === 0 ? (
              <EmptyState icon={<Database className="h-6 w-6" />} title="No categories" description="Categories appear as memories are extracted." />
            ) : (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data?.categories.map((x) => ({ ...x, label: categoryLabel(x.category) }))} layout="vertical">
                    <CartesianGrid stroke="#1c1c23" strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" tick={{ fill: '#71717a', fontSize: 10 }} allowDecimals={false} />
                    <YAxis type="category" dataKey="label" tick={{ fill: '#a1a1aa', fontSize: 10 }} width={105} />
                    <Tooltip contentStyle={{ backgroundColor: '#111116', border: '1px solid #262630', borderRadius: 8, fontSize: 12 }} />
                    <Bar dataKey="count" fill="#5ea8ff" radius={[0, 4, 4, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </div>
        </div>

        {/* Lower panels */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-medium text-zinc-200">Recent & Updated Memories</h2>
              <button onClick={() => onNavigate('memories')} className="text-[11px] text-[#5ea8ff] hover:underline">
                View all
              </button>
            </div>
            <div className="space-y-2.5">
              {(data?.recent_memories || []).length === 0 ? (
                <p className="py-6 text-center text-xs text-zinc-500">No memories stored yet.</p>
              ) : (
                data?.recent_memories.map((m) => (
                  <div key={m.memory_id} className="rounded-lg border border-[#1d1d24] bg-[#09090c] p-3">
                    <p className="text-xs leading-relaxed text-zinc-200">{m.content}</p>
                    <div className="mt-2 flex flex-wrap items-center gap-1.5">
                      <StatusBadge status={m.status} />
                      <CategoryBadge category={m.category} />
                      {m.is_demo && <DemoBadge />}
                      <span className="ml-auto text-[10px] text-zinc-500">{formatDate(m.updated_at)}</span>
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <h2 className="mb-3 text-xs font-medium text-zinc-200">Frequently Retrieved Memories</h2>
            <div className="space-y-2.5">
              {(data?.frequently_retrieved || []).length === 0 ? (
                <p className="py-6 text-center text-xs text-zinc-500">No retrieval history yet.</p>
              ) : (
                data?.frequently_retrieved.map((m) => (
                  <div key={m.memory_id} className="flex items-start justify-between gap-3 rounded-lg border border-[#1d1d24] bg-[#09090c] p-3">
                    <div className="min-w-0">
                      <p className="text-xs leading-relaxed text-zinc-200">{m.content}</p>
                      <div className="mt-1.5 flex items-center gap-1.5">
                        <CategoryBadge category={m.category} />
                        <span className="text-[10px] text-zinc-500">imp {Math.round(m.importance_score * 100)}%</span>
                      </div>
                    </div>
                    <span className="shrink-0 rounded-md border border-[#252530] bg-[#121218] px-2 py-0.5 font-mono text-[11px] text-[#5ea8ff]">
                      {m.access_count}×
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>

          <div className="rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-xs font-medium text-zinc-200">Recent Conversations</h2>
              <button onClick={() => onNavigate('conversations')} className="text-[11px] text-[#5ea8ff] hover:underline">
                Manage
              </button>
            </div>
            <div className="space-y-2">
              {(data?.recent_conversations || []).length === 0 ? (
                <p className="py-6 text-center text-xs text-zinc-500">No conversations yet.</p>
              ) : (
                data?.recent_conversations.map((cv) => (
                  <button
                    key={cv.id}
                    onClick={() => onOpenConversation(cv.id)}
                    className="flex w-full items-center justify-between gap-2 rounded-lg border border-[#1d1d24] bg-[#09090c] p-3 text-left transition-colors hover:border-[#2d2d38]"
                  >
                    <div className="min-w-0">
                      <div className="truncate text-xs font-medium text-zinc-200">{cv.title}</div>
                      <div className="mt-1 flex items-center gap-2 text-[10px] text-zinc-500">
                        <span className="inline-flex items-center gap-1">
                          <Clock className="h-3 w-3" /> {formatDate(cv.updated_at)}
                        </span>
                        <span>{cv.message_count} msgs</span>
                        {cv.is_demo && <DemoBadge />}
                      </div>
                    </div>
                    <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                  </button>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
