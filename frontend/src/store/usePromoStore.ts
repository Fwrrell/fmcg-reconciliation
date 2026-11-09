import { create } from "zustand";

interface EntriPromoState {
  isEntriPromoModalOpen: boolean;

  openEntriPromoModal: () => void;
  closeEntriPromoModal: () => void;
  clearPromo: () => void;
}

export const usePromoStore = create<EntriPromoState>((set) => ({
  isEntriPromoModalOpen: false,

  openEntriPromoModal: () => set({ isEntriPromoModalOpen: true }),

  closeEntriPromoModal: () => set({ isEntriPromoModalOpen: false }),

  clearPromo: () =>
    set({
      isEntriPromoModalOpen: false,
    }),
}));
