import { create } from 'zustand';
import { login as apiLogin, logout as apiLogout, getMe } from '@/lib/api';
import type { User } from '@/types/api';

const TOKEN_KEY = 'factorymind_token';

interface AuthState {
  user: User | null;
  token: string | null;
  isAuthenticated: boolean;
  /** False until restore() has read the saved token: the server cannot know it. */
  isRestored: boolean;
  isLoading: boolean;
  restore: () => void;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  fetchMe: () => Promise<void>;
}

export const useAuthStore = create<AuthState>((set) => ({
  user: null,
  token: null,
  isAuthenticated: false,
  isRestored: false,
  isLoading: false,

  // Called in an effect, after the first render, which must equal the server's
  restore: () => {
    const token = localStorage.getItem(TOKEN_KEY);
    set({ token, isAuthenticated: !!token, isRestored: true });
  },

  login: async (username, password) => {
    set({ isLoading: true });
    try {
      const auth = await apiLogin(username, password);
      if (typeof window !== 'undefined') {
        localStorage.setItem(TOKEN_KEY, auth.access_token);
      }
      set({ token: auth.access_token, isAuthenticated: true, isRestored: true, isLoading: false });
    } catch (err) {
      set({ isLoading: false });
      throw err;
    }
  },

  logout: async () => {
    try {
      await apiLogout();
    } catch {
      // ignore logout errors
    }
    if (typeof window !== 'undefined') {
      localStorage.removeItem(TOKEN_KEY);
    }
    set({ user: null, token: null, isAuthenticated: false });
  },

  fetchMe: async () => {
    set({ isLoading: true });
    try {
      const user = await getMe();
      set({ user, isLoading: false });
    } catch {
      set({ isLoading: false });
    }
  },
}));
