import { fireEvent, render, screen } from '@testing-library/react-native';

import { api, ApiError } from '../src/api/client';
import { captureHint, LabelCaptureScreen, MAX_PHOTOS, toLabelPhoto } from '../src/screens/LabelCaptureScreen';
import { useProductStore } from '../src/store/productStore';
import { mockNavigation, productLabel, productLabelInsufficient, resetStores, screenProps } from './helpers';

const mockPermission = { current: { granted: true, canAskAgain: true, status: 'granted', expires: 'never' } };
const mockRequestPermission = jest.fn();
const mockTakePicture = jest.fn();

jest.mock('expo-camera', () => {
  const React = jest.requireActual<typeof import('react')>('react');
  const { View } = jest.requireActual<typeof import('react-native')>('react-native');
  const CameraView = React.forwardRef((props: Record<string, unknown>, ref) => {
    React.useImperativeHandle(ref, () => ({ takePictureAsync: mockTakePicture }));
    return <View {...props} />;
  });
  return {
    CameraView,
    useCameraPermissions: () => [mockPermission.current, mockRequestPermission, jest.fn()],
  };
});

beforeEach(() => {
  resetStores();
  mockPermission.current = { granted: true, canAskAgain: true, status: 'granted', expires: 'never' };
  mockTakePicture.mockReset();
  mockTakePicture.mockResolvedValue({ uri: 'file:///photo.jpg', width: 1000, height: 1400, base64: 'BASE64DATA' });
});

describe('LabelCaptureScreen', () => {
  test('takes photos, sends them, and returns to the rescored product', async () => {
    const scored = { ...productLabelInsufficient, score: productLabel.score };
    const readLabel = jest.spyOn(api, 'readLabel').mockResolvedValue(scored);
    const navigation = mockNavigation();
    await render(
      <LabelCaptureScreen
        {...screenProps(
          'LabelCapture',
          { barcode: productLabelInsufficient.barcode, productId: productLabelInsufficient.id },
          navigation,
        )}
      />,
    );

    expect(screen.getByText(captureHint(0))).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole('button', { name: 'Take photo' }));
    expect(screen.getByText(captureHint(1))).toBeOnTheScreen();
    await fireEvent.press(screen.getByRole('button', { name: 'Take photo' }));
    expect(screen.getByText('2 photos taken.')).toBeOnTheScreen();
    expect(mockTakePicture).toHaveBeenCalledWith({ quality: 0.5, base64: true });

    await fireEvent.press(screen.getByRole('button', { name: 'Read the label (2 photos)' }));
    expect(readLabel).toHaveBeenCalledWith(productLabelInsufficient.barcode, [
      { mediaType: 'image/jpeg', data: 'BASE64DATA' },
      { mediaType: 'image/jpeg', data: 'BASE64DATA' },
    ]);
    expect(navigation.goBack).toHaveBeenCalled();
    expect(useProductStore.getState().products[productLabelInsufficient.id]?.data?.score.status).toBe('scored');
  });

  test('a product no source had opens on its own screen', async () => {
    const created = { ...productLabel, id: 999, dataSource: 'label_photo', sourceUrl: null };
    jest.spyOn(api, 'readLabel').mockResolvedValue(created);
    const navigation = mockNavigation();
    await render(<LabelCaptureScreen {...screenProps('LabelCapture', { barcode: '0681131099356' }, navigation)} />);
    await fireEvent.press(screen.getByRole('button', { name: 'Take photo' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Read the label (1 photo)' }));
    expect(navigation.replace).toHaveBeenCalledWith('Product', { productId: 999 });
  });

  test('shows why a reading failed and keeps the photos for another try', async () => {
    jest
      .spyOn(api, 'readLabel')
      .mockRejectedValue(new ApiError("That doesn't look like a food label.", 422));
    await render(<LabelCaptureScreen {...screenProps('LabelCapture', { barcode: '0028000648503' })} />);
    await fireEvent.press(screen.getByRole('button', { name: 'Take photo' }));
    await fireEvent.press(screen.getByRole('button', { name: 'Read the label (1 photo)' }));
    expect(await screen.findByRole('alert')).toHaveTextContent("That doesn't look like a food label.");
    expect(screen.getByRole('button', { name: 'Read the label (1 photo)' })).toBeOnTheScreen();

    await fireEvent.press(screen.getByRole('button', { name: 'Start over' }));
    expect(screen.getByText('No photos yet.')).toBeOnTheScreen();
  });

  test(`stops at ${MAX_PHOTOS} photos`, async () => {
    await render(<LabelCaptureScreen {...screenProps('LabelCapture', { barcode: '0028000648503' })} />);
    for (let index = 0; index < MAX_PHOTOS; index += 1) {
      await fireEvent.press(screen.getByRole('button', { name: 'Take photo' }));
    }
    expect(screen.getByRole('button', { name: 'Take photo' })).toBeDisabled();
    expect(screen.getByText(captureHint(MAX_PHOTOS))).toBeOnTheScreen();
  });

  test('asks for camera permission first', async () => {
    mockPermission.current = { granted: false, canAskAgain: true, status: 'undetermined', expires: 'never' };
    await render(<LabelCaptureScreen {...screenProps('LabelCapture', { barcode: '0028000648503' })} />);
    await fireEvent.press(screen.getByRole('button', { name: 'Allow camera access' }));
    expect(mockRequestPermission).toHaveBeenCalled();
  });

  test('web photos arrive as data URLs', () => {
    expect(toLabelPhoto('data:image/png;base64,QUJD')).toEqual({ mediaType: 'image/png', data: 'QUJD' });
    expect(toLabelPhoto('QUJD')).toEqual({ mediaType: 'image/jpeg', data: 'QUJD' });
  });
});
