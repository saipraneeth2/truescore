import { resolveApiBaseUrl } from './config';
import type {
  AlternativesResponse,
  Features,
  LabelPhoto,
  Methodology,
  ProductSearchResponse,
  ProductWithScore,
  ScoreBreakdown,
} from './types';

export class ApiError extends Error {
  /** HTTP status, or null when the server could not be reached at all. */
  readonly status: number | null;

  constructor(message: string, status: number | null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

export interface ApiClient {
  readonly baseUrl: string;
  searchProducts(query: string): Promise<ProductSearchResponse>;
  getProductByBarcode(barcode: string): Promise<ProductWithScore>;
  getProduct(productId: number): Promise<ProductWithScore>;
  getScoreBreakdown(productId: number): Promise<ScoreBreakdown>;
  getAlternatives(productId: number, limit?: number): Promise<AlternativesResponse>;
  getMethodology(): Promise<Methodology>;
  getFeatures(): Promise<Features>;
  /** Send label photos for the barcode; the product comes back filled in and rescored. */
  readLabel(barcode: string, photos: LabelPhoto[]): Promise<ProductWithScore>;
}

function hasDetail(body: unknown): body is { detail: string } {
  return typeof body === 'object' && body !== null && typeof (body as { detail?: unknown }).detail === 'string';
}

export function createApiClient(baseUrl: string, fetchImpl: FetchLike = (input, init) => fetch(input, init)): ApiClient {
  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    let response: Response;
    try {
      response = await fetchImpl(`${baseUrl}${path}`, {
        ...init,
        headers: { Accept: 'application/json', ...(init.body ? { 'Content-Type': 'application/json' } : {}) },
      });
    } catch {
      throw new ApiError(`Can't reach the TrueScore server at ${baseUrl}. Check that the API is running.`, null);
    }
    if (!response.ok) {
      const body: unknown = await response.json().catch(() => null);
      const message = hasDetail(body) ? body.detail : `The server answered with status ${response.status}.`;
      throw new ApiError(message, response.status);
    }
    return (await response.json()) as T;
  }

  const get = <T>(path: string): Promise<T> => request<T>(path);
  const post = <T>(path: string, body: unknown): Promise<T> =>
    request<T>(path, { method: 'POST', body: JSON.stringify(body) });

  return {
    baseUrl,
    searchProducts: (query) => get(`/api/v1/products?q=${encodeURIComponent(query)}&limit=30`),
    getProductByBarcode: (barcode) => get(`/api/v1/products/barcode/${encodeURIComponent(barcode)}`),
    getProduct: (productId) => get(`/api/v1/products/${productId}`),
    getScoreBreakdown: (productId) => get(`/api/v1/products/${productId}/score`),
    getAlternatives: (productId, limit = 3) => get(`/api/v1/products/${productId}/alternatives?limit=${limit}`),
    getMethodology: () => get('/api/v1/methodology'),
    getFeatures: () => get('/api/v1/features'),
    readLabel: (barcode, photos) =>
      post(`/api/v1/products/barcode/${encodeURIComponent(barcode)}/label`, { images: photos }),
  };
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return 'Something went wrong. Please try again.';
}

export const api: ApiClient = createApiClient(resolveApiBaseUrl());
