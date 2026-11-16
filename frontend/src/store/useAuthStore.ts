import { create } from 'zustand';

export interface User {
  id: string;
  username: string;
  full_name: string;
  status: string;
}

export interface Division {
  id: string;
  code: string;
  label: string;
  role: string;
}

interface AuthState {
  token: string | null;
  user: User | null;
  divisions: Division[];
  activeDivisionId: string | null;
  mustChangePassword: boolean;
  isDivisionModalOpen: boolean;

  setAuth: (token: string, user: User, divisions: Division[], activeDivisionId: string | null, mustChangePassword?: boolean) => void;
  setToken: (token: string) => void;
  setActiveDivision: (token: string, activeDivisionId: string) => void;
  openDivisionModal: () => void;
  closeDivisionModal: () => void;
  clearAuth: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: null,
  user: null,
  divisions: [],
  activeDivisionId: null,
  mustChangePassword: false,
  isDivisionModalOpen: false,

  setAuth: (token, user, divisions, activeDivisionId, mustChangePassword = false) =>
    set({ token, user, divisions, activeDivisionId, mustChangePassword }),

  setToken: (token) => set({ token }),

  setActiveDivision: (token, activeDivisionId) => set({ token, activeDivisionId }),

  openDivisionModal: () => set({ isDivisionModalOpen: true }),

  closeDivisionModal: () => set({ isDivisionModalOpen: false }),

  clearAuth: () =>
    set({
      token: null,
      user: null,
      divisions: [],
      activeDivisionId: null,
      mustChangePassword: false,
      isDivisionModalOpen: false,
    }),
}));
