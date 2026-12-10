import { create } from 'zustand';

import { api, errorMessage } from '../api/client';
import type { ProductWithScore } from '../api/types';
import type { LoadStatus } from './resource';
import { useProductStore } from './productStore';

export interface SearchStoreState {
  query: string;
  status: LoadStatus;
  results: ProductWithScore[];
  error: string | null;
  setQuery: (query: string) => void;
  search: (query: string) => Promise<void>;
  clear: () => void;
}

let latestRequest = 0;

export const useSearchStore = create<SearchStoreState>()((set) => ({
  query: '',
  status: 'idle',
  results: [],
  error: null,

  setQuery: (query) => set({ query }),

  search: async (query) => {
    const trimmed = query.trim();
    if (!trimmed) {
      set({ status: 'idle', results: [], error: null });
      return;
    }
    const request = ++latestRequest;
    set({ status: 'loading', error: null });
    try {
      const response = await api.searchProducts(trimmed);
      if (request !== latestRequest) {
        return;
      }
      useProductStore.getState().remember(response.items);
      set({ status: 'ready', results: response.items });
    } catch (error) {
      if (request === latestRequest) {
        set({ status: 'error', error: errorMessage(error), results: [] });
      }
    }
  },

  clear: () => {
    latestRequest += 1;
    set({ query: '', status: 'idle', results: [], error: null });
  },
}));
