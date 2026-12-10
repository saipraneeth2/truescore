import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useRef, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import { errorMessage } from '../api/client';
import type { LabelPhoto, LabelPhotoType } from '../api/types';
import { PrimaryButton, SecondaryButton, TextButton } from '../components/Buttons';
import { LoadingView } from '../components/StatusViews';
import type { RootStackParamList } from '../navigation/types';
import { useProductStore } from '../store/productStore';
import { colors } from '../theme/colors';
import { plural } from '../utils/format';

type Props = NativeStackScreenProps<RootStackParamList, 'LabelCapture'>;

export const MAX_PHOTOS = 3;

type Stage =
  | { status: 'capturing' }
  | { status: 'taking' }
  | { status: 'reading' }
  | { status: 'error'; message: string };

const DATA_URL = /^data:(image\/[a-z]+);base64,/;

/** expo-camera gives bare base64 on devices and a data URL on web. */
export function toLabelPhoto(base64: string): LabelPhoto {
  const match = DATA_URL.exec(base64);
  const mediaType = (match?.[1] ?? 'image/jpeg') as LabelPhotoType;
  return { mediaType, data: match ? base64.slice(match[0].length) : base64 };
}

export function captureHint(count: number): string {
  if (count === 0) {
    return '1. Photograph the Nutrition Facts panel';
  }
  if (count === 1) {
    return '2. Now the ingredient list (skip this if it was in the first photo)';
  }
  if (count < MAX_PHOTOS) {
    return 'Add one more photo if part of the label was cut off';
  }
  return `That's ${MAX_PHOTOS} photos, the most one reading takes`;
}

export function LabelCaptureScreen({ route, navigation }: Props) {
  const { barcode, productId } = route.params;
  const [permission, requestPermission] = useCameraPermissions();
  const camera = useRef<CameraView>(null);
  const [photos, setPhotos] = useState<LabelPhoto[]>([]);
  const [stage, setStage] = useState<Stage>({ status: 'capturing' });
  const readLabel = useProductStore((state) => state.readLabel);

  const takePhoto = async () => {
    if (!camera.current || photos.length >= MAX_PHOTOS) {
      return;
    }
    setStage({ status: 'taking' });
    try {
      const picture = await camera.current.takePictureAsync({ quality: 0.5, base64: true });
      if (!picture.base64) {
        throw new Error('The camera returned no image.');
      }
      const photo = toLabelPhoto(picture.base64);
      setPhotos((current) => [...current, photo]);
      setStage({ status: 'capturing' });
    } catch {
      setStage({ status: 'error', message: "Couldn't take the photo. Try again." });
    }
  };

  const send = async () => {
    setStage({ status: 'reading' });
    try {
      const id = await readLabel(barcode, photos);
      if (productId === id) {
        navigation.goBack();
      } else {
        navigation.replace('Product', { productId: id });
      }
    } catch (error) {
      setStage({ status: 'error', message: errorMessage(error) });
    }
  };

  if (!permission) {
    return <LoadingView label="Checking camera permission" />;
  }
  if (!permission.granted) {
    return (
      <View style={styles.permission}>
        <Text style={styles.body}>TrueScore needs the camera to photograph the label.</Text>
        {permission.canAskAgain ? (
          <PrimaryButton label="Allow camera access" onPress={() => void requestPermission()} />
        ) : (
          <Text style={styles.body}>Turn on camera access for TrueScore in Settings.</Text>
        )}
      </View>
    );
  }

  const reading = stage.status === 'reading';
  const busy = reading || stage.status === 'taking';
  return (
    <ScrollView contentContainerStyle={styles.content} contentInsetAdjustmentBehavior="automatic">
      <Text style={styles.body}>
        Photograph the Nutrition Facts panel and the ingredient list of barcode {barcode}. Claude reads what is printed;
        TrueScore scores it with the label-only method. The photos are not kept.
      </Text>
      <View style={styles.cameraFrame}>
        <CameraView
          ref={camera}
          style={StyleSheet.absoluteFill}
          facing="back"
          accessibilityLabel="Camera viewfinder for photographing the label"
          testID="label-camera"
        />
        <View style={styles.cameraHint} pointerEvents="none">
          <Text style={styles.cameraHintText}>{captureHint(photos.length)}</Text>
        </View>
      </View>
      <Text style={styles.status} accessibilityLiveRegion="polite">
        {photos.length === 0 ? 'No photos yet.' : `${plural(photos.length, 'photo')} taken.`}
      </Text>
      <PrimaryButton
        label={stage.status === 'taking' ? 'Taking photo...' : 'Take photo'}
        accessibilityHint="Photographs the part of the label in the viewfinder"
        disabled={busy || photos.length >= MAX_PHOTOS}
        onPress={() => void takePhoto()}
      />
      {photos.length > 0 ? (
        <SecondaryButton
          label={`Read the label (${plural(photos.length, 'photo')})`}
          accessibilityHint="Sends the photos to be read, then shows the product's score"
          disabled={busy}
          onPress={() => void send()}
        />
      ) : null}
      {photos.length > 0 && !busy ? (
        <TextButton
          label="Start over"
          onPress={() => {
            setPhotos([]);
            setStage({ status: 'capturing' });
          }}
        />
      ) : null}
      {reading ? (
        <Text style={styles.status} accessibilityLiveRegion="polite">
          Reading the label. This usually takes 10 to 30 seconds...
        </Text>
      ) : null}
      {stage.status === 'error' ? (
        <Text style={styles.error} accessibilityRole="alert">
          {stage.message}
        </Text>
      ) : null}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: 16,
    gap: 12,
  },
  permission: {
    gap: 12,
    padding: 16,
  },
  body: {
    fontSize: 15,
    color: colors.text,
  },
  cameraFrame: {
    height: 360,
    borderRadius: 16,
    overflow: 'hidden',
    backgroundColor: colors.text,
  },
  cameraHint: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    padding: 10,
    backgroundColor: colors.overlay,
  },
  cameraHintText: {
    color: colors.onAccent,
    fontSize: 14,
    fontWeight: '600',
    textAlign: 'center',
  },
  status: {
    fontSize: 15,
    color: colors.textMuted,
  },
  error: {
    fontSize: 15,
    color: colors.text,
    fontWeight: '600',
  },
});
