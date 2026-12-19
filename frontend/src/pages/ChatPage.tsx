import React, { useEffect, useRef, useState } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Database,
  Loader2,
  MessageSquarePlus,
  Pencil,
  Search,
  Send,
  Sparkles,
  Trash2,
} from 'lucide-react';
import { apiRequest, streamChat } from '../services/api';
import { CategoryBadge, DemoBadge, ErrorBanner, StatusBadge } from '../components/ui';
import { formatDateTime } from '../utils/format';
import type { ChatMessage, ConversationSummary, MemoryItem } from '../types';

function MemoryAttribution({ memories }: { memories: MemoryItem[] }) {
  const [open, setOpen] = useState(false);
  if (!memories || memories.length === 0) return null;

  return (
    <div className="mt-2.5">
      <button
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 rounded-md border border-[#24242d] bg-[#101015] px-2.5 py-1 text-[11px] font-medium text-zinc-300 transition-colors hover:border-[#343442]"
      >
        <Database className="h-3 w-3 text-[#5ea8ff]" />
        <span>Memories used ({memories.length})</span>
        {open ? <ChevronDown className="h-3 w-3 text-zinc-500" /> : <ChevronRight className="h-3 w-3 text-zinc-500" />}
      </button>

      {open && (
        <div className="mt-2 space-y-2 rounded-lg border border-[#202028] bg-[#0a0a0e] p-2.5">
          {memories.map((m) => (
            <div key={m.memory_id} className="rounded-md border border-[#1b1b22] bg-[#0e0e13] p-2.5 text-xs">
              <p className="text-zinc-200">{m.content}</p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                <StatusBadge status={m.status} />
                <CategoryBadge category={m.category} />
                <span className="rounded border border-[#23232c] bg-[#131318] px-1.5 py-0.5 text-[10px] text-zinc-400">
                  {m.statement_source === 'user_direct' ? 'direct' : 'inferred'}
                </span>
                {(m.sources || []).map((s) => (
                  <span key={s} className="rounded border border-[#5ea8ff]/20 bg-[#5ea8ff]/10 px-1.5 py-0.5 font-mono text-[10px] text-[#7cb9ff]">
                    {s}
                  </span>
                ))}
                {typeof m.final_score === 'number' && (
                  <span className="ml-auto font-mono text-[10px] text-zinc-400">
                    score {m.final_score.toFixed(2)}
                  </span>
                )}
              </div>
              <div className="mt-1.5 text-[10px] text-zinc-500">
                Source: <span className="text-zinc-400">{m.source_conversation_title || 'Earlier conversation'}</span> · {formatDateTime(m.created_at)}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function ChatPage({
  initialConversationId,
  onClearInitial,
}: {
  initialConversationId: string | null;
  onClearInitial: () => void;
}) {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [convSearch, setConvSearch] = useState('');
  const [activeConvId, setActiveConvId] = useState<string | null>(initialConversationId);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [includeHistorical, setIncludeHistorical] = useState(true);
  const [sending, setSending] = useState(false);
  const [loadingConv, setLoadingConv] = useState(false);
  const [error, setError] = useState('');
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [lastExtraction, setLastExtraction] = useState<{ count: number; superseded: number; contradictions: number } | null>(null);
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameText, setRenameText] = useState('');
  const endRef = useRef<HTMLDivElement>(null);

  const loadConversations = async (q = convSearch) => {
    try {
      const res = await apiRequest<{ conversations: ConversationSummary[] }>(
        `/api/conversations?search=${encodeURIComponent(q)}`
      );
      setConversations(res.conversations);
    } catch {
      // handled softly
    }
  };

  const openConversation = async (id: string) => {
    setLoadingConv(true);
    setError('');
    setActiveConvId(id);
    try {
      const res = await apiRequest<{ messages: ChatMessage[] }>(`/api/conversations/${id}`);
      setMessages(res.messages);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load conversation.');
    } finally {
      setLoadingConv(false);
    }
  };

  useEffect(() => {
    loadConversations('');
    if (initialConversationId) {
      openConversation(initialConversationId);
      onClearInitial();
    }
  }, [initialConversationId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const startNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
    setLastExtraction(null);
    setError('');
  };

  const handleRename = async (id: string) => {
    if (!renameText.trim()) return;
    await apiRequest(`/api/conversations/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ title: renameText.trim() }),
    });
    setRenamingId(null);
    await loadConversations();
  };

  const handleDelete = async (id: string, title: string) => {
    if (!window.confirm(`Delete "${title}" and its linked memories?`)) return;
    await apiRequest(`/api/conversations/${id}?cascade_memories=true`, { method: 'DELETE' });
    if (activeConvId === id) startNewChat();
    await loadConversations();
  };

  const handleCopy = (id: string, text: string) => {
    navigator.clipboard.writeText(text).catch(() => {});
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 1500);
  };

  const handleSend = async (e?: React.FormEvent) => {
    e?.preventDefault();
    const text = input.trim();
    if (!text || sending) return;
    setError('');
    setLastExtraction(null);
    setInput('');
    setSending(true);

    const tempUserId = `u-${Date.now()}`;
    const tempAstId = `a-${Date.now()}`;
    const nowIso = new Date().toISOString();

    setMessages((prev) => [
      ...prev,
      { id: tempUserId, role: 'user', content: text, memories_used: [], extracted_memory_ids: [], created_at: nowIso },
      { id: tempAstId, role: 'assistant', content: '', memories_used: [], extracted_memory_ids: [], created_at: nowIso },
    ]);

    try {
      let resolvedConvId = activeConvId;
      await streamChat(
        { message: text, conversation_id: activeConvId, include_historical: includeHistorical },
        {
          onMeta: (meta) => {
            resolvedConvId = meta.conversation.id;
            setActiveConvId(meta.conversation.id);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAstId ? { ...m, memories_used: (meta.memories_used as MemoryItem[]) || [] } : m
              )
            );
          },
          onToken: (tok) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === tempAstId ? { ...m, content: m.content + tok } : m))
            );
          },
          onDone: (done) => {
            const ext = done.extraction as { extracted?: unknown[]; superseded_ids?: unknown[]; contradiction_ids?: unknown[] } | undefined;
            if (ext) {
              setLastExtraction({
                count: ext.extracted?.length || 0,
                superseded: ext.superseded_ids?.length || 0,
                contradictions: ext.contradiction_ids?.length || 0,
              });
            }
            setMessages((prev) =>
              prev.map((m) =>
                m.id === tempAstId
                  ? {
                      ...m,
                      id: String(done.assistant_message_id || tempAstId),
                      provider_mode: String(done.provider_mode || ''),
                      latency_ms: Number(done.latency_ms || 0),
                    }
                  : m
              )
            );
          },
          onError: (msg) => setError(msg),
        }
      );
      if (resolvedConvId) await loadConversations();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to send message.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="flex h-full overflow-hidden">
      {/* Conversations sidebar */}
      <div className="flex w-64 shrink-0 flex-col border-r border-[#1b1b21] bg-[#0a0a0d]">
        <div className="border-b border-[#1b1b21] p-3">
          <button
            onClick={startNewChat}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-[#282833] bg-[#131318] px-3 py-2 text-xs font-medium text-zinc-100 transition-colors hover:bg-[#1a1a22]"
          >
            <MessageSquarePlus className="h-3.5 w-3.5 text-[#5ea8ff]" />
            New Conversation
          </button>
          <div className="relative mt-2.5">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-zinc-500" />
            <input
              value={convSearch}
              onChange={(e) => {
                setConvSearch(e.target.value);
                loadConversations(e.target.value);
              }}
              placeholder="Filter history..."
              className="w-full rounded-md border border-[#1f1f26] bg-[#070709] py-1.5 pl-7 pr-2 text-[11px] text-zinc-200 placeholder-zinc-600 focus:border-[#5ea8ff]/50 focus:outline-none"
            />
          </div>
        </div>

        <div className="flex-1 space-y-1 overflow-y-auto p-2">
          {conversations.length === 0 ? (
            <p className="px-2 py-8 text-center text-[11px] text-zinc-600">No conversations yet.</p>
          ) : (
            conversations.map((c) => {
              const active = c.id === activeConvId;
              return (
                <div
                  key={c.id}
                  className={`group flex items-center justify-between gap-1 rounded-lg px-2.5 py-2 text-xs transition-colors ${
                    active ? 'bg-[#16161d] text-zinc-100' : 'text-zinc-400 hover:bg-[#111116] hover:text-zinc-200'
                  }`}
                >
                  {renamingId === c.id ? (
                    <input
                      value={renameText}
                      onChange={(e) => setRenameText(e.target.value)}
                      onBlur={() => handleRename(c.id)}
                      onKeyDown={(e) => e.key === 'Enter' && handleRename(c.id)}
                      className="w-full rounded bg-[#08080a] px-1.5 py-0.5 text-xs text-zinc-100 focus:outline-none"
                      autoFocus
                    />
                  ) : (
                    <>
                      <button onClick={() => openConversation(c.id)} className="min-w-0 flex-1 truncate text-left">
                        <div className="truncate font-medium">{c.title}</div>
                        <div className="mt-0.5 flex items-center gap-1.5 text-[10px] text-zinc-500">
                          <span>{c.memory_count} mems</span>
                          {c.is_demo && <span className="text-amber-400/80">demo</span>}
                        </div>
                      </button>
                      <div className="hidden items-center gap-0.5 group-hover:flex">
                        <button
                          onClick={() => {
                            setRenamingId(c.id);
                            setRenameText(c.title);
                          }}
                          className="rounded p-1 hover:bg-[#23232c]"
                        >
                          <Pencil className="h-3 w-3" />
                        </button>
                        <button
                          onClick={() => handleDelete(c.id, c.title)}
                          className="rounded p-1 hover:bg-rose-500/20 hover:text-rose-400"
                        >
                          <Trash2 className="h-3 w-3" />
                        </button>
                      </div>
                    </>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Main chat thread */}
      <div className="flex flex-1 flex-col overflow-hidden bg-[#070709]">
        <div className="flex items-center justify-between border-b border-[#1b1b21] px-6 py-3">
          <div className="min-w-0">
            <h1 className="truncate text-sm font-medium text-zinc-100">
              {conversations.find((c) => c.id === activeConvId)?.title || 'New Memory-Aware Session'}
            </h1>
            <p className="text-[11px] text-zinc-500">
              Cross-conversation retrieval & automatic extraction run on every turn.
            </p>
          </div>
          <label className="flex cursor-pointer items-center gap-2 text-[11px] text-zinc-400">
            <input
              type="checkbox"
              checked={includeHistorical}
              onChange={(e) => setIncludeHistorical(e.target.checked)}
              className="rounded border-zinc-700 bg-zinc-900 accent-[#5ea8ff]"
            />
            Include historical memories
          </label>
        </div>

        <div className="flex-1 overflow-y-auto px-6 py-6">
          <div className="mx-auto max-w-3xl space-y-5">
            {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}

            {loadingConv ? (
              <div className="flex items-center justify-center gap-2 py-20 text-xs text-zinc-500">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading thread...
              </div>
            ) : messages.length === 0 ? (
              <div className="space-y-5 py-16 text-center">
                <div className="mx-auto flex h-11 w-11 items-center justify-center rounded-xl border border-[#22222a] bg-[#0e0e13]">
                  <Sparkles className="h-5 w-5 text-[#5ea8ff]" />
                </div>
                <div>
                  <h2 className="text-base font-medium text-zinc-100">An AI That Remembers.</h2>
                  <p className="mx-auto mt-1 max-w-md text-xs text-zinc-500">
                    Share projects, preferences, or decisions. Start a brand-new conversation later and ask to continue — MemoryRAG retrieves the context automatically.
                  </p>
                </div>
                <div className="mx-auto flex max-w-xl flex-wrap justify-center gap-2">
                  {[
                    "Let's continue my CCTV project.",
                    'What language do I currently use for competitive programming?',
                    'I switched to PyTorch for model training.',
                    'Remind me of my deployment preferences.',
                  ].map((prompt) => (
                    <button
                      key={prompt}
                      onClick={() => setInput(prompt)}
                      className="rounded-lg border border-[#22222b] bg-[#0d0d11] px-3 py-1.5 text-xs text-zinc-300 transition-colors hover:border-[#343442] hover:text-zinc-100"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((msg) => (
                <div key={msg.id} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  <div
                    className={`max-w-[88%] rounded-xl px-4 py-3 text-sm leading-relaxed ${
                      msg.role === 'user'
                        ? 'border border-[#272732] bg-[#14141a] text-zinc-100'
                        : 'border border-[#1c1c23] bg-[#0b0b0f] text-zinc-200'
                    }`}
                  >
                    {msg.role === 'assistant' ? (
                      <>
                        {msg.content ? (
                          <div className="prose prose-invert prose-sm max-w-none prose-pre:bg-[#09090c] prose-pre:border prose-pre:border-[#23232c] prose-code:text-[#7cb9ff] prose-blockquote:border-amber-500/40 prose-blockquote:text-zinc-400">
                            <ReactMarkdown remarkPlugins={[remarkGfm]}>{msg.content}</ReactMarkdown>
                          </div>
                        ) : (
                          <div className="flex items-center gap-2 text-xs text-zinc-500">
                            <Loader2 className="h-3.5 w-3.5 animate-spin" /> Retrieving memories & generating...
                          </div>
                        )}
                        <MemoryAttribution memories={msg.memories_used} />
                        {msg.content && (
                          <div className="mt-2.5 flex items-center justify-between gap-3 border-t border-[#18181f] pt-2 text-[10px] text-zinc-500">
                            <div className="flex items-center gap-2">
                              {msg.provider_mode && <span className="font-mono">{msg.provider_mode}</span>}
                              {msg.latency_ms ? <span>{msg.latency_ms}ms</span> : null}
                            </div>
                            <button
                              onClick={() => handleCopy(msg.id, msg.content)}
                              className="inline-flex items-center gap-1 text-zinc-400 hover:text-zinc-200"
                            >
                              {copiedId === msg.id ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                              {copiedId === msg.id ? 'Copied' : 'Copy'}
                            </button>
                          </div>
                        )}
                      </>
                    ) : (
                      <div>
                        <p className="whitespace-pre-wrap">{msg.content}</p>
                        {msg.extracted_memory_ids?.length > 0 && (
                          <div className="mt-1.5 flex items-center gap-1 text-[10px] text-emerald-400/90">
                            <Database className="h-2.5 w-2.5" />
                            Extracted {msg.extracted_memory_ids.length} long-term {msg.extracted_memory_ids.length === 1 ? 'memory' : 'memories'}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))
            )}

            {lastExtraction && (lastExtraction.count > 0 || lastExtraction.superseded > 0 || lastExtraction.contradictions > 0) && (
              <div className="flex flex-wrap items-center gap-2 rounded-lg border border-emerald-500/20 bg-emerald-500/5 px-3 py-2 text-[11px] text-emerald-300">
                <Database className="h-3.5 w-3.5" />
                <span>Saved {lastExtraction.count} new {lastExtraction.count === 1 ? 'memory' : 'memories'}.</span>
                {lastExtraction.superseded > 0 && (
                  <span className="text-[#7cb9ff]">Updated {lastExtraction.superseded} historical record(s).</span>
                )}
                {lastExtraction.contradictions > 0 && (
                  <span className="text-amber-300">Flagged {lastExtraction.contradictions} contradiction(s) for review.</span>
                )}
              </div>
            )}
            <div ref={endRef} />
          </div>
        </div>

        <form onSubmit={handleSend} className="border-t border-[#1b1b21] bg-[#0a0a0d] p-4">
          <div className="mx-auto flex max-w-3xl items-end gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              rows={2}
              placeholder="Message MemoryRAG... (Enter to send, Shift+Enter for newline)"
              className="flex-1 resize-none rounded-xl border border-[#24242d] bg-[#0e0e13] px-3.5 py-2.5 text-sm text-zinc-100 placeholder-zinc-600 focus:border-[#5ea8ff]/60 focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#5ea8ff] text-[#070709] transition-opacity hover:opacity-90 disabled:opacity-40"
            >
              {sending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
