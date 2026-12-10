import { render, screen } from '@testing-library/react-native';

import { api } from '../src/api/client';
import { MethodologyScreen } from '../src/screens/MethodologyScreen';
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
});
