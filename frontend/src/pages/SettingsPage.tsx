import React, { useEffect, useState } from 'react';
import { Save, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../services/api';
import { ErrorBanner, LoadingState, SuccessBanner } from '../components/ui';
import { useAuth } from '../contexts/AuthContext';
import type { ComponentStatus, UserPreferences } from '../types';

interface SettingsPayload {
  preferences: UserPreferences;
  providers_configured: Record<string, boolean>;
  integrations: Record<string, ComponentStatus>;
  env_defaults: Record<string, string>;
}

export function SettingsPage() {
  const { refreshHealth } = useAuth();
  const [data, setData] = useState<SettingsPayload | null>(null);
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  useEffect(() => {
    const load = async () => {
      setLoading(true);
      try {
        const res = await apiRequest<SettingsPayload>('/api/settings');
        setData(res);
        setPrefs(res.preferences);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load settings.');
      } finally {
        setLoading(false);
      }
    };
    load();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prefs) return;
    setSaving(true);
    setError('');
    setNotice('');
    try {
      const res = await apiRequest<{ preferences: UserPreferences }>('/api/settings', {
        method: 'PUT',
        body: JSON.stringify(prefs),
      });
      setPrefs(res.preferences);
      await refreshHealth();
      setNotice('Settings persisted successfully.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save settings.');
    } finally {
      setSaving(false);
    }
  };

  if (loading || !prefs || !data) {
    return <div className="h-full overflow-y-auto p-6"><LoadingState label="Loading settings..." /></div>;
  }

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-4xl space-y-6">
        <div>
          <h1 className="text-lg font-semibold tracking-tight text-zinc-100">Settings & Integration Status</h1>
          <p className="text-xs text-zinc-500">
            Configure LLM provider selection, hybrid retrieval thresholds, and automatic memory extraction.
          </p>
        </div>

        {error && <ErrorBanner message={error} onDismiss={() => setError('')} />}
        {notice && <SuccessBanner message={notice} />}

        {/* Honest integration status table */}
        <div className="overflow-hidden rounded-xl border border-[#1f1f26] bg-[#0c0c10]">
          <div className="flex items-center justify-between border-b border-[#1c1c23] px-4 py-3">
            <h2 className="text-xs font-semibold text-zinc-200">Live Service & Integration Status</h2>
            <span className="inline-flex items-center gap-1.5 text-[11px] text-emerald-400">
              <ShieldCheck className="h-3.5 w-3.5" /> API keys stored only in backend `.env`
            </span>
          </div>
          <div className="divide-y divide-[#1a1a21]">
            {Object.values(data.integrations).map((comp) => (
              <div key={comp.name} className="flex flex-col gap-1 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium capitalize text-zinc-100">{comp.name.replace('_', ' ')}</span>
                    <span
                      className={`rounded-md border px-2 py-0.5 font-mono text-[10px] ${
                        comp.mode === 'real'
                          ? 'border-emerald-500/25 bg-emerald-500/10 text-emerald-400'
                          : 'border-amber-500/25 bg-amber-500/10 text-amber-300'
                      }`}
                    >
                      {comp.mode}
                    </span>
                    <span className="font-mono text-[10px] text-zinc-500">{comp.provider}</span>
                  </div>
                  <p className="mt-1 text-[11px] text-zinc-400">{comp.detail}</p>
                  {comp.setup_hint && (
                    <p className="mt-0.5 text-[10px] text-zinc-500">Setup: {comp.setup_hint}</p>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Persisted preferences */}
        <form onSubmit={handleSave} className="space-y-5 rounded-xl border border-[#1f1f26] bg-[#0c0c10] p-5">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">LLM & Retrieval Configuration</h2>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-zinc-400">LLM Provider</label>
              <select
                value={prefs.llm_provider}
                onChange={(e) => setPrefs({ ...prefs, llm_provider: e.target.value as UserPreferences['llm_provider'] })}
                className="w-full rounded-lg border border-[#262630] bg-[#08080b] px-3 py-2 text-xs text-zinc-200"
              >
                <option value="auto">Auto (Gemini → OpenAI → Mock)</option>
                <option value="gemini">Google Gemini {data.providers_configured.gemini ? '(configured)' : '(key missing)'}</option>
                <option value="openai">OpenAI {data.providers_configured.openai ? '(configured)' : '(key missing)'}</option>
                <option value="mock">Demo / Mock Synthesizer</option>
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs text-zinc-400">Model Override</label>
              <input
                value={prefs.llm_model}
                onChange={(e) => setPrefs({ ...prefs, llm_model: e.target.value })}
                placeholder="auto"
                className="w-full rounded-lg border border-[#262630] bg-[#08080b] px-3 py-2 font-mono text-xs text-zinc-200 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 flex justify-between text-xs text-zinc-400">
                <span>Top-K Retrieved Memories</span>
                <span className="font-mono text-zinc-200">{prefs.top_k}</span>
              </label>
              <input
                type="range"
                min={1}
                max={20}
                value={prefs.top_k}
                onChange={(e) => setPrefs({ ...prefs, top_k: Number(e.target.value) })}
                className="w-full accent-[#5ea8ff]"
              />
            </div>

            <div>
              <label className="mb-1 flex justify-between text-xs text-zinc-400">
                <span>Similarity Threshold</span>
                <span className="font-mono text-zinc-200">{prefs.similarity_threshold.toFixed(2)}</span>
              </label>
              <input
                type="range"
                min={0.05}
                max={0.85}
                step={0.05}
                value={prefs.similarity_threshold}
                onChange={(e) => setPrefs({ ...prefs, similarity_threshold: Number(e.target.value) })}
                className="w-full accent-[#5ea8ff]"
              />
            </div>

            <div>
              <label className="mb-1 flex justify-between text-xs text-zinc-400">
                <span>Graph Expansion Hops</span>
                <span className="font-mono text-zinc-200">{prefs.graph_hops}</span>
              </label>
              <input
                type="range"
                min={0}
                max={3}
                value={prefs.graph_hops}
                onChange={(e) => setPrefs({ ...prefs, graph_hops: Number(e.target.value) })}
                className="w-full accent-[#5ea8ff]"
              />
            </div>

            <div>
              <label className="mb-1 flex justify-between text-xs text-zinc-400">
                <span>Min Extraction Importance</span>
                <span className="font-mono text-zinc-200">{prefs.importance_threshold.toFixed(2)}</span>
              </label>
              <input
                type="range"
                min={0.1}
                max={0.9}
                step={0.05}
                value={prefs.importance_threshold}
                onChange={(e) => setPrefs({ ...prefs, importance_threshold: Number(e.target.value) })}
                className="w-full accent-[#5ea8ff]"
              />
            </div>
          </div>

          <div className="space-y-2.5 border-t border-[#1c1c23] pt-4 text-xs">
            {[
              { key: 'extraction_enabled', label: 'Automatic memory extraction after each user message' },
              { key: 'temporal_detection_enabled', label: 'Temporal memory engine (track updates & historical states)' },
              { key: 'contradiction_detection_enabled', label: 'Contradiction detection & user resolution queue' },
              { key: 'auto_consolidate', label: 'Flag automatic consolidation recommendations' },
            ].map((item) => (
              <label key={item.key} className="flex cursor-pointer items-center gap-2.5 text-zinc-300">
                <input
                  type="checkbox"
                  checked={Boolean(prefs[item.key as keyof UserPreferences])}
                  onChange={(e) => setPrefs({ ...prefs, [item.key]: e.target.checked })}
                  className="rounded border-zinc-700 bg-zinc-900 accent-[#5ea8ff]"
                />
                <span>{item.label}</span>
              </label>
            ))}
          </div>

          <div className="flex justify-end border-t border-[#1c1c23] pt-4">
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#5ea8ff] px-4 py-2 text-xs font-medium text-[#070709] hover:opacity-90 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? 'Saving...' : 'Save Settings'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
