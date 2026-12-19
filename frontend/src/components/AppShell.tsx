import React from 'react';
import {
  Activity,
  Brain,
  Database,
  LayoutDashboard,
  LogOut,
  MessageSquare,
  MessagesSquare,
  Network,
  Settings,
  AlertTriangle,
} from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';

export type NavKey =
  | 'overview'
  | 'chat'
  | 'memories'
  | 'graph'
  | 'conversations'
  | 'analytics'
  | 'settings';

const NAV_ITEMS: Array<{ key: NavKey; label: string; icon: React.ReactNode }> = [
  { key: 'overview', label: 'Overview', icon: <LayoutDashboard className="h-4 w-4" /> },
  { key: 'chat', label: 'Chat', icon: <MessageSquare className="h-4 w-4" /> },
  { key: 'memories', label: 'Memory Explorer', icon: <Database className="h-4 w-4" /> },
  { key: 'graph', label: 'Knowledge Graph', icon: <Network className="h-4 w-4" /> },
  { key: 'conversations', label: 'Conversations', icon: <MessagesSquare className="h-4 w-4" /> },
  { key: 'analytics', label: 'Memory Analytics', icon: <Activity className="h-4 w-4" /> },
  { key: 'settings', label: 'Settings', icon: <Settings className="h-4 w-4" /> },
];

export function AppShell({
  active,
  onNavigate,
  children,
}: {
  active: NavKey;
  onNavigate: (k: NavKey) => void;
  children: React.ReactNode;
}) {
  const { user, logout, hasMockedServices } = useAuth();

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#070709] text-zinc-100">
      <aside className="flex w-60 shrink-0 flex-col border-r border-[#1b1b21] bg-[#0a0a0d]">
        <div className="flex items-center gap-2.5 border-b border-[#1b1b21] px-4 py-4">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-[#2a2a33] bg-[#111116]">
            <Brain className="h-4 w-4 text-[#5ea8ff]" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold tracking-tight text-zinc-100">MemoryRAG</div>
            <div className="truncate text-[11px] text-zinc-500">An AI That Remembers.</div>
          </div>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
          {NAV_ITEMS.map((item) => {
            const isActive = active === item.key;
            return (
              <button
                key={item.key}
                onClick={() => onNavigate(item.key)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-[13px] font-medium transition-colors ${
                  isActive
                    ? 'bg-[#15151b] text-zinc-100 border border-[#262630]'
                    : 'text-zinc-400 hover:bg-[#111115] hover:text-zinc-200 border border-transparent'
                }`}
              >
                <span className={isActive ? 'text-[#5ea8ff]' : 'text-zinc-500'}>{item.icon}</span>
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="space-y-2.5 border-t border-[#1b1b21] p-3">
          {hasMockedServices && (
            <button
              onClick={() => onNavigate('settings')}
              className="flex w-full items-start gap-2 rounded-lg border border-amber-500/20 bg-amber-500/5 px-2.5 py-2 text-left transition-colors hover:bg-amber-500/10"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
              <div>
                <div className="text-[11px] font-medium text-amber-300">Demo / Mock Mode</div>
                <div className="text-[10px] leading-snug text-zinc-500">
                  Some services are mocked. Click to view setup.
                </div>
              </div>
            </button>
          )}

          <div className="flex items-center justify-between gap-2 rounded-lg border border-[#1d1d24] bg-[#0e0e12] px-2.5 py-2">
            <div className="min-w-0">
              <div className="truncate text-xs font-medium text-zinc-200">{user?.full_name || user?.email}</div>
              <div className="truncate text-[10px] text-zinc-500">{user?.email}</div>
            </div>
            <button
              onClick={logout}
              title="Sign out"
              className="rounded-md p-1.5 text-zinc-500 transition-colors hover:bg-[#191921] hover:text-zinc-200"
            >
              <LogOut className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </aside>

      <main className="flex-1 overflow-hidden">{children}</main>
    </div>
  );
}
