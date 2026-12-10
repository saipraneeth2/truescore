import { create } from 'zustand';

import { api, errorMessage } from '../api/client';
import type { Features } from '../api/types';
import { failed, idle, loading, ready, type Resource } from './resource';

export interface FeaturesStoreState {
  features: Resource<Features>;
  load: () => Promise<void>;
}

/** What the server can do, fetched once; until it arrives, optional features stay hidden. */
export const useFeaturesStore = create<FeaturesStoreState>()((set, get) => ({
  features: idle<Features>(),

  load: async () => {
    const current = get().features;
    if (current.status === 'ready' || current.status === 'loading') {
      return;
    }
    set({ features: loading(current) });
    try {
      set({ features: ready(await api.getFeatures()) });
    } catch (error) {
      set({ features: failed(errorMessage(error), get().features) });
    }
  },
}));

export function useLabelReaderAvailable(): boolean {
  return useFeaturesStore((state) => state.features.data?.labelReader === true);
}
