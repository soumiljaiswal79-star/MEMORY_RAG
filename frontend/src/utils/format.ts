export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 10);
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export function formatDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

export function categoryLabel(cat: string): string {
  return cat.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function statusStyles(status: string): string {
  switch (status) {
    case 'current':
      return 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20';
    case 'historical':
    case 'updated':
      return 'bg-zinc-500/10 text-zinc-400 border-zinc-500/20';
    case 'temporary':
      return 'bg-amber-500/10 text-amber-400 border-amber-500/20';
    case 'expired':
      return 'bg-rose-500/10 text-rose-400 border-rose-500/20';
    default:
      return 'bg-zinc-500/10 text-zinc-300 border-zinc-500/20';
  }
}

export function nodeTypeColor(type: string): string {
  switch (type) {
    case 'project':
      return '#5ea8ff';
    case 'technology':
      return '#34d399';
    case 'preference':
      return '#fbbf24';
    case 'person':
      return '#e4e4e7';
    case 'organization':
      return '#a78bfa';
    case 'event':
      return '#94a3b8';
    default:
      return '#71717a';
  }
}
