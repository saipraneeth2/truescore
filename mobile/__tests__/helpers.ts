/**
 * Shared test setup. The fixtures are real responses captured from the seeded API
 * (backend/app/seed), so the components are tested against the payload the server
 * actually sends. product-label and breakdown-label are a real product the API looked
 * up on Open Food Facts.
 */
import type { NativeStackScreenProps } from '@react-navigation/native-stack';

import type {
  AlternativesResponse,
  Features,
  Methodology,
  ProductSearchResponse,
  ProductWithScore,
  ScoreBreakdown,
} from '../src/api/types';
import type { RootStackParamList } from '../src/navigation/types';
import { useFeaturesStore } from '../src/store/featuresStore';
import { useMethodologyStore } from '../src/store/methodologyStore';
import { useProductStore } from '../src/store/productStore';
import { idle, ready } from '../src/store/resource';
import { useSearchStore } from '../src/store/searchStore';
import alternativesEmptyJson from './fixtures/alternatives-empty.json';
import alternativesInsufficientJson from './fixtures/alternatives-insufficient.json';
import alternativesScoredJson from './fixtures/alternatives-scored.json';
import breakdownInsufficientJson from './fixtures/breakdown-insufficient.json';
import breakdownLabelJson from './fixtures/breakdown-label.json';
import breakdownScoredJson from './fixtures/breakdown-scored.json';
import methodologyJson from './fixtures/methodology.json';
import productBestJson from './fixtures/product-best.json';
import productInsufficientJson from './fixtures/product-insufficient.json';
import productLabelJson from './fixtures/product-label.json';
import productLabelInsufficientJson from './fixtures/product-label-insufficient.json';
import featuresJson from './fixtures/features.json';
import productScoredJson from './fixtures/product-scored.json';
import searchYogurtJson from './fixtures/search-yogurt.json';

export const productScored = productScoredJson as ProductWithScore;
export const productInsufficient = productInsufficientJson as ProductWithScore;
export const productBest = productBestJson as ProductWithScore;
export const breakdownScored = breakdownScoredJson as ScoreBreakdown;
export const breakdownInsufficient = breakdownInsufficientJson as ScoreBreakdown;
/** A real product looked up on Open Food Facts and scored with the label-only method. */
export const productLabel = productLabelJson as ProductWithScore;
export const breakdownLabel = breakdownLabelJson as ScoreBreakdown;
/** A real Open Food Facts product with gaps (no ingredient list), so no score. */
export const productLabelInsufficient = productLabelInsufficientJson as ProductWithScore;
/** Features of a server with the label reader turned on (the captured one has it off). */
export const featuresWithLabelReader: Features = { ...(featuresJson as Features), labelReader: true };
export const alternativesScored = alternativesScoredJson as AlternativesResponse;
export const alternativesInsufficient = alternativesInsufficientJson as AlternativesResponse;
export const alternativesEmpty = alternativesEmptyJson as AlternativesResponse;
export const methodology = methodologyJson as Methodology;
export const searchYogurt = searchYogurtJson as ProductSearchResponse;

export function mockNavigation() {
  return {
    navigate: jest.fn(),
    replace: jest.fn(),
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

/** A server that reads label photos. */
export function enableLabelReader(): void {
  useFeaturesStore.setState({ features: ready<Features>(featuresWithLabelReader) });
}

export function resetStores(): void {
  useProductStore.getState().reset();
  useSearchStore.getState().clear();
  useMethodologyStore.setState({ methodology: idle<Methodology>() });
  // Features start known, with the label reader off, so no test reaches a real server.
  useFeaturesStore.setState({ features: ready<Features>({ ...featuresWithLabelReader, labelReader: false }) });
}
