import { render, screen, within } from '@testing-library/react-native';

import { api } from '../src/api/client';
import type { ScoreBreakdown } from '../src/api/types';
import { BreakdownScreen } from '../src/screens/BreakdownScreen';
import { formatPercent, plural } from '../src/utils/format';
import { at, breakdownInsufficient, breakdownLabel, breakdownScored, resetStores, screenProps } from './helpers';

beforeEach(resetStores);

async function renderBreakdown(breakdown: ScoreBreakdown) {
  jest.spyOn(api, 'getScoreBreakdown').mockResolvedValue(breakdown);
  await render(<BreakdownScreen {...screenProps('Breakdown', { productId: breakdown.productId })} />);
  await screen.findByText(breakdown.verdict);
}

function expectEverySubScore(breakdown: ScoreBreakdown) {
  for (const subScore of breakdown.subScores) {
    const row = screen.getByLabelText(new RegExp(`^${subScore.label.replace(/[()]/g, '\\$&')}:`));
    expect(within(row).getByText(subScore.label)).toBeOnTheScreen();
    const weightText = subScore.weight > 0 ? `Weight ${formatPercent(subScore.weight)}` : 'Weight 0% (not counted)';
    expect(within(row).getByText(new RegExp(weightText.replace(/[()]/g, '\\$&')))).toBeOnTheScreen();
    expect(within(row).getByText(new RegExp(plural(subScore.sourceCount, 'source')))).toBeOnTheScreen();
    expect(within(row).getByText(subScore.score === null ? 'No data' : String(Math.round(subScore.score)))).toBeOnTheScreen();
  }
}

describe('BreakdownScreen (acceptance criterion 4)', () => {
  test('renders every sub-score, weight, source count and the excluded count from the API', async () => {
    await renderBreakdown(breakdownScored);
    expect(screen.getByText(`Sub-scores (${breakdownScored.subScores.length})`)).toBeOnTheScreen();
    expectEverySubScore(breakdownScored);
    expect(screen.getByLabelText(`Excluded as inauthentic: ${breakdownScored.excludedReviewCount}`)).toBeOnTheScreen();
    expect(screen.getByLabelText(`Reviews collected: ${breakdownScored.reviewStats.total}`)).toBeOnTheScreen();
    for (const reason of breakdownScored.reviewStats.excludedByReason) {
      expect(screen.getByLabelText(`${reason.label}: ${reason.count}`)).toBeOnTheScreen();
    }
    for (const source of breakdownScored.sources) {
      expect(screen.getByText(source.name)).toBeOnTheScreen();
    }
    expect(screen.getByLabelText(`Methodology version: ${breakdownScored.methodologyVersion}`)).toBeOnTheScreen();
    expect(screen.getByText(/Score last updated/)).toBeOnTheScreen();
  });

  test('nothing is hardcoded: different labels, weights and counts render as given', async () => {
    const altered: ScoreBreakdown = {
      ...breakdownScored,
      verdict: 'A verdict the UI has never seen.',
      excludedReviewCount: 7,
      subScores: breakdownScored.subScores.slice(0, 3).map((subScore, index) => ({
        ...subScore,
        label: `Invented measure ${index + 1}`,
        weight: at([0.5, 0.3, 0.2], index),
        sources: Array.from({ length: index + 1 }, (_, n) => `Lab ${index}-${n}`),
        sourceCount: index + 1,
      })),
    };
    await renderBreakdown(altered);
    expect(screen.getByText('Sub-scores (3)')).toBeOnTheScreen();
    expectEverySubScore(altered);
    expect(screen.queryByText(at(breakdownScored.subScores, 3).label)).not.toBeOnTheScreen();
    expect(screen.getByLabelText('Excluded as inauthentic: 7')).toBeOnTheScreen();
  });

  test('an insufficient-data breakdown shows the reasons and missing fields, no number', async () => {
    await renderBreakdown(breakdownInsufficient);
    expect(screen.getByText('Why there is no score')).toBeOnTheScreen();
    expect(screen.getByText(`Missing data: ${breakdownInsufficient.missingFields.join(', ')}`)).toBeOnTheScreen();
    expect(screen.getByRole('image')).toHaveAccessibleName('TrueScore unavailable: insufficient data');
    expectEverySubScore(breakdownInsufficient);
  });

  test('shows the server error with a retry', async () => {
    jest.spyOn(api, 'getScoreBreakdown').mockRejectedValue(new Error('boom'));
    await render(<BreakdownScreen {...screenProps('Breakdown', { productId: 1 })} />);
    expect(await screen.findByText('Something went wrong. Please try again.')).toBeOnTheScreen();
    expect(screen.getByRole('button', { name: 'Try again' })).toBeOnTheScreen();
  });

  test('a label-only score shows its three sub-scores and says reviews are not part of it', async () => {
    await renderBreakdown(breakdownLabel);
    expect(breakdownLabel.subScores).toHaveLength(3);
    expectEverySubScore(breakdownLabel);
    expect(screen.getByText(/Scored with the Food \(label only\) method/)).toBeOnTheScreen();
    expect(screen.getByText(/^Not part of this score\. The Food \(label only\) method scores only what the label shows/)).toBeOnTheScreen();
    expect(screen.queryByText('Reviews collected')).not.toBeOnTheScreen();
    expect(screen.getByLabelText(/^Open Food Facts: feeds 3 sub-scores$/)).toBeOnTheScreen();
  });
});
