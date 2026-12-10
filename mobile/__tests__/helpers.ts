/**
 * Shared test setup. The fixtures are real responses captured from the seeded API
 * (backend/app/seed), so the components are tested against the payload the server
 * actually sends.
 */
import type { NativeStackScreenProps } from '@react-navigation/native-stack';

import type {
  AlternativesResponse,
  Methodology,
  ProductSearchResponse,
  ProductWithScore,
  ScoreBreakdown,
} from '../src/api/types';
import type { RootStackParamList } from '../src/navigation/types';
import { useMethodologyStore } from '../src/store/methodologyStore';
import { useProductStore } from '../src/store/productStore';
import { idle } from '../src/store/resource';
import { useSearchStore } from '../src/store/searchStore';
import alternativesEmptyJson from './fixtures/alternatives-empty.json';
import alternativesInsufficientJson from './fixtures/alternatives-insufficient.json';
import alternativesScoredJson from './fixtures/alternatives-scored.json';
import breakdownInsufficientJson from './fixtures/breakdown-insufficient.json';
import breakdownScoredJson from './fixtures/breakdown-scored.json';
import methodologyJson from './fixtures/methodology.json';
import productBestJson from './fixtures/product-best.json';
import productInsufficientJson from './fixtures/product-insufficient.json';
import productScoredJson from './fixtures/product-scored.json';
import searchYogurtJson from './fixtures/search-yogurt.json';

export const productScored = productScoredJson as ProductWithScore;
export const productInsufficient = productInsufficientJson as ProductWithScore;
export const productBest = productBestJson as ProductWithScore;
export const breakdownScored = breakdownScoredJson as ScoreBreakdown;
export const breakdownInsufficient = breakdownInsufficientJson as ScoreBreakdown;
export const alternativesScored = alternativesScoredJson as AlternativesResponse;
export const alternativesInsufficient = alternativesInsufficientJson as AlternativesResponse;
export const alternativesEmpty = alternativesEmptyJson as AlternativesResponse;
export const methodology = methodologyJson as Methodology;
export const searchYogurt = searchYogurtJson as ProductSearchResponse;

export function mockNavigation() {
  return {
    navigate: jest.fn(),
    push: jest.fn(),
    goBack: jest.fn(),
    setOptions: jest.fn(),
  };
}

export function screenProps<Name extends keyof RootStackParamList>(
  name: Name,
  params: RootStackParamList[Name],
  navigation = mockNavigation(),
): NativeStackScreenProps<RootStackParamList, Name> {
  return {
    navigation: navigation as unknown as NativeStackScreenProps<RootStackParamList, Name>['navigation'],
    route: { key: `${name}-test`, name, params } as unknown as NativeStackScreenProps<RootStackParamList, Name>['route'],
  };
}

/** items[index], failing the test loudly instead of returning undefined. */
export function at<T>(items: readonly T[], index: number): T {
  const item = items[index];
  if (item === undefined) {
    throw new Error(`No item at index ${index} (length ${items.length})`);
  }
  return item;
}

export function resetStores(): void {
  useProductStore.getState().reset();
  useSearchStore.getState().clear();
  useMethodologyStore.setState({ methodology: idle<Methodology>() });
}
