import { render, screen } from '@testing-library/react-native';

import type { SubScore } from '../src/api/types';
import { SubScoreBar } from '../src/components/SubScoreBar';

const base: SubScore = {
  key: 'benchmarks',
  label: 'Independent benchmarks',
  description: 'Average percentile in independent lab benchmarks.',
  score: 47.5,
  weight: 0.2,
  weightedContribution: 9.5,
  confidence: 1,
  sources: ['Resonance Audio Lab', 'CellCycle Battery Lab'],
  sourceCount: 2,
  missingFields: [],
  detail: 'Mean percentile 48 across 2 results from 2 independent labs.',
};

describe('SubScoreBar', () => {
  test('shows the score, weight, contribution and sources it is given', async () => {
    await render(<SubScoreBar subScore={base} />);
    expect(screen.getByText('Independent benchmarks')).toBeOnTheScreen();
    expect(screen.getByText('48')).toBeOnTheScreen();
    expect(screen.getByText(/Weight 20%/)).toBeOnTheScreen();
    expect(screen.getByText(/adds 9\.5 points/)).toBeOnTheScreen();
    expect(screen.getByText(/2 sources/)).toBeOnTheScreen();
    expect(screen.getByText('Sources: Resonance Audio Lab, CellCycle Battery Lab')).toBeOnTheScreen();
    expect(screen.getByLabelText('Independent benchmarks: 48 out of 100, weight 20%, 2 sources')).toBeOnTheScreen();
  });

  test('says "No data" and names the missing fields', async () => {
    await render(
      <SubScoreBar
        subScore={{ ...base, score: null, weightedContribution: null, missingFields: ['benchmarks'], detail: 'Missing benchmarks.' }}
      />,
    );
    expect(screen.getByText('No data')).toBeOnTheScreen();
    expect(screen.getByText('Missing: benchmarks')).toBeOnTheScreen();
    expect(screen.queryByText(/adds/)).not.toBeOnTheScreen();
  });

  test('marks a zero-weight sub-score as not counted', async () => {
    await render(<SubScoreBar subScore={{ ...base, weight: 0 }} />);
    expect(screen.getByText(/Weight 0% \(not counted\)/)).toBeOnTheScreen();
  });
});
