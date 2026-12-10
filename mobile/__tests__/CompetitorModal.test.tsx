import { fireEvent, render, screen } from '@testing-library/react-native';

import { api } from '../src/api/client';
import type { AlternativesResponse } from '../src/api/types';
import { CompetitorModal } from '../src/components/CompetitorModal';
import {
  alternativesEmpty,
  at,
  alternativesInsufficient,
  alternativesScored,
  productBest,
  productInsufficient,
  productScored,
  resetStores,
} from './helpers';

beforeEach(resetStores);

describe('CompetitorModal (acceptance criterion 5)', () => {
  test('lists same-category alternatives, best first, with score, delta, price and reason', async () => {
    jest.spyOn(api, 'getAlternatives').mockResolvedValue(alternativesScored);
    await render(<CompetitorModal visible product={productScored} onClose={jest.fn()} onSelect={jest.fn()} />);

    const cards = await screen.findAllByTestId(/^alternative-/);
    const ids = cards.map((card) => Number(String(card.props.testID).replace('alternative-', '')));
    const expected = [...alternativesScored.alternatives]
      .sort((left, right) => (right.score.trueScore ?? 0) - (left.score.trueScore ?? 0))
      .map((item) => item.product.id);
    expect(ids).toEqual(expected);
    for (const alternative of alternativesScored.alternatives) {
      expect(alternative.product.subcategory).toBe(productScored.subcategory);
      expect(screen.getByText(alternative.product.name)).toBeOnTheScreen();
      expect(screen.getByText(`+${alternative.scoreDelta} points vs this product`)).toBeOnTheScreen();
      expect(screen.getByText(alternative.reason)).toBeOnTheScreen();
      expect(screen.getByText(new RegExp(alternative.product.price?.toFixed(2) ?? ''))).toBeOnTheScreen();
    }
  });

  test('re-sorts if the server ever sends alternatives out of order', async () => {
    const reversed: AlternativesResponse = {
      ...alternativesScored,
      alternatives: [...alternativesScored.alternatives].reverse(),
    };
    jest.spyOn(api, 'getAlternatives').mockResolvedValue(reversed);
    await render(<CompetitorModal visible product={productScored} onClose={jest.fn()} onSelect={jest.fn()} />);
    const cards = await screen.findAllByTestId(/^alternative-/);
    expect(at(cards, 0).props.testID).toBe(`alternative-${at(alternativesScored.alternatives, 0).product.id}`);
  });

  test('for an unscored product it says there is nothing to compare against', async () => {
    jest.spyOn(api, 'getAlternatives').mockResolvedValue(alternativesInsufficient);
    await render(<CompetitorModal visible product={productInsufficient} onClose={jest.fn()} onSelect={jest.fn()} />);
    const deltas = await screen.findAllByText('Scored; this product has no TrueScore to compare');
    expect(deltas).toHaveLength(alternativesInsufficient.alternatives.length);
  });

  test('the best product in its category has no better options', async () => {
    jest.spyOn(api, 'getAlternatives').mockResolvedValue(alternativesEmpty);
    await render(<CompetitorModal visible product={productBest} onClose={jest.fn()} onSelect={jest.fn()} />);
    expect(await screen.findByText(/scores higher than Kestrin Phone X/)).toBeOnTheScreen();
  });

  test('close and backdrop both call onClose; choosing calls onSelect', async () => {
    jest.spyOn(api, 'getAlternatives').mockResolvedValue(alternativesScored);
    const onClose = jest.fn();
    const onSelect = jest.fn();
    await render(<CompetitorModal visible product={productScored} onClose={onClose} onSelect={onSelect} />);
    const first = at(alternativesScored.alternatives, 0).product;
    await fireEvent.press(await screen.findByTestId(`alternative-${first.id}`));
    expect(onSelect).toHaveBeenCalledWith(first.id);
    await fireEvent.press(screen.getByRole('button', { name: 'Close better options' }));
    // The backdrop is a tap target for sighted users only; the modal sheet hides it from screen readers.
    await fireEvent.press(screen.getByTestId('competitor-backdrop', { includeHiddenElements: true }));
    expect(onClose).toHaveBeenCalledTimes(2);
  });

  test('does not fetch while hidden', async () => {
    const getAlternatives = jest.spyOn(api, 'getAlternatives').mockResolvedValue(alternativesScored);
    await render(<CompetitorModal visible={false} product={productScored} onClose={jest.fn()} onSelect={jest.fn()} />);
    expect(getAlternatives).not.toHaveBeenCalled();
  });
});
