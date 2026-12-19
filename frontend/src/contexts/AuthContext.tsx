import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiRequest, getToken, setToken } from '../services/api';
import type { ComponentStatus, User } from '../types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  integrations: Record<string, ComponentStatus>;
  hasMockedServices: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, fullName: string) => Promise<void>;
  logout: () => void;
  refreshHealth: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [integrations, setIntegrations] = useState<Record<string, ComponentStatus>>({});
  const [hasMockedServices, setHasMockedServices] = useState(true);

  const refreshHealth = async () => {
    try {
      const data = await apiRequest<{ has_mocked_services: boolean; integrations: Record<string, ComponentStatus> }>(
        '/api/health'
      );
      setIntegrations(data.integrations || {});
      setHasMockedServices(Boolean(data.has_mocked_services));
    } catch {
      // backend may be starting
    }
  };

  useEffect(() => {
    let active = true;
    const boot = async () => {
      await refreshHealth();
      const tok = getToken();
      if (!tok) {
        if (active) setLoading(false);
        return;
      }
      try {
        const res = await apiRequest<{ user: User }>('/api/auth/me');
        if (active) setUser(res.user);
      } catch {
        setToken(null);
      } finally {
        if (active) setLoading(false);
      }
    };
    boot();
    return () => {
      active = false;
    };
  }, []);

  const login = async (email: string, password: string) => {
    const res = await apiRequest<{ access_token: string; user: User }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setToken(res.access_token);
    setUser(res.user);
    await refreshHealth();
  };

  const register = async (email: string, password: string, fullName: string) => {
    const res = await apiRequest<{ access_token: string; user: User }>('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ email, password, full_name: fullName }),
    });
    setToken(res.access_token);
    setUser(res.user);
    await refreshHealth();
  };

  const logout = () => {
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, integrations, hasMockedServices, login, register, logout, refreshHealth }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
