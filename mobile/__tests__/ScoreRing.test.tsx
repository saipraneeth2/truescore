import { render, screen } from '@testing-library/react-native';

import { ScoreRing } from '../src/components/ScoreRing';

describe('ScoreRing', () => {
  test('shows the score with its band label and a spoken label', async () => {
    await render(<ScoreRing score={72} band="green" bandLabel="Good" />);
    expect(screen.getByText('72')).toBeOnTheScreen();
    expect(screen.getByText('Good')).toBeOnTheScreen();
    expect(screen.getByRole('image')).toHaveAccessibleName('TrueScore 72 out of 100, Good');
  });

  test('pairs the band colour with the label text for every band', async () => {
    for (const [band, label] of [
      ['red', 'Poor'],
      ['amber', 'Fair'],
      ['green', 'Good'],
    ] as const) {
      await render(<ScoreRing score={50} band={band} bandLabel={label} />);
      expect(screen.getByText(label)).toBeOnTheScreen();
    }
  });

  test('shows insufficient data instead of a number', async () => {
    await render(<ScoreRing score={null} band={null} bandLabel={null} />);
    expect(screen.getByText('Insufficient data')).toBeOnTheScreen();
    expect(screen.queryByText(/^\d+$/)).not.toBeOnTheScreen();
    expect(screen.getByRole('image')).toHaveAccessibleName('TrueScore unavailable: insufficient data');
  });
});

describe('ScoreRing in a list row', () => {
  test('a small unscored ring stays readable and keeps the full spoken label', async () => {
    await render(<ScoreRing score={null} band={null} bandLabel={null} size={60} />);
    expect(screen.getByText('No score')).toBeOnTheScreen();
    expect(screen.getByRole('image')).toHaveAccessibleName('TrueScore unavailable: insufficient data');
  });
});
