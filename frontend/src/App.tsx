import React, { useState } from 'react';
import { AuthProvider, useAuth } from './contexts/AuthContext';
import { AppShell, type NavKey } from './components/AppShell';
import { LoadingState } from './components/ui';
import { LoginPage } from './pages/LoginPage';
import { OverviewPage } from './pages/OverviewPage';
import { ChatPage } from './pages/ChatPage';
import { MemoryExplorerPage } from './pages/MemoryExplorerPage';
import { KnowledgeGraphPage } from './pages/KnowledgeGraphPage';
import { ConversationsPage } from './pages/ConversationsPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { SettingsPage } from './pages/SettingsPage';

function Workspace() {
  const { user, loading } = useAuth();
  const [active, setActive] = useState<NavKey>('overview');
  const [openConvId, setOpenConvId] = useState<string | null>(null);

  if (loading) {
    return (
      <div className="flex h-screen items-center justify-center bg-[#070709]">
        <LoadingState label="Connecting to MemoryRAG..." />
      </div>
    );
  }

  if (!user) return <LoginPage />;

  const handleOpenConversation = (id: string) => {
    setOpenConvId(id);
    setActive('chat');
  };

  return (
    <AppShell active={active} onNavigate={setActive}>
      {active === 'overview' && <OverviewPage onNavigate={setActive} onOpenConversation={handleOpenConversation} />}
      {active === 'chat' && (
        <ChatPage initialConversationId={openConvId} onClearInitial={() => setOpenConvId(null)} />
      )}
      {active === 'memories' && <MemoryExplorerPage />}
      {active === 'graph' && <KnowledgeGraphPage />}
      {active === 'conversations' && <ConversationsPage onOpenConversation={handleOpenConversation} />}
      {active === 'analytics' && <AnalyticsPage />}
      {active === 'settings' && <SettingsPage />}
    </AppShell>
  );
}

export default function App() {
  return (
    <AuthProvider>
      <Workspace />
    </AuthProvider>
  );
}
