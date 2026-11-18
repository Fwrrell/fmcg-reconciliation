import { create } from 'zustand';

export interface User {
  id: string;
  username: string;
  full_name: string;
  status: string;
  is_admin: boolean;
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
  /** Platform superadmin flag; independent of the per-division role. */
  isAdmin: boolean;

  setAuth: (
    token: string,
    user: User,
    divisions: Division[],
    activeDivisionId: string | null,
    mustChangePassword?: boolean,
    isAdmin?: boolean
  ) => void;
  setToken: (token: string) => void;
  setActiveDivision: (token: string, activeDivisionId: string) => void;
  openDivisionModal: () => void;
  closeDivisionModal: () => void;
  setMustChangePassword: (mustChangePassword: boolean) => void;
  clearAuth: () => void;
}

export const useAuthStore = create<AuthState>((set) => ({
  token: null,
  user: null,
  divisions: [],
  activeDivisionId: null,
  mustChangePassword: false,
  isDivisionModalOpen: false,
  isAdmin: false,

  setAuth: (token, user, divisions, activeDivisionId, mustChangePassword = false, isAdmin = false) =>
    set({ token, user, divisions, activeDivisionId, mustChangePassword, isAdmin }),

  setToken: (token) => set({ token }),

  setActiveDivision: (token, activeDivisionId) => set({ token, activeDivisionId }),

  openDivisionModal: () => set({ isDivisionModalOpen: true }),

  closeDivisionModal: () => set({ isDivisionModalOpen: false }),

  setMustChangePassword: (mustChangePassword) => set({ mustChangePassword }),

  clearAuth: () =>
    set({
      token: null,
      user: null,
      divisions: [],
      activeDivisionId: null,
      mustChangePassword: false,
      isDivisionModalOpen: false,
      isAdmin: false,
    }),
}));
