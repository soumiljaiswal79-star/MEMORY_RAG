import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Database,
  History,
  Layers,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { apiRequest } from '../services/api';
import {
  CategoryBadge,
  DemoBadge,
  EmptyState,
  ErrorBanner,
  LoadingState,
  StatusBadge,
  SuccessBanner,
} from '../components/ui';
import { formatDateTime } from '../utils/format';
import type { ContradictionItem, MemoryHistoryItem, MemoryItem } from '../types';

const CATEGORIES = [
  'preference',
  'fact',
  'project',
  'technical_decision',
  'goal',
  'learning_interest',
  'event',
  'relationship',
];

export function MemoryExplorerPage() {
  const [tab, setTab] = useState<'memories' | 'contradictions'>('memories');
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [contradictions, setContradictions] = useState<ContradictionItem[]>([]);
  const [search, setSearch] = useState('');
  const [semanticMode, setSemanticMode] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [minImportance, setMinImportance] = useState(0);
  const [sort, setSort] = useState<'recency' | 'importance' | 'access'>('recency');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Detail drawer
  const [selected, setSelected] = useState<MemoryItem | null>(null);
  const [history, setHistory] = useState<MemoryHistoryItem[]>([]);
  const [editingContent, setEditingContent] = useState('');
  const [editingStatus, setEditingStatus] = useState('');
  const [isEditing, setIsEditing] = useState(false);

  // Create modal
  const [showCreate, setShowCreate] = useState(false);
  const [newContent, setNewContent] = useState('');
  const [newCategory, setNewCategory] = useState('fact');
  const [newEntities, setNewEntities] = useState('');
  const [newImportance, setNewImportance] = useState(0.7);
  const [consolidating, setConsolidating] = useState(false);

  const loadMemories = async () => {
    setLoading(true);
    setError('');
    try {
      if (search.trim() && semanticMode) {
        const res = await apiRequest<{ memories: MemoryItem[] }>('/api/memories/search', {
          method: 'POST',
          body: JSON.stringify({
            query: search.trim(),
            categories: categoryFilter ? [categoryFilter] : undefined,
            include_historical: statusFilter !== 'current',
            top_k: 20,
          }),
        });
        let list = res.memories;
        if (statusFilter) list = list.filter((m) => m.status === statusFilter);
        if (minImportance > 0) list = list.filter((m) => m.importance_score >= minImportance);
        setMemories(list);
      } else {
        const qs = new URLSearchParams();
        if (search.trim()) qs.set('search', search.trim());
        if (categoryFilter) qs.set('category', categoryFilter);
        if (statusFilter) qs.set('status', statusFilter);
        if (minImportance > 0) qs.set('min_importance', String(minImportance));
        qs.set('sort', sort);
        const res = await apiRequest<{ memories: MemoryItem[] }>(`/api/memories?${qs.toString()}`);
        setMemories(res.memories);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load memories.');
    } finally {
      setLoading(false);
    }
  };

  const loadContradictions = async () => {
    try {
      const res = await apiRequest<{ contradictions: ContradictionItem[] }>('/api/contradictions');
      setContradictions(res.contradictions);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load contradictions.');
    }
  };

  useEffect(() => {
    loadMemories();
    loadContradictions();
  }, [categoryFilter, statusFilter, sort]);

  const openDetail = async (m: MemoryItem) => {
    setSelected(m);
    setEditingContent(m.content);
    setEditingStatus(m.status);
    setIsEditing(false);
    try {
      const res = await apiRequest<{ memory: MemoryItem; history: MemoryHistoryItem[] }>(`/api/memories/${m.memory_id}`);
      setSelected(res.memory);
      setHistory(res.history);
    } catch {
      setHistory([]);
    }
  };

  const handleSaveEdit = async () => {
    if (!selected) return;
    try {
      const res = await apiRequest<{ memory: MemoryItem }>(`/api/memories/${selected.memory_id}`, {
        method: 'PUT',
        body: JSON.stringify({ content: editingContent, status: editingStatus, note: 'Edited in Memory Explorer' }),
      });
      setSelected(res.memory);
      setIsEditing(false);
      setNotice('Memory updated and re-indexed.');
      await openDetail(res.memory);
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update memory.');
    }
  };

  const handleDelete = async (id: string) => {
    if (!window.confirm('Delete this memory from SQL, vector store, and knowledge graph?')) return;
    try {
      await apiRequest(`/api/memories/${id}`, { method: 'DELETE' });
      setSelected(null);
      setNotice('Memory deleted from all stores.');
      await loadMemories();
      await loadContradictions();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to delete memory.');
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await apiRequest('/api/memories', {
        method: 'POST',
        body: JSON.stringify({
          content: newContent,
          category: newCategory,
          entities: newEntities.split(',').map((s) => s.trim()).filter(Boolean),
          importance_score: newImportance,
        }),
      });
      setShowCreate(false);
      setNewContent('');
      setNewEntities('');
      setNotice('Memory stored, embedded, and synced to knowledge graph.');
      await loadMemories();
      await loadContradictions();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create memory.');
    }
  };

  const handleConsolidate = async () => {
    setConsolidating(true);
    setError('');
    try {
      const res = await apiRequest<{ scanned: number; consolidated_count: number; expired_temporary_count: number }>(
        '/api/memories/consolidate',
        { method: 'POST' }
      );
      setNotice(
        `Consolidation scanned ${res.scanned} active memories: merged ${res.consolidated_count} redundant pair(s), expired ${res.expired_temporary_count} old temporary record(s).`
      );
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Consolidation failed.');
    } finally {
      setConsolidating(false);
    }
  };

  const handleResolveContradiction = async (id: string, action: string) => {
    let manualContent: string | undefined;
    if (action === 'manual') {
      const entered = window.prompt('Enter the resolved memory statement:');
      if (!entered || !entered.trim()) return;
      manualContent = entered.trim();
    }
    try {
      await apiRequest(`/api/contradictions/${id}/resolve`, {
        method: 'POST',
        body: JSON.stringify({ action, manual_content: manualContent, note: `Resolved via UI (${action})` }),
      });
      setNotice('Contradiction resolved and history recorded.');
      await loadContradictions();
      await loadMemories();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Resolution failed.');
    }
  };

  const openContras = contradictions.filter((c) => c.status === 'open').length;

  return (
    <div className="flex h-full overflow-hidden">
      <div className="flex-1 overflow-y-auto p-6">
        <div className="mx-auto max-w-6xl space-y-5">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div>
              <h1 className="text-lg font-semibold tracking-tight text-zinc-100">Memory Explorer</h1>
              <p className="text-xs text-zinc-500">Hybrid semantic search, temporal states, consolidation, and contradiction review.</p>
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={handleConsolidate}
                disabled={consolidating}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#262630] bg-[#121218] px-3 py-1.5 text-xs text-zinc-200 hover:bg-[#1a1a22]"
              >
                <Layers className="h-3.5 w-3.5 text-[#5ea8ff]" />
                {consolidating ? 'Consolidating...' : 'Run Consolidation'}
              </button>
              <button
                onClick={() => setShowCreate(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#5ea8ff] px-3 py-1.5 text-xs font-medium text-[#070709] hover:opacity-90"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Memory
              </button>
            </div>
          </div>

          <div className="flex items-center gap-2 border-b border-[#1c1c23]">
            <button
              onClick={() => setTab('memories')}
              className={`border-b-2 px-3 py-2 text-xs font-medium transition-colors ${
                tab === 'memories' ? 'border-[#5ea8ff] text-zinc-100' : 'border-transparent text-zinc-500 hover:text-zinc-300'
              }`}
            >
              Memories ({memories.length})
            </button>
            <button
              onClick={() => setTab('contradictions')}
              className={`inline-flex items-center gap-1.5 border-b-2 px-3 py-2 text-xs font-medium transition-colors ${
                tab === 'contradictions' ? 'border-amber-400 text-zinc-100' : 'border-transparent text-zinc-500 hover:text-zinc-300'
              }`}
            >
              <AlertTriangle className={`h-3.5 w-3.5 ${openContras > 0 ? 'text-amber-400' : ''}`} />
              Contradictions ({openContras} open)
            </button>
          </div>

          {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}
          {notice && <SuccessBanner message={notice} />}

          {tab === 'memories' ? (
            <>
              <div className="flex flex-wrap items-center gap-2.5 rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-3">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    loadMemories();
                  }}
                  className="flex min-w-[260px] flex-1 items-center gap-2"
                >
                  <div className="relative flex-1">
                    <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
                    <input
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Search memories (hybrid BM25 + vector + graph)..."
                      className="w-full rounded-lg border border-[#24242d] bg-[#08080b] py-1.5 pl-8 pr-3 text-xs text-zinc-100 placeholder-zinc-600 focus:border-[#5ea8ff]/60 focus:outline-none"
                    />
                  </div>
                  <button
                    type="submit"
                    className="rounded-lg border border-[#282833] bg-[#14141b] px-3 py-1.5 text-xs text-zinc-200 hover:bg-[#1c1c25]"
                  >
                    Search
                  </button>
                </form>

                <label className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                  <input
                    type="checkbox"
                    checked={semanticMode}
                    onChange={(e) => setSemanticMode(e.target.checked)}
                    className="accent-[#5ea8ff]"
                  />
                  Semantic
                </label>

                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="rounded-lg border border-[#24242d] bg-[#08080b] px-2.5 py-1.5 text-xs text-zinc-300"
                >
                  <option value="">All categories</option>
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>
                  ))}
                </select>

                <select
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  className="rounded-lg border border-[#24242d] bg-[#08080b] px-2.5 py-1.5 text-xs text-zinc-300"
                >
                  <option value="">All states</option>
                  {['current', 'historical', 'updated', 'temporary', 'expired'].map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>

                <select
                  value={sort}
                  onChange={(e) => setSort(e.target.value as 'recency' | 'importance' | 'access')}
                  className="rounded-lg border border-[#24242d] bg-[#08080b] px-2.5 py-1.5 text-xs text-zinc-300"
                >
                  <option value="recency">Sort: Recency</option>
                  <option value="importance">Sort: Importance</option>
                  <option value="access">Sort: Most Retrieved</option>
                </select>

                <div className="flex items-center gap-1.5 text-[11px] text-zinc-400">
                  <span>Min imp</span>
                  <input
                    type="range"
                    min={0}
                    max={0.9}
                    step={0.1}
                    value={minImportance}
                    onChange={(e) => setMinImportance(Number(e.target.value))}
                    className="w-16 accent-[#5ea8ff]"
                  />
                  <span className="font-mono text-zinc-300">{minImportance.toFixed(1)}</span>
                </div>
              </div>

              {loading ? (
                <LoadingState label="Searching memories..." />
              ) : memories.length === 0 ? (
                <EmptyState
                  icon={<Database className="h-6 w-6" />}
                  title="No matching memories"
                  description="Try adjusting your filters or create a memory directly."
                />
              ) : (
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {memories.map((m) => (
                    <button
                      key={m.memory_id}
                      onClick={() => openDetail(m)}
                      className={`rounded-xl border p-4 text-left transition-colors ${
                        selected?.memory_id === m.memory_id
                          ? 'border-[#5ea8ff]/60 bg-[#10131a]'
                          : 'border-[#1f1f26] bg-[#0c0c10] hover:border-[#2e2e39]'
                      }`}
                    >
                      <p className="text-[13px] leading-relaxed text-zinc-100">{m.content}</p>
                      <div className="mt-3 flex flex-wrap items-center gap-1.5">
                        <StatusBadge status={m.status} />
                        <CategoryBadge category={m.category} />
                        {m.statement_source === 'ai_inferred' && (
                          <span className="rounded border border-purple-500/20 bg-purple-500/10 px-1.5 py-0.5 text-[10px] text-purple-300">
                            inferred
                          </span>
                        )}
                        {m.is_demo && <DemoBadge />}
                        {typeof m.final_score === 'number' && (
                          <span className="ml-auto font-mono text-[10px] text-[#7cb9ff]">
                            rel {m.final_score.toFixed(2)}
                          </span>
                        )}
                      </div>
                      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[10px] text-zinc-500">
                        <div className="flex flex-wrap gap-1">
                          {(m.entities || []).slice(0, 4).map((e) => (
                            <span key={e} className="rounded bg-[#15151b] px-1.5 py-0.5 text-zinc-400">
                              {e}
                            </span>
                          ))}
                        </div>
                        <span className="font-mono">
                          imp {Math.round(m.importance_score * 100)}% · conf {Math.round(m.confidence_score * 100)}%
                        </span>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : (
            <div className="space-y-3">
              {contradictions.length === 0 ? (
                <EmptyState
                  icon={<Sparkles className="h-6 w-6" />}
                  title="No contradictions detected"
                  description="When conflicting statements arise on the same topic, they appear here for review."
                />
              ) : (
                contradictions.map((c) => (
                  <div key={c.id} className="rounded-xl border border-[#23232c] bg-[#0c0c10] p-4 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${
                            c.status === 'open'
                              ? 'border-amber-500/30 bg-amber-500/10 text-amber-300'
                              : 'border-emerald-500/20 bg-emerald-500/10 text-emerald-400'
                          }`}
                        >
                          {c.status.replace(/_/g, ' ')}
                        </span>
                        <span className="font-mono text-[11px] text-zinc-500">conf {Math.round(c.confidence * 100)}%</span>
                      </div>
                      <span className="text-[11px] text-zinc-500">{formatDateTime(c.created_at)}</span>
                    </div>

                    <p className="text-xs text-zinc-300">{c.reason}</p>

                    <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                      <div className="rounded-lg border border-[#202028] bg-[#09090c] p-3">
                        <div className="mb-1 text-[10px] font-medium uppercase tracking-wide text-zinc-500">Existing memory</div>
                        <p className="text-xs text-zinc-200">{c.existing_memory?.content || 'Removed'}</p>
                      </div>
                      <div className="rounded-lg border border-amber-500/20 bg-amber-500/5 p-3">
                        <div className="mb-1 text-[10px] font-medium uppercase tracking-wide text-amber-400">New statement</div>
                        <p className="text-xs text-zinc-100">{c.new_memory?.content || 'Removed'}</p>
                      </div>
                    </div>

                    {c.status === 'open' && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        <button
                          onClick={() => handleResolveContradiction(c.id, 'accept_new')}
                          className="rounded-lg bg-[#5ea8ff] px-3 py-1.5 text-xs font-medium text-[#070709] hover:opacity-90"
                        >
                          Accept New
                        </button>
                        <button
                          onClick={() => handleResolveContradiction(c.id, 'retain_both')}
                          className="rounded-lg border border-[#2a2a35] bg-[#14141b] px-3 py-1.5 text-xs text-zinc-200 hover:bg-[#1b1b24]"
                        >
                          Retain Both
                        </button>
                        <button
                          onClick={() => handleResolveContradiction(c.id, 'mark_outdated')}
                          className="rounded-lg border border-[#2a2a35] bg-[#14141b] px-3 py-1.5 text-xs text-zinc-200 hover:bg-[#1b1b24]"
                        >
                          Mark Old Outdated
                        </button>
                        <button
                          onClick={() => handleResolveContradiction(c.id, 'manual')}
                          className="rounded-lg border border-[#2a2a35] bg-[#14141b] px-3 py-1.5 text-xs text-zinc-200 hover:bg-[#1b1b24]"
                        >
                          Resolve Manually
                        </button>
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>

      {/* Right detail slide-over */}
      {selected && (
        <div className="flex w-96 shrink-0 flex-col border-l border-[#1b1b21] bg-[#0a0a0d] overflow-y-auto p-5">
          <div className="flex items-center justify-between border-b border-[#1c1c23] pb-3">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">Memory Details</h2>
            <button onClick={() => setSelected(null)} className="rounded p-1 text-zinc-500 hover:bg-[#191921] hover:text-zinc-200">
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="mt-4 space-y-4">
            {isEditing ? (
              <div className="space-y-3">
                <textarea
                  value={editingContent}
                  onChange={(e) => setEditingContent(e.target.value)}
                  rows={4}
                  className="w-full rounded-lg border border-[#2b2b36] bg-[#0e0e13] p-2.5 text-xs text-zinc-100 focus:outline-none"
                />
                <select
                  value={editingStatus}
                  onChange={(e) => setEditingStatus(e.target.value)}
                  className="w-full rounded-lg border border-[#2b2b36] bg-[#0e0e13] px-2.5 py-1.5 text-xs text-zinc-200"
                >
                  {['current', 'historical', 'updated', 'temporary', 'expired'].map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
                <div className="flex gap-2">
                  <button onClick={handleSaveEdit} className="rounded-lg bg-[#5ea8ff] px-3 py-1.5 text-xs font-medium text-[#070709]">
                    Save Changes
                  </button>
                  <button onClick={() => setIsEditing(false)} className="rounded-lg border border-[#282833] px-3 py-1.5 text-xs text-zinc-300">
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <>
                <p className="text-sm leading-relaxed text-zinc-100">{selected.content}</p>
                <div className="flex flex-wrap gap-1.5">
                  <StatusBadge status={selected.status} />
                  <CategoryBadge category={selected.category} />
                  {selected.is_demo && <DemoBadge />}
                </div>
                <div className="grid grid-cols-2 gap-2 rounded-lg border border-[#1d1d24] bg-[#0e0e12] p-3 text-[11px]">
                  <div><span className="text-zinc-500">Importance</span><div className="font-mono text-zinc-200">{Math.round(selected.importance_score * 100)}%</div></div>
                  <div><span className="text-zinc-500">Confidence</span><div className="font-mono text-zinc-200">{Math.round(selected.confidence_score * 100)}%</div></div>
                  <div><span className="text-zinc-500">Source type</span><div className="text-zinc-200">{selected.statement_source}</div></div>
                  <div><span className="text-zinc-500">Retrievals</span><div className="font-mono text-zinc-200">{selected.access_count ?? 0}</div></div>
                </div>
                <div className="text-[11px] text-zinc-500">
                  Origin: <span className="text-zinc-300">{selected.source_conversation_title || 'Manual'}</span>
                  <div>Created: {formatDateTime(selected.created_at)}</div>
                </div>
                {selected.entities?.length > 0 && (
                  <div>
                    <div className="mb-1.5 text-[10px] font-medium uppercase tracking-wide text-zinc-500">Entities</div>
                    <div className="flex flex-wrap gap-1.5">
                      {selected.entities.map((e) => (
                        <span key={e} className="rounded-md border border-[#24242e] bg-[#131318] px-2 py-0.5 text-[11px] text-zinc-300">
                          {e}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
                <div className="flex gap-2">
                  <button
                    onClick={() => setIsEditing(true)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-[#282833] bg-[#131318] px-3 py-1.5 text-xs text-zinc-200 hover:bg-[#1c1c24]"
                  >
                    <Pencil className="h-3 w-3" /> Edit
                  </button>
                  <button
                    onClick={() => handleDelete(selected.memory_id)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-300 hover:bg-rose-500/20"
                  >
                    <Trash2 className="h-3 w-3" /> Delete
                  </button>
                </div>
              </>
            )}

            <div className="border-t border-[#1c1c23] pt-4">
              <div className="mb-2 flex items-center gap-1.5 text-[11px] font-medium text-zinc-400">
                <History className="h-3.5 w-3.5" /> Version History ({history.length})
              </div>
              <div className="space-y-2">
                {history.map((h) => (
                  <div key={h.id} className="rounded-lg border border-[#1d1d24] bg-[#0e0e12] p-2.5 text-[11px]">
                    <div className="flex items-center justify-between text-zinc-400">
                      <span className="font-medium text-zinc-200">{h.change_type}</span>
                      <span className="text-[10px]">{formatDateTime(h.created_at)}</span>
                    </div>
                    <p className="mt-1 text-zinc-400">{h.note}</p>
                    <div className="mt-1 text-[10px] text-zinc-500">
                      status: {h.previous_status || 'none'} → <span className="text-zinc-300">{h.new_status}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Create modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <form onSubmit={handleCreate} className="w-full max-w-md space-y-4 rounded-xl border border-[#24242d] bg-[#0d0d11] p-5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-zinc-100">Add Long-Term Memory</h2>
              <button type="button" onClick={() => setShowCreate(false)} className="text-zinc-500 hover:text-zinc-200">
                <X className="h-4 w-4" />
              </button>
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Memory content</label>
              <textarea
                required
                value={newContent}
                onChange={(e) => setNewContent(e.target.value)}
                rows={3}
                placeholder="e.g. Prefers FastAPI and PostgreSQL for production APIs."
                className="w-full rounded-lg border border-[#262630] bg-[#08080b] p-2.5 text-xs text-zinc-100 focus:outline-none"
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Category</label>
                <select
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                  className="w-full rounded-lg border border-[#262630] bg-[#08080b] px-2.5 py-2 text-xs text-zinc-200"
                >
                  {CATEGORIES.map((c) => <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>)}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Importance ({newImportance.toFixed(2)})</label>
                <input
                  type="range"
                  min={0.1}
                  max={1}
                  step={0.05}
                  value={newImportance}
                  onChange={(e) => setNewImportance(Number(e.target.value))}
                  className="mt-2 w-full accent-[#5ea8ff]"
                />
              </div>
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Entities (comma separated)</label>
              <input
                value={newEntities}
                onChange={(e) => setNewEntities(e.target.value)}
                placeholder="FastAPI, PostgreSQL"
                className="w-full rounded-lg border border-[#262630] bg-[#08080b] px-2.5 py-2 text-xs text-zinc-100 focus:outline-none"
              />
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setShowCreate(false)} className="rounded-lg border border-[#262630] px-3 py-1.5 text-xs text-zinc-300">
                Cancel
              </button>
              <button type="submit" className="rounded-lg bg-[#5ea8ff] px-3 py-1.5 text-xs font-medium text-[#070709]">
                Save Memory
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
