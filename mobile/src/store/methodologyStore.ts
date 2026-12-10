import { create } from 'zustand';

import { api, errorMessage } from '../api/client';
import type { Methodology } from '../api/types';
import { failed, idle, loading, ready, type Resource } from './resource';

export interface MethodologyStoreState {
  methodology: Resource<Methodology>;
  load: (options?: { force?: boolean }) => Promise<void>;
}

export const useMethodologyStore = create<MethodologyStoreState>()((set, get) => ({
  methodology: idle<Methodology>(),

  load: async (options) => {
    const current = get().methodology;
    if (!options?.force && (current.status === 'ready' || current.status === 'loading')) {
      return;
    }
    set({ methodology: loading(current) });
    try {
      set({ methodology: ready(await api.getMethodology()) });
    } catch (error) {
      set({ methodology: failed(errorMessage(error), get().methodology) });
    }
  },
}));
