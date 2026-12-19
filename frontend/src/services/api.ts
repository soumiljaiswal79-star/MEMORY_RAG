const TOKEN_KEY = 'memoryrag_jwt';

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(message: string, code = 'API_ERROR', status = 400) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(path, { ...options, headers });
  const json = await res.json().catch(() => null);
  if (!res.ok || !json || json.success === false) {
    const errMsg = json?.error?.message || `Request failed (${res.status})`;
    const errCode = json?.error?.code || 'REQUEST_FAILED';
    throw new ApiError(errMsg, errCode, res.status);
  }
  return json.data as T;
}

export async function streamChat(
  body: { message: string; conversation_id?: string | null; include_historical?: boolean },
  handlers: {
    onMeta: (data: { conversation: { id: string; title: string }; memories_used: unknown[]; retrieval: Record<string, unknown> }) => void;
    onToken: (token: string) => void;
    onDone: (data: Record<string, unknown>) => void;
    onError: (msg: string) => void;
  }
): Promise<void> {
  const token = getToken();
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ ...body, stream: true }),
  });

  if (!res.ok || !res.body) {
    const errText = await res.text().catch(() => 'Stream failed');
    handlers.onError(errText);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split('\n\n');
    buffer = chunks.pop() || '';
    for (const chunk of chunks) {
      const lines = chunk.split('\n');
      let event = 'message';
      let dataStr = '';
      for (const line of lines) {
        if (line.startsWith('event:')) event = line.slice(6).trim();
        if (line.startsWith('data:')) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      try {
        const parsed = JSON.parse(dataStr);
        if (event === 'meta') handlers.onMeta(parsed);
        else if (event === 'token') handlers.onToken(parsed.token || '');
        else if (event === 'done') handlers.onDone(parsed);
      } catch {
        // skip malformed chunk
      }
    }
  }
}
