import { api, ApiError } from '../src/api/client';
import { useFeaturesStore } from '../src/store/featuresStore';
import { idle } from '../src/store/resource';
import type { Features } from '../src/api/types';
import { featuresWithLabelReader } from './helpers';

beforeEach(() => {
  useFeaturesStore.setState({ features: idle<Features>() });
});

describe('features store', () => {
  test('asks the server once', async () => {
    const getFeatures = jest.spyOn(api, 'getFeatures').mockResolvedValue(featuresWithLabelReader);
    await useFeaturesStore.getState().load();
    await useFeaturesStore.getState().load();
    expect(getFeatures).toHaveBeenCalledTimes(1);
    expect(useFeaturesStore.getState().features.data?.labelReader).toBe(true);
  });

  test('an unreachable server leaves optional features hidden', async () => {
    jest.spyOn(api, 'getFeatures').mockRejectedValue(new ApiError("Can't reach the TrueScore server.", null));
    await useFeaturesStore.getState().load();
    expect(useFeaturesStore.getState().features.status).toBe('error');
    expect(useFeaturesStore.getState().features.data).toBeNull();
  });
});
