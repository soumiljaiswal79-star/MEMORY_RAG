import React, { useCallback, useEffect, useState } from 'react';
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  useEdgesState,
  useNodesState,
  type Edge,
  type Node,
  MarkerType,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Network, Search, X } from 'lucide-react';
import { apiRequest } from '../services/api';
import { EmptyState, ErrorBanner, LoadingState, StatusBadge } from '../components/ui';
import { nodeTypeColor } from '../utils/format';
import type { GraphEdgeDTO, GraphNodeDTO, MemoryItem } from '../types';

const NODE_TYPES = ['person', 'project', 'technology', 'preference', 'event', 'organization', 'fact'];

interface EntityDetail {
  node: GraphNodeDTO;
  neighbors: Array<{ id: string; label: string; node_type: string; memory_count: number }>;
  edges: GraphEdgeDTO[];
  connected_memories: MemoryItem[];
  provider_mode: string;
}

function layoutRadial(apiNodes: GraphNodeDTO[]): Node[] {
  const byType: Record<string, GraphNodeDTO[]> = {};
  for (const n of apiNodes) {
    (byType[n.node_type] ||= []).push(n);
  }
  const centerNode = apiNodes.find((n) => n.label === 'User');
  const others = apiNodes.filter((n) => n.id !== centerNode?.id);
  const placed: Node[] = [];

  if (centerNode) {
    placed.push({
      id: centerNode.id,
      position: { x: 0, y: 0 },
      data: { label: centerNode.label, raw: centerNode },
      style: {
        background: '#17171f',
        border: `1.5px solid ${nodeTypeColor(centerNode.node_type)}`,
        color: '#f4f4f5',
        borderRadius: 10,
        padding: '8px 14px',
        fontSize: 12,
        fontWeight: 600,
      },
    });
  }

  const ringCount = Math.max(1, others.length);
  const inner = others.filter((n) => n.node_type === 'project' || n.node_type === 'preference');
  const mid = others.filter((n) => n.node_type === 'technology' || n.node_type === 'organization');
  const outer = others.filter((n) => !inner.includes(n) && !mid.includes(n));

  const placeRing = (group: GraphNodeDTO[], radius: number, offsetAngle: number) => {
    group.forEach((n, idx) => {
      const angle = offsetAngle + (2 * Math.PI * idx) / Math.max(group.length, 1);
      const color = nodeTypeColor(n.node_type);
      placed.push({
        id: n.id,
        position: {
          x: Math.round(Math.cos(angle) * radius),
          y: Math.round(Math.sin(angle) * radius),
        },
        data: { label: n.label, raw: n },
        style: {
          background: '#0e0e13',
          border: `1px solid ${color}`,
          color: '#e4e4e7',
          borderRadius: 9,
          padding: '7px 12px',
          fontSize: 11,
          minWidth: 96,
          textAlign: 'center',
          boxShadow: `0 0 0 1px ${color}18`,
        },
      });
    });
  };

  if (ringCount <= 8) {
    placeRing(others, 240, -Math.PI / 2);
  } else {
    placeRing(inner, 200, -Math.PI / 2);
    placeRing(mid, 340, -Math.PI / 4);
    placeRing(outer, 470, 0);
  }
  return placed;
}

export function KnowledgeGraphPage() {
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [providerLabel, setProviderLabel] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedDetail, setSelectedDetail] = useState<EntityDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const loadGraph = async (q = search, t = typeFilter) => {
    setLoading(true);
    setError('');
    try {
      const qs = new URLSearchParams();
      if (q.trim()) qs.set('search', q.trim());
      if (t) qs.set('node_type', t);
      const res = await apiRequest<{
        nodes: GraphNodeDTO[];
        edges: GraphEdgeDTO[];
        provider: string;
        provider_mode: string;
      }>(`/api/graph?${qs.toString()}`);

      setProviderLabel(`${res.provider} (${res.provider_mode})`);
      setNodes(layoutRadial(res.nodes));
      setEdges(
        res.edges.map((e) => ({
          id: e.id,
          source: e.source,
          target: e.target,
          label: e.relation_type,
          animated: e.relation_type === 'UPDATED_BY',
          markerEnd: { type: MarkerType.ArrowClosed, color: e.relation_type === 'UPDATED_BY' ? '#5ea8ff' : '#3f3f4a' },
          style: {
            stroke: e.relation_type === 'UPDATED_BY' ? '#5ea8ff' : '#32323d',
            strokeWidth: e.relation_type === 'UPDATED_BY' ? 1.8 : 1.2,
          },
          labelStyle: { fill: '#9ca3af', fontSize: 9, fontFamily: 'JetBrains Mono, monospace' },
          labelBgStyle: { fill: '#0b0b0e', fillOpacity: 0.9 },
          labelBgPadding: [4, 2],
        }))
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load knowledge graph.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadGraph('', typeFilter);
  }, [typeFilter]);

  const onNodeClick = useCallback(async (_: React.MouseEvent, node: Node) => {
    setDetailLoading(true);
    try {
      const detail = await apiRequest<EntityDetail>(`/api/graph/entity/${node.id}?hops=1`);
      setSelectedDetail(detail);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to inspect entity.');
    } finally {
      setDetailLoading(false);
    }
  }, []);

  return (
    <div className="flex h-full flex-col overflow-hidden bg-[#070709]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#1b1b21] bg-[#0a0a0d] px-6 py-3.5">
        <div>
          <h1 className="text-sm font-semibold text-zinc-100">Knowledge Graph</h1>
          <p className="text-[11px] text-zinc-500">
            Interactive entity explorer · Backend: <span className="font-mono text-zinc-400">{providerLabel || 'loading...'}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              loadGraph(search, typeFilter);
            }}
            className="flex items-center gap-1.5"
          >
            <div className="relative">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-zinc-500" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search entity..."
                className="w-48 rounded-lg border border-[#24242d] bg-[#08080b] py-1.5 pl-8 pr-2.5 text-xs text-zinc-200 placeholder-zinc-600 focus:border-[#5ea8ff]/60 focus:outline-none"
              />
            </div>
            <button type="submit" className="rounded-lg border border-[#262630] bg-[#131318] px-2.5 py-1.5 text-xs text-zinc-200">
              Find
            </button>
          </form>

          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value)}
            className="rounded-lg border border-[#24242d] bg-[#08080b] px-2.5 py-1.5 text-xs text-zinc-300"
          >
            <option value="">All node types</option>
            {NODE_TYPES.map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </div>
      </div>

      {error && <div className="p-4 pb-0"><ErrorBanner message={error} onDismiss={() => setError('')} /></div>}

      <div className="relative flex flex-1 overflow-hidden">
        <div className="flex-1">
          {loading ? (
            <LoadingState label="Building knowledge graph..." />
          ) : nodes.length === 0 ? (
            <div className="p-8">
              <EmptyState
                icon={<Network className="h-6 w-6" />}
                title="No graph entities yet"
                description="Entities and relationships are automatically created when memories are extracted from conversations."
              />
            </div>
          ) : (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeClick={onNodeClick}
              fitView
              proOptions={{ hideAttribution: true }}
            >
              <Background color="#1d1d24" gap={24} size={1} />
              <Controls />
              <MiniMap
                nodeColor={(n) => nodeTypeColor((n.data?.raw as GraphNodeDTO)?.node_type || 'fact')}
                maskColor="rgba(7, 7, 9, 0.78)"
                style={{ backgroundColor: '#0e0e13', border: '1px solid #24242c' }}
              />
            </ReactFlow>
          )}

          {/* Legend */}
          <div className="pointer-events-none absolute bottom-4 left-16 flex flex-wrap gap-2 rounded-lg border border-[#22222a] bg-[#0c0c10]/90 px-3 py-1.5 text-[10px] text-zinc-400">
            {NODE_TYPES.map((t) => (
              <span key={t} className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full" style={{ backgroundColor: nodeTypeColor(t) }} />
                {t}
              </span>
            ))}
          </div>
        </div>

        {/* Selected node inspector */}
        {(selectedDetail || detailLoading) && (
          <div className="w-80 shrink-0 overflow-y-auto border-l border-[#1b1b21] bg-[#0a0a0d] p-4">
            <div className="flex items-center justify-between border-b border-[#1c1c23] pb-3">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">Entity Details</h2>
              <button onClick={() => setSelectedDetail(null)} className="rounded p-1 text-zinc-500 hover:bg-[#191921]">
                <X className="h-4 w-4" />
              </button>
            </div>
            {detailLoading ? (
              <LoadingState label="Loading neighborhood..." />
            ) : selectedDetail ? (
              <div className="mt-4 space-y-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="h-2.5 w-2.5 rounded-full" style={{ backgroundColor: nodeTypeColor(selectedDetail.node.node_type) }} />
                    <span className="text-sm font-semibold text-zinc-100">{selectedDetail.node.label}</span>
                  </div>
                  <div className="mt-1 text-[11px] capitalize text-zinc-500">{selectedDetail.node.node_type}</div>
                </div>

                <div>
                  <div className="mb-2 text-[10px] font-medium uppercase tracking-wide text-zinc-500">
                    Connected Entities ({selectedDetail.neighbors.length})
                  </div>
                  <div className="space-y-1.5">
                    {selectedDetail.neighbors.map((nb) => (
                      <div key={nb.id} className="flex items-center justify-between rounded-md border border-[#1d1d24] bg-[#0e0e13] px-2.5 py-1.5 text-xs">
                        <span className="inline-flex items-center gap-1.5 text-zinc-200">
                          <span className="h-2 w-2 rounded-full" style={{ backgroundColor: nodeTypeColor(nb.node_type) }} />
                          {nb.label}
                        </span>
                        <span className="text-[10px] text-zinc-500">{nb.node_type}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mb-2 text-[10px] font-medium uppercase tracking-wide text-zinc-500">
                    Relationships ({selectedDetail.edges.length})
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {Array.from(new Set(selectedDetail.edges.map((e) => e.relation_type))).map((rel) => (
                      <span key={rel} className="rounded border border-[#24242f] bg-[#131318] px-2 py-0.5 font-mono text-[10px] text-[#7cb9ff]">
                        {rel}
                      </span>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mb-2 text-[10px] font-medium uppercase tracking-wide text-zinc-500">
                    Connected Memories ({selectedDetail.connected_memories.length})
                  </div>
                  <div className="space-y-2">
                    {selectedDetail.connected_memories.map((m) => (
                      <div key={m.memory_id} className="rounded-lg border border-[#1d1d24] bg-[#0e0e13] p-2.5 text-xs">
                        <p className="text-zinc-200">{m.content}</p>
                        <div className="mt-1.5 flex items-center gap-1.5">
                          <StatusBadge status={m.status} />
                          <span className="text-[10px] text-zinc-500">imp {Math.round(m.importance_score * 100)}%</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            ) : null}
          </div>
        )}
      </div>
    </div>
  );
}
