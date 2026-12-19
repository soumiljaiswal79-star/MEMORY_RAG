export interface ApiMeta {
  timestamp: string;
  request_id: string;
  mode: Record<string, string>;
  has_mocked_services: boolean;
}

export interface ApiEnvelope<T> {
  success: boolean;
  data: T;
  error: { code: string; message: string; details?: unknown } | null;
  meta: ApiMeta;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_demo: boolean;
  created_at: string;
}

export interface ComponentStatus {
  name: string;
  mode: 'real' | 'mock' | 'fallback';
  provider: string;
  connected: boolean;
  detail: string;
  setup_hint: string;
}

export interface MemoryItem {
  memory_id: string;
  content: string;
  category: string;
  entities: string[];
  importance_score: number;
  confidence_score: number;
  statement_source: string;
  source_conversation_id: string | null;
  source_conversation_title?: string;
  source_conversation_refs?: Array<{ conversation_id: string; title?: string; timestamp?: string }>;
  status: 'current' | 'historical' | 'updated' | 'expired' | 'temporary' | string;
  topic_key?: string;
  superseded_by_id?: string | null;
  supersedes_id?: string | null;
  access_count?: number;
  is_demo?: boolean;
  created_at: string;
  updated_at?: string;
  // retrieval metadata when returned from search / chat
  vector_score?: number;
  bm25_score?: number;
  rerank_score?: number;
  final_score?: number;
  sources?: string[];
}

export interface MemoryHistoryItem {
  id: string;
  change_type: string;
  previous_content: string | null;
  new_content: string;
  previous_status: string | null;
  new_status: string;
  note: string;
  created_at: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  summary: string;
  message_count: number;
  memory_count: number;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  memories_used: MemoryItem[];
  extracted_memory_ids: string[];
  provider_mode?: string;
  latency_ms?: number;
  created_at: string;
}

export interface ContradictionItem {
  id: string;
  classification: string;
  reason: string;
  confidence: number;
  status: string;
  resolution_note: string;
  existing_memory: MemoryItem | null;
  new_memory: MemoryItem | null;
  created_at: string;
  resolved_at: string | null;
}

export interface GraphNodeDTO {
  id: string;
  node_key: string;
  label: string;
  node_type: string;
  memory_count: number;
  memory_ids: string[];
  properties: Record<string, unknown>;
}

export interface GraphEdgeDTO {
  id: string;
  source: string;
  target: string;
  relation_type: string;
  weight: number;
  memory_ids: string[];
}

export interface EvaluationResult {
  id: string;
  run_mode: string;
  dataset_size: number;
  metrics_vector_only: Record<string, number>;
  metrics_memoryrag: Record<string, number>;
  case_results: Array<{
    id: string;
    type: string;
    query: string;
    vector_only: { returned_keys: string[]; precision: number; recall: number; latency_ms: number };
    memoryrag: { returned_keys: string[]; precision: number; recall: number; latency_ms: number; temporal_ok: boolean | null };
  }>;
  contradiction_cases?: Array<{ expected: string; predicted: string; confidence: number; ok: boolean; reason: string }>;
  notes: string;
  created_at: string;
}

export interface UserPreferences {
  llm_provider: 'auto' | 'gemini' | 'openai' | 'mock';
  llm_model: string;
  top_k: number;
  similarity_threshold: number;
  graph_hops: number;
  extraction_enabled: boolean;
  importance_threshold: number;
  temporal_detection_enabled: boolean;
  contradiction_detection_enabled: boolean;
  auto_consolidate: boolean;
  updated_at?: string;
}
