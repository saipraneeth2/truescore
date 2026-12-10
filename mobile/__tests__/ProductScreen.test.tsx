import { fireEvent, render, screen } from '@testing-library/react-native';
import { Linking } from 'react-native';

import { api } from '../src/api/client';
import { ProductScreen } from '../src/screens/ProductScreen';
import {
  alternativesScored,
  at,
  enableLabelReader,
  mockNavigation,
  productInsufficient,
  productLabel,
  productLabelInsufficient,
  productScored,
  resetStores,
  screenProps,
} from './helpers';

beforeEach(resetStores);

describe('ProductScreen', () => {
  test('a real product from Open Food Facts shows its label-only score and where the data came from', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productLabel);
    const openURL = jest.spyOn(Linking, 'openURL').mockResolvedValue(undefined);
    await render(<ProductScreen {...screenProps('Product', { productId: productLabel.id })} />);

    expect(await screen.findByText(productLabel.name)).toBeOnTheScreen();
    const { score } = productLabel;
    expect(score.usesReviews).toBe(false);
    expect(screen.getByRole('image')).toHaveAccessibleName(`TrueScore ${score.trueScore} out of 100, ${score.bandLabel}`);
    expect(screen.getByText('Food (label only) score: reviews are not part of this method.')).toBeOnTheScreen();
    expect(screen.queryByText(/reviews counted/)).not.toBeOnTheScreen();
    expect(screen.getByText('Product data from Open Food Facts.')).toBeOnTheScreen();

    await fireEvent.press(screen.getByRole('button', { name: 'View on Open Food Facts' }));
    expect(openURL).toHaveBeenCalledWith(productLabel.sourceUrl);
  });

  test('real food with gaps offers to fill them in from a label photo', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productLabelInsufficient);
    enableLabelReader();
    const navigation = mockNavigation();
    await render(
      <ProductScreen {...screenProps('Product', { productId: productLabelInsufficient.id }, navigation)} />,
    );
    await fireEvent.press(await screen.findByRole('button', { name: 'Fill in from a label photo' }));
    expect(navigation.navigate).toHaveBeenCalledWith('LabelCapture', {
      barcode: productLabelInsufficient.barcode,
      productId: productLabelInsufficient.id,
    });
  });

  test('no label photo option without the reader, or for demo data', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productLabelInsufficient);
    const first = await render(<ProductScreen {...screenProps('Product', { productId: productLabelInsufficient.id })} />);
    await screen.findByText(productLabelInsufficient.name);
    expect(screen.queryByRole('button', { name: 'Fill in from a label photo' })).not.toBeOnTheScreen();
    await first.unmount();

    resetStores();
    jest.spyOn(api, 'getProduct').mockResolvedValue(productInsufficient);
    enableLabelReader();
    await render(<ProductScreen {...screenProps('Product', { productId: productInsufficient.id })} />);
    await screen.findByText(productInsufficient.name);
    expect(screen.queryByRole('button', { name: 'Fill in from a label photo' })).not.toBeOnTheScreen();
  });

  test('demo products have no source link', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productScored);
    await render(<ProductScreen {...screenProps('Product', { productId: productScored.id })} />);
    await screen.findByText(productScored.name);
    expect(productScored.sourceUrl).toBeNull();
    expect(screen.queryByRole('button', { name: /^View on/ })).not.toBeOnTheScreen();
  });

  test('shows the TrueScore, band label, verdict and review counts', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productScored);
    await render(<ProductScreen {...screenProps('Product', { productId: productScored.id })} />);

    expect(await screen.findByText(productScored.name)).toBeOnTheScreen();
    const { score } = productScored;
    expect(screen.getByRole('image')).toHaveAccessibleName(`TrueScore ${score.trueScore} out of 100, ${score.bandLabel}`);
    expect(screen.getByText(score.verdict)).toBeOnTheScreen();
    expect(
      screen.getByText(
        `${score.reviewCount - score.excludedReviewCount} of ${score.reviewCount} reviews counted; ${score.excludedReviewCount} excluded as inauthentic.`,
      ),
    ).toBeOnTheScreen();
    expect(screen.getByText(new RegExp(`Method ${score.methodologyVersion}`))).toBeOnTheScreen();
  });

  test('missing required data shows "Insufficient data" with the named fields, not a number', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productInsufficient);
    await render(<ProductScreen {...screenProps('Product', { productId: productInsufficient.id })} />);

    expect(await screen.findByText('Insufficient data')).toBeOnTheScreen();
    expect(screen.getByText(productInsufficient.score.verdict)).toBeOnTheScreen();
    expect(screen.getByText(`Missing data: ${productInsufficient.score.missingFields.join(', ')}`)).toBeOnTheScreen();
    expect(screen.getByRole('image')).toHaveAccessibleName('TrueScore unavailable: insufficient data');
    expect(screen.queryByText(/^\d+$/)).not.toBeOnTheScreen();
    expect(screen.queryByText(/Confidence/)).not.toBeOnTheScreen();
  });

  test('Better options opens as a modal and closing it leaves the product screen intact', async () => {
    const getProduct = jest.spyOn(api, 'getProduct').mockResolvedValue(productScored);
    const getAlternatives = jest.spyOn(api, 'getAlternatives').mockResolvedValue(alternativesScored);
    const navigation = mockNavigation();
    await render(<ProductScreen {...screenProps('Product', { productId: productScored.id }, navigation)} />);
    await screen.findByText(productScored.name);

    await fireEvent.press(screen.getByRole('button', { name: 'Better options' }));
    expect(await screen.findByText(at(alternativesScored.alternatives, 0).product.name)).toBeOnTheScreen();
    expect(screen.getByText(`Same category: ${productScored.subcategory}`)).toBeOnTheScreen();

    await fireEvent.press(screen.getByRole('button', { name: 'Close better options' }));
    expect(screen.queryByText(at(alternativesScored.alternatives, 0).product.name)).not.toBeOnTheScreen();
    expect(screen.getByText(productScored.name)).toBeOnTheScreen();
    expect(screen.getByText(productScored.score.verdict)).toBeOnTheScreen();
    expect(getProduct).toHaveBeenCalledTimes(1);
    expect(navigation.navigate).not.toHaveBeenCalled();
    expect(navigation.push).not.toHaveBeenCalled();

    // Reopening reuses the loaded alternatives instead of fetching them again.
    await fireEvent.press(screen.getByRole('button', { name: 'Better options' }));
    expect(screen.getByText(at(alternativesScored.alternatives, 0).product.name)).toBeOnTheScreen();
    expect(getAlternatives).toHaveBeenCalledTimes(1);
  });

  test('choosing a better option opens that product', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productScored);
    jest.spyOn(api, 'getAlternatives').mockResolvedValue(alternativesScored);
    const navigation = mockNavigation();
    await render(<ProductScreen {...screenProps('Product', { productId: productScored.id }, navigation)} />);
    await screen.findByText(productScored.name);

    await fireEvent.press(screen.getByRole('button', { name: 'Better options' }));
    const best = at(alternativesScored.alternatives, 0).product;
    await fireEvent.press(await screen.findByTestId(`alternative-${best.id}`));
    expect(navigation.push).toHaveBeenCalledWith('Product', { productId: best.id });
  });

  test('links to the breakdown and the methodology', async () => {
    jest.spyOn(api, 'getProduct').mockResolvedValue(productScored);
    const navigation = mockNavigation();
    await render(<ProductScreen {...screenProps('Product', { productId: productScored.id }, navigation)} />);
    await screen.findByText(productScored.name);

    await fireEvent.press(screen.getByRole('button', { name: 'See the full breakdown' }));
    expect(navigation.navigate).toHaveBeenCalledWith('Breakdown', { productId: productScored.id });
    await fireEvent.press(screen.getByRole('button', { name: 'How TrueScore works' }));
    expect(navigation.navigate).toHaveBeenCalledWith('Methodology');
  });

  test('a failed load offers a retry', async () => {
    const getProduct = jest
      .spyOn(api, 'getProduct')
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce(productScored);
    await render(<ProductScreen {...screenProps('Product', { productId: productScored.id })} />);
    await fireEvent.press(await screen.findByRole('button', { name: 'Try again' }));
    expect(await screen.findByText(productScored.name)).toBeOnTheScreen();
    expect(getProduct).toHaveBeenCalledTimes(2);
  });
});
