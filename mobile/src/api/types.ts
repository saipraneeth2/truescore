/** Response types of the TrueScore API (backend/app/schemas.py), camelCase as served. */

export type Band = 'red' | 'amber' | 'green';
export type ScoreStatus = 'scored' | 'insufficient_data';

export interface SourceCount {
  name: string;
  /** "data" sources feed attribute sub-scores; "reviews" sources count surviving reviews. */
  kind: 'data' | 'reviews';
  count: number;
}

export interface ReasonCount {
  code: string;
  label: string;
  count: number;
}

export interface ScoreSummary {
  status: ScoreStatus;
  trueScore: number | null;
  band: Band | null;
  bandLabel: string | null;
  verdict: string;
  confidence: number;
  methodologyVersion: string;
  configHash: string;
  reviewCount: number;
  excludedReviewCount: number;
  sources: SourceCount[];
  missingFields: string[];
  insufficientReasons: string[];
  lastUpdated: string;
  dataAsOf: string;
}

export interface SubScore {
  key: string;
  label: string;
  description: string;
  score: number | null;
  weight: number;
  weightedContribution: number | null;
  confidence: number;
  sources: string[];
  sourceCount: number;
  missingFields: string[];
  detail: string;
}

export interface ReviewStats {
  total: number;
  included: number;
  excluded: number;
  downWeighted: number;
  effectiveSampleSize: number;
  realUserScore: number | null;
  unfilteredRealUserScore: number | null;
  exclusionThreshold: number;
  minimumEffectiveReviews: number;
  excludedByReason: ReasonCount[];
  flaggedByReason: ReasonCount[];
}

export interface ScoreBreakdown extends ScoreSummary {
  productId: number;
  adapter: string;
  adapterLabel: string;
  subScores: SubScore[];
  reviewStats: ReviewStats;
}

export interface Product {
  id: number;
  barcode: string;
  name: string;
  brand: string;
  category: string;
  subcategory: string;
  price: number | null;
  currency: string;
  description: string;
  attributes: Record<string, unknown>;
}

export interface ProductWithScore extends Product {
  score: ScoreSummary;
}

export interface ProductSearchResponse {
  query: string | null;
  items: ProductWithScore[];
}

export interface Alternative {
  product: Product;
  score: ScoreSummary;
  scoreDelta: number | null;
  reason: string;
  reasonKey: string | null;
}

export interface AlternativesResponse {
  productId: number;
  category: string;
  subcategory: string;
  currentScore: number | null;
  alternatives: Alternative[];
}

export interface MethodologyBand {
  key: Band;
  label: string;
  min: number;
  max: number;
}

export interface MethodologySignal {
  code: string;
  label: string;
  description: string;
  multiplier: number;
  parameters: Record<string, unknown>;
}

export interface MethodologySubScore {
  key: string;
  label: string;
  description: string;
  weight: number;
  rawWeight: number;
}

export interface MethodologyAdapter {
  key: string;
  label: string;
  categories: string[];
  isFallback: boolean;
  subScores: MethodologySubScore[];
}

export interface Methodology {
  methodologyVersion: string;
  configHash: string;
  bands: MethodologyBand[];
  authenticity: {
    exclusionThreshold: number;
    minEffectiveReviews: number;
    confidenceK: number;
    signals: MethodologySignal[];
  };
  adapters: MethodologyAdapter[];
}
