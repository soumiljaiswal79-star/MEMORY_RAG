import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { LoginPage } from '../pages/LoginPage';
import { AuthProvider } from '../contexts/AuthContext';
import { categoryLabel, statusStyles } from '../utils/format';

beforeEach(() => {
  globalThis.fetch = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      success: true,
      data: {
        has_mocked_services: true,
        integrations: {
          llm: { name: 'llm', mode: 'mock', provider: 'mock', connected: true, detail: 'mock', setup_hint: '' },
        },
      },
    }),
  }) as unknown as typeof fetch;
});

describe('MemoryRAG frontend', () => {
  it('formats categories and status badges properly', () => {
    expect(categoryLabel('technical_decision')).toBe('Technical Decision');
    expect(statusStyles('current')).toContain('emerald');
    expect(statusStyles('historical')).toContain('zinc');
  });

  it('renders login page with demo account option and honest mock notice', async () => {
    render(
      <AuthProvider>
        <LoginPage />
      </AuthProvider>
    );
    expect(screen.getByText('MemoryRAG')).toBeInTheDocument();
    expect(screen.getByText(/Use seeded demo account/i)).toBeInTheDocument();
    expect(screen.getByText(/Strict per-user memory isolation/i)).toBeInTheDocument();
  });
});
