import React, { useEffect, useState } from 'react';
import { ArrowUpRight, MessageSquare, Pencil, Search, Trash2, Check, X } from 'lucide-react';
import { apiRequest } from '../services/api';
import { DemoBadge, EmptyState, ErrorBanner, LoadingState, SuccessBanner } from '../components/ui';
import { formatDateTime } from '../utils/format';
import type { ConversationSummary } from '../types';

export function ConversationsPage({ onOpenConversation }: { onOpenConversation: (id: string) => void }) {
  const [items, setItems] = useState<ConversationSummary[]>([]);
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editTitle, setEditTitle] = useState('');

  const load = async (q = search) => {
    setLoading(true);
    setError('');
    try {
      const res = await apiRequest<{ conversations: ConversationSummary[] }>(
        `/api/conversations?search=${encodeURIComponent(q)}`
      );
      setItems(res.conversations);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load conversations.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load('');
  }, []);

  const handleRename = async (id: string) => {
    if (!editTitle.trim()) return;
    try {
      await apiRequest(`/api/conversations/${id}`, {
        method: 'PATCH',
        body: JSON.stringify({ title: editTitle.trim() }),
      });
      setEditingId(null);
      setNotice('Conversation renamed.');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Rename failed.');
    }
  };

  const handleDelete = async (conv: ConversationSummary) => {
    const ok = window.confirm(
      `Delete "${conv.title}"? This will also remove ${conv.memory_count} linked memories from SQL, vector store, and knowledge graph.`
    );
    if (!ok) return;
    try {
      const res = await apiRequest<{ deleted_memories_count: number }>(`/api/conversations/${conv.id}?cascade_memories=true`, {
        method: 'DELETE',
      });
      setNotice(`Deleted conversation and cascaded ${res.deleted_memories_count} linked memories.`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Delete failed.');
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-5xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-semibold tracking-tight text-zinc-100">Conversations</h1>
            <p className="text-xs text-zinc-500">Search, rename, resume, or cascade-delete conversations across all stores.</p>
          </div>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              load(search);
            }}
            className="flex items-center gap-2"
          >
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search conversations..."
                className="w-60 rounded-lg border border-[#24242c] bg-[#0b0b0e] py-1.5 pl-8 pr-3 text-xs text-zinc-100 placeholder-zinc-600 focus:border-[#5ea8ff]/60 focus:outline-none"
              />
            </div>
            <button type="submit" className="rounded-lg border border-[#262630] bg-[#131318] px-3 py-1.5 text-xs text-zinc-200 hover:bg-[#1a1a22]">
              Search
            </button>
          </form>
        </div>

        {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}
        {notice && <SuccessBanner message={notice} />}

        {loading ? (
          <LoadingState label="Loading conversations..." />
        ) : items.length === 0 ? (
          <EmptyState
            icon={<MessageSquare className="h-6 w-6" />}
            title="No conversations found"
            description="Start a new chat session to build cross-conversation memories."
          />
        ) : (
          <div className="divide-y divide-[#1c1c23] overflow-hidden rounded-xl border border-[#1f1f26] bg-[#0c0c10]">
            {items.map((c) => (
              <div key={c.id} className="flex flex-wrap items-center justify-between gap-4 p-4 hover:bg-[#101015]">
                <div className="min-w-0 flex-1">
                  {editingId === c.id ? (
                    <div className="flex items-center gap-2">
                      <input
                        value={editTitle}
                        onChange={(e) => setEditTitle(e.target.value)}
                        className="w-full max-w-md rounded-md border border-[#343442] bg-[#09090c] px-2.5 py-1 text-sm text-zinc-100 focus:outline-none"
                        autoFocus
                      />
                      <button onClick={() => handleRename(c.id)} className="rounded-md p-1 text-emerald-400 hover:bg-[#1b1b24]">
                        <Check className="h-4 w-4" />
                      </button>
                      <button onClick={() => setEditingId(null)} className="rounded-md p-1 text-zinc-400 hover:bg-[#1b1b24]">
                        <X className="h-4 w-4" />
                      </button>
                    </div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        onClick={() => onOpenConversation(c.id)}
                        className="text-left text-sm font-medium text-zinc-100 hover:text-[#5ea8ff]"
                      >
                        {c.title}
                      </button>
                      {c.is_demo && <DemoBadge />}
                    </div>
                  )}
                  <div className="mt-1 flex flex-wrap items-center gap-3 text-[11px] text-zinc-500">
                    <span>{c.message_count} messages</span>
                    <span>{c.memory_count} extracted memories</span>
                    <span>Updated {formatDateTime(c.updated_at)}</span>
                  </div>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => onOpenConversation(c.id)}
                    className="inline-flex items-center gap-1 rounded-md border border-[#262630] bg-[#131318] px-2.5 py-1 text-xs text-zinc-200 hover:bg-[#1b1b23]"
                  >
                    Open
                    <ArrowUpRight className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => {
                      setEditingId(c.id);
                      setEditTitle(c.title);
                    }}
                    title="Rename"
                    className="rounded-md p-1.5 text-zinc-400 hover:bg-[#1b1b23] hover:text-zinc-200"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => handleDelete(c)}
                    title="Delete conversation and linked memories"
                    className="rounded-md p-1.5 text-zinc-400 hover:bg-rose-500/15 hover:text-rose-400"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
