import { fireEvent, render, screen } from '@testing-library/react-native';

import { api, ApiError } from '../src/api/client';
import { ScanScreen } from '../src/screens/ScanScreen';
import { useProductStore } from '../src/store/productStore';
import {
  at,
  enableLabelReader,
  mockNavigation,
  productInsufficient,
  resetStores,
  screenProps,
  searchYogurt,
} from './helpers';

const mockPermission = { current: { granted: true, canAskAgain: true, status: 'granted', expires: 'never' } };
const mockRequestPermission = jest.fn();

jest.mock('expo-camera', () => {
  const { View } = jest.requireActual<typeof import('react-native')>('react-native');
  return {
    CameraView: (props: Record<string, unknown>) => <View {...props} />,
    useCameraPermissions: () => [mockPermission.current, mockRequestPermission, jest.fn()],
  };
});

beforeEach(() => {
  resetStores();
  mockPermission.current = { granted: true, canAskAgain: true, status: 'granted', expires: 'never' };
});

describe('ScanScreen', () => {
  test('a scanned barcode loads the product and opens it (acceptance criterion 1)', async () => {
    const lookup = jest.spyOn(api, 'getProductByBarcode').mockResolvedValue(productInsufficient);
    const navigation = mockNavigation();
    await render(<ScanScreen {...screenProps('Scan', undefined, navigation)} />);

    await fireEvent.press(screen.getByRole('button', { name: 'Scan a barcode' }));
    await fireEvent(screen.getByTestId('barcode-camera'), 'barcodeScanned', {
      type: 'ean13',
      data: productInsufficient.barcode,
    });

    expect(lookup).toHaveBeenCalledWith(productInsufficient.barcode);
    expect(navigation.navigate).toHaveBeenCalledWith('Product', { productId: productInsufficient.id });
    expect(useProductStore.getState().products[productInsufficient.id]?.data).toEqual(productInsufficient);
  });

  test('an unknown barcode shows the server message and stays on the scanner', async () => {
    jest
      .spyOn(api, 'getProductByBarcode')
      .mockRejectedValue(new ApiError('No product with barcode 1234567890128.', 404));
    const navigation = mockNavigation();
    await render(<ScanScreen {...screenProps('Scan', undefined, navigation)} />);

    await fireEvent.press(screen.getByRole('button', { name: 'Scan a barcode' }));
    await fireEvent(screen.getByTestId('barcode-camera'), 'barcodeScanned', { type: 'ean13', data: '1234567890128' });

    expect(await screen.findByText('No product with barcode 1234567890128.')).toBeOnTheScreen();
    expect(screen.getByTestId('barcode-camera')).toBeOnTheScreen();
    expect(navigation.navigate).not.toHaveBeenCalled();
  });

  test('asks for camera permission before scanning', async () => {
    mockPermission.current = { granted: false, canAskAgain: true, status: 'undetermined', expires: 'never' };
    await render(<ScanScreen {...screenProps('Scan', undefined)} />);
    await fireEvent.press(screen.getByRole('button', { name: 'Scan a barcode' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Allow camera access' }));
    expect(mockRequestPermission).toHaveBeenCalled();
    expect(screen.queryByTestId('barcode-camera')).not.toBeOnTheScreen();
  });

  test('text search lists products with their scores', async () => {
    const search = jest.spyOn(api, 'searchProducts').mockResolvedValue(searchYogurt);
    const navigation = mockNavigation();
    await render(<ScanScreen {...screenProps('Scan', undefined, navigation)} />);

    await fireEvent.changeText(screen.getByLabelText('Search products by name, brand or barcode'), 'yogurt');
    await fireEvent.press(screen.getByRole('button', { name: 'Search' }));

    expect(search).toHaveBeenCalledWith('yogurt');
    const first = at(searchYogurt.items, 0);
    expect(await screen.findByText(first.name)).toBeOnTheScreen();
    expect(screen.getAllByRole('button', { name: /TrueScore/ })).toHaveLength(searchYogurt.items.length);

    await fireEvent.press(screen.getByText(first.name));
    expect(navigation.navigate).toHaveBeenCalledWith('Product', { productId: first.id });
  });

  test('typing a barcode into search looks it up directly', async () => {
    const lookup = jest.spyOn(api, 'getProductByBarcode').mockResolvedValue(productInsufficient);
    const search = jest.spyOn(api, 'searchProducts');
    const navigation = mockNavigation();
    await render(<ScanScreen {...screenProps('Scan', undefined, navigation)} />);

    const input = screen.getByLabelText('Search products by name, brand or barcode');
    await fireEvent.changeText(input, productInsufficient.barcode);
    await fireEvent(input, 'submitEditing');

    expect(lookup).toHaveBeenCalledWith(productInsufficient.barcode);
    expect(search).not.toHaveBeenCalled();
    expect(navigation.navigate).toHaveBeenCalledWith('Product', { productId: productInsufficient.id });
  });

  test('says when nothing matches', async () => {
    jest.spyOn(api, 'searchProducts').mockResolvedValue({ query: 'zzz', items: [] });
    await render(<ScanScreen {...screenProps('Scan', undefined)} />);
    await fireEvent.changeText(screen.getByLabelText('Search products by name, brand or barcode'), 'zzz');
    await fireEvent.press(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByText('No products match "zzz".')).toBeOnTheScreen();
  });

  test('a barcode nobody has can be photographed instead', async () => {
    enableLabelReader();
    jest
      .spyOn(api, 'getProductByBarcode')
      .mockRejectedValue(new ApiError("Barcode 0681131099356 isn't in TrueScore or Open Food Facts yet.", 404));
    const navigation = mockNavigation();
    await render(<ScanScreen {...screenProps('Scan', undefined, navigation)} />);
    await fireEvent.changeText(screen.getByLabelText('Search products by name, brand or barcode'), '0681131099356');
    await fireEvent.press(screen.getByRole('button', { name: 'Search' }));

    await fireEvent.press(await screen.findByRole('button', { name: 'Photograph the label instead' }));
    expect(navigation.navigate).toHaveBeenCalledWith('LabelCapture', { barcode: '0681131099356' });
  });

  test('no photo option for errors other than "not found"', async () => {
    enableLabelReader();
    jest.spyOn(api, 'getProductByBarcode').mockRejectedValue(new ApiError("Can't reach the TrueScore server.", null));
    await render(<ScanScreen {...screenProps('Scan', undefined)} />);
    await fireEvent.changeText(screen.getByLabelText('Search products by name, brand or barcode'), '0681131099356');
    await fireEvent.press(screen.getByRole('button', { name: 'Search' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("Can't reach the TrueScore server.");
    expect(screen.queryByRole('button', { name: 'Photograph the label instead' })).not.toBeOnTheScreen();
  });
});
