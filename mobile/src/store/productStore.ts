import { create } from 'zustand';

import { api, errorMessage } from '../api/client';
import type { AlternativesResponse, LabelPhoto, ProductWithScore, ScoreBreakdown } from '../api/types';
import { failed, loading, ready, type Resource } from './resource';

const MAX_RECENT = 8;

export interface ProductStoreState {
  products: Record<number, Resource<ProductWithScore>>;
  breakdowns: Record<number, Resource<ScoreBreakdown>>;
  alternatives: Record<number, Resource<AlternativesResponse>>;
  recentIds: number[];
  /** Load a product unless it is already loaded (pass force to refresh it). */
  loadProduct: (productId: number, options?: { force?: boolean }) => Promise<void>;
  /** Look a barcode up and cache the product. Resolves to its id; rejects with an ApiError. */
  loadByBarcode: (barcode: string) => Promise<number>;
  /** Send label photos; stores the rescored product, drops its stale breakdown and alternatives, returns its id. */
  readLabel: (barcode: string, photos: LabelPhoto[]) => Promise<number>;
  loadBreakdown: (productId: number, options?: { force?: boolean }) => Promise<void>;
  loadAlternatives: (productId: number, options?: { force?: boolean }) => Promise<void>;
  /** Put products that arrived some other way (e.g. search results) in the cache. */
  remember: (products: ProductWithScore[]) => void;
  reset: () => void;
}

const initialState = {
  products: {},
  breakdowns: {},
  alternatives: {},
  recentIds: [],
} satisfies Pick<ProductStoreState, 'products' | 'breakdowns' | 'alternatives' | 'recentIds'>;

function withRecent(recentIds: number[], productId: number): number[] {
  return [productId, ...recentIds.filter((id) => id !== productId)].slice(0, MAX_RECENT);
}

export const useProductStore = create<ProductStoreState>()((set, get) => ({
  ...initialState,

  loadProduct: async (productId, options) => {
    const current = get().products[productId];
    if (!options?.force && (current?.status === 'ready' || current?.status === 'loading')) {
      if (current.status === 'ready') {
        set((state) => ({ recentIds: withRecent(state.recentIds, productId) }));
      }
      return;
    }
    set((state) => ({ products: { ...state.products, [productId]: loading(current) } }));
    try {
      const product = await api.getProduct(productId);
      set((state) => ({
        products: { ...state.products, [productId]: ready(product) },
        recentIds: withRecent(state.recentIds, productId),
      }));
    } catch (error) {
      set((state) => ({
        products: { ...state.products, [productId]: failed(errorMessage(error), state.products[productId]) },
      }));
    }
  },

  loadByBarcode: async (barcode) => {
    const product = await api.getProductByBarcode(barcode.trim());
    set((state) => ({
      products: { ...state.products, [product.id]: ready(product) },
      recentIds: withRecent(state.recentIds, product.id),
    }));
    return product.id;
  },

  loadBreakdown: async (productId, options) => {
    const current = get().breakdowns[productId];
    if (!options?.force && (current?.status === 'ready' || current?.status === 'loading')) {
      return;
    }
    set((state) => ({ breakdowns: { ...state.breakdowns, [productId]: loading(current) } }));
    try {
      const breakdown = await api.getScoreBreakdown(productId);
      set((state) => ({ breakdowns: { ...state.breakdowns, [productId]: ready(breakdown) } }));
    } catch (error) {
      set((state) => ({
        breakdowns: { ...state.breakdowns, [productId]: failed(errorMessage(error), state.breakdowns[productId]) },
      }));
    }
  },

  loadAlternatives: async (productId, options) => {
    const current = get().alternatives[productId];
    if (!options?.force && (current?.status === 'ready' || current?.status === 'loading')) {
      return;
    }
    set((state) => ({ alternatives: { ...state.alternatives, [productId]: loading(current) } }));
    try {
      const alternatives = await api.getAlternatives(productId);
      set((state) => ({ alternatives: { ...state.alternatives, [productId]: ready(alternatives) } }));
    } catch (error) {
      set((state) => ({
        alternatives: {
          ...state.alternatives,
          [productId]: failed(errorMessage(error), state.alternatives[productId]),
        },
      }));
    }
  },

  readLabel: async (barcode, photos) => {
    const product = await api.readLabel(barcode, photos);
    set((state) => {
      const breakdowns = { ...state.breakdowns };
      const alternatives = { ...state.alternatives };
      delete breakdowns[product.id];
      delete alternatives[product.id];
      return {
        products: { ...state.products, [product.id]: ready(product) },
        breakdowns,
        alternatives,
        recentIds: withRecent(state.recentIds, product.id),
      };
    });
    return product.id;
  },

  remember: (products) => {
    set((state) => {
      const next = { ...state.products };
      for (const product of products) {
        next[product.id] = ready(product);
      }
      return { products: next };
    });
  },

  reset: () => set(initialState),
}));
