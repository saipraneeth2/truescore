import { render, screen } from '@testing-library/react-native';

import { api } from '../src/api/client';
import { MethodologyScreen, usedFor } from '../src/screens/MethodologyScreen';
import { formatPercent } from '../src/utils/format';
import { methodology, resetStores } from './helpers';

beforeEach(resetStores);

describe('MethodologyScreen', () => {
  test('renders the version, bands, every signal and every adapter weight from the API', async () => {
    jest.spyOn(api, 'getMethodology').mockResolvedValue(methodology);
    await render(<MethodologyScreen />);

    expect(await screen.findByText(`Methodology ${methodology.methodologyVersion}`)).toBeOnTheScreen();
    for (const band of methodology.bands) {
      expect(screen.getByText(band.label)).toBeOnTheScreen();
      expect(screen.getByText(`${band.min} to ${band.max}`)).toBeOnTheScreen();
    }
    for (const signal of methodology.authenticity.signals) {
      expect(screen.getByLabelText(new RegExp(`^${signal.label}, multiplies weight by ${signal.multiplier}\\.`))).toBeOnTheScreen();
    }
    for (const adapter of methodology.adapters) {
      expect(screen.getByText(adapter.label)).toBeOnTheScreen();
      for (const subScore of adapter.subScores) {
        expect(
          screen.getAllByLabelText(`${subScore.label}, weight ${formatPercent(subScore.weight)}. ${subScore.description}`).length,
        ).toBeGreaterThan(0);
      }
    }
  });

  test('says which products each method scores', () => {
    const byKey = Object.fromEntries(methodology.adapters.map((adapter) => [adapter.key, adapter]));
    expect(usedFor(byKey.food!)).toBe('Used for food.');
    expect(usedFor(byKey.food_label!)).toBe(
      'Used for products from Open Food Facts and label photos. Reviews are not part of this method.',
    );
    expect(usedFor(byKey.generic!)).toBe('Used for every category without its own method.');
  });
});
