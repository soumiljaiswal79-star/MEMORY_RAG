import React, { useState } from 'react';
import { Brain, ArrowRight, ShieldCheck, AlertTriangle } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { ErrorBanner } from '../components/ui';

export function LoginPage() {
  const { login, register, hasMockedServices } = useAuth();
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      if (mode === 'login') {
        await login(email, password);
      } else {
        await register(email, password, fullName);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const fillDemo = () => {
    setMode('login');
    setEmail('demo@memoryrag.local');
    setPassword('MemoryRAG2026!');
    setError('');
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-[#070709] px-4 py-10 text-zinc-100">
      <div className="w-full max-w-md space-y-6">
        <div className="flex flex-col items-center text-center">
          <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-xl border border-[#24242d] bg-[#0f0f13]">
            <Brain className="h-5 w-5 text-[#5ea8ff]" />
          </div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-100">MemoryRAG</h1>
          <p className="mt-1 text-xs text-zinc-500">An AI That Remembers — Long-Term Conversational Memory Engine</p>
        </div>

        <div className="rounded-xl border border-[#1f1f26] bg-[#0d0d10] p-6">
          <div className="mb-5 grid grid-cols-2 rounded-lg border border-[#1f1f26] bg-[#08080a] p-1 text-xs font-medium">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setError('');
              }}
              className={`rounded-md py-1.5 transition-colors ${
                mode === 'login' ? 'bg-[#17171d] text-zinc-100' : 'text-zinc-500 hover:text-zinc-300'
              }`}
            >
              Sign in
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setError('');
              }}
              className={`rounded-md py-1.5 transition-colors ${
                mode === 'register' ? 'bg-[#17171d] text-zinc-100' : 'text-zinc-500 hover:text-zinc-300'
              }`}
            >
              Create account
            </button>
          </div>

          {error && (
            <div className="mb-4">
              <ErrorBanner message={error} onDismiss={() => setError('')} />
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-3.5">
            {mode === 'register' && (
              <div>
                <label className="mb-1 block text-xs text-zinc-400">Full name</label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Alex Rivera"
                  className="w-full rounded-lg border border-[#24242c] bg-[#09090c] px-3 py-2 text-sm text-zinc-100 placeholder-zinc-600 focus:border-[#5ea8ff]/60 focus:outline-none"
                />
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs text-zinc-400">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full rounded-lg border border-[#24242c] bg-[#09090c] px-3 py-2 text-sm text-zinc-100 placeholder-zinc-600 focus:border-[#5ea8ff]/60 focus:outline-none"
              />
            </div>

            <div>
              <label className="mb-1 block text-xs text-zinc-400">Password</label>
              <input
                type="password"
                required
                minLength={mode === 'register' ? 8 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === 'register' ? 'Minimum 8 characters' : '••••••••'}
                className="w-full rounded-lg border border-[#24242c] bg-[#09090c] px-3 py-2 text-sm text-zinc-100 placeholder-zinc-600 focus:border-[#5ea8ff]/60 focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#5ea8ff] px-4 py-2 text-sm font-medium text-[#070709] transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <span>{submitting ? 'Authenticating...' : mode === 'login' ? 'Sign in' : 'Create account'}</span>
              <ArrowRight className="h-4 w-4" />
            </button>
          </form>

          <div className="mt-5 border-t border-[#1e1e25] pt-4">
            <button
              type="button"
              onClick={fillDemo}
              className="w-full rounded-lg border border-[#262630] bg-[#111116] px-3 py-2 text-xs text-zinc-300 transition-colors hover:border-[#363644] hover:text-zinc-100"
            >
              Use seeded demo account (<span className="font-mono text-zinc-400">demo@memoryrag.local</span>)
            </button>
            <p className="mt-2 text-center text-[11px] text-zinc-500">
              Includes clearly labelled demo conversations (CCTV analytics & Java → C++ update).
            </p>
          </div>
        </div>

        <div className="flex flex-col gap-2 rounded-lg border border-[#1d1d24] bg-[#0a0a0d] px-3.5 py-3 text-[11px] text-zinc-400">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            <span>Strict per-user memory isolation enforced via JWT on every endpoint.</span>
          </div>
          {hasMockedServices && (
            <div className="flex items-center gap-2 text-amber-300/90">
              <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
              <span>Mock/fallback providers active until real keys & DB services are configured in `.env`.</span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
