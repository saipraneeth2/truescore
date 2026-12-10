import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { type BarcodeType, CameraView, useCameraPermissions } from 'expo-camera';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { FlatList, StyleSheet, Text, TextInput, View } from 'react-native';

import { ApiError, errorMessage } from '../api/client';
import type { ProductWithScore } from '../api/types';
import { PrimaryButton, SecondaryButton } from '../components/Buttons';
import { ProductRow } from '../components/ProductRow';
import { LoadingView } from '../components/StatusViews';
import type { RootStackParamList } from '../navigation/types';
import { useFeaturesStore, useLabelReaderAvailable } from '../store/featuresStore';
import { useProductStore } from '../store/productStore';
import { useSearchStore } from '../store/searchStore';
import { colors } from '../theme/colors';
import { looksLikeBarcode } from '../utils/format';

type Props = NativeStackScreenProps<RootStackParamList, 'Scan'>;

const BARCODE_TYPES: BarcodeType[] = ['ean13', 'ean8', 'upc_a', 'upc_e'];

type Lookup =
  | { status: 'idle' }
  | { status: 'loading'; barcode: string }
  | { status: 'error'; barcode: string; message: string; notFound: boolean };

function ScannerPanel({ onScanned, paused }: { onScanned: (barcode: string) => void; paused: boolean }) {
  const [permission, requestPermission] = useCameraPermissions();

  if (!permission) {
    return <LoadingView label="Checking camera permission" />;
  }
  if (!permission.granted) {
    return (
      <View style={styles.permission}>
        <Text style={styles.body}>TrueScore needs the camera to read product barcodes.</Text>
        {permission.canAskAgain ? (
          <PrimaryButton label="Allow camera access" onPress={() => void requestPermission()} />
        ) : (
          <Text style={styles.body}>Turn on camera access for TrueScore in Settings, or search by name instead.</Text>
        )}
      </View>
    );
  }
  return (
    <View style={styles.cameraFrame}>
      <CameraView
        style={StyleSheet.absoluteFill}
        facing="back"
        barcodeScannerSettings={{ barcodeTypes: BARCODE_TYPES }}
        onBarcodeScanned={paused ? undefined : (result) => onScanned(result.data)}
        accessibilityLabel="Camera viewfinder for scanning a barcode"
        testID="barcode-camera"
      />
      <View style={styles.cameraHint} pointerEvents="none">
        <Text style={styles.cameraHintText}>Point the camera at a barcode</Text>
      </View>
    </View>
  );
}

export function ScanScreen({ navigation }: Props) {
  const query = useSearchStore((state) => state.query);
  const setQuery = useSearchStore((state) => state.setQuery);
  const search = useSearchStore((state) => state.search);
  const searchStatus = useSearchStore((state) => state.status);
  const results = useSearchStore((state) => state.results);
  const searchError = useSearchStore((state) => state.error);
  const loadByBarcode = useProductStore((state) => state.loadByBarcode);
  const recentIds = useProductStore((state) => state.recentIds);
  const products = useProductStore((state) => state.products);

  const loadFeatures = useFeaturesStore((state) => state.load);
  const labelReader = useLabelReaderAvailable();

  useEffect(() => {
    void loadFeatures();
  }, [loadFeatures]);

  const [scanning, setScanning] = useState(false);
  const [lookup, setLookup] = useState<Lookup>({ status: 'idle' });
  const busy = useRef(false);

  const openProduct = useCallback(
    (productId: number) => navigation.navigate('Product', { productId }),
    [navigation],
  );

  const openBarcode = useCallback(
    async (barcode: string) => {
      if (busy.current) {
        return;
      }
      busy.current = true;
      setLookup({ status: 'loading', barcode });
      try {
        const productId = await loadByBarcode(barcode);
        setLookup({ status: 'idle' });
        setScanning(false);
        openProduct(productId);
      } catch (error) {
        const notFound = error instanceof ApiError && error.status === 404;
        setLookup({ status: 'error', barcode, message: errorMessage(error), notFound });
      } finally {
        busy.current = false;
      }
    },
    [loadByBarcode, openProduct],
  );

  const submit = useCallback(() => {
    const text = query.trim();
    if (!text) {
      return;
    }
    if (looksLikeBarcode(text)) {
      void openBarcode(text);
    } else {
      void search(text);
    }
  }, [query, openBarcode, search]);

  const recent = useMemo(
    () =>
      recentIds
        .map((id) => products[id]?.data)
        .filter((product): product is ProductWithScore => product !== null && product !== undefined),
    [recentIds, products],
  );

  const showingResults = searchStatus !== 'idle';
  const listData = showingResults ? results : recent;
  const listTitle = showingResults ? 'Results' : recent.length > 0 ? 'Recently viewed' : null;

  const header = (
    <View style={styles.header}>
      <Text style={styles.intro}>
        Scan a barcode or search to see one score you can check: every sub-score, weight and source is one tap away,
        and suspected fake reviews are filtered out first.
      </Text>
      <View style={styles.searchRow}>
        <TextInput
          value={query}
          onChangeText={setQuery}
          onSubmitEditing={submit}
          placeholder="Product, brand or barcode"
          placeholderTextColor={colors.textMuted}
          returnKeyType="search"
          autoCorrect={false}
          autoCapitalize="none"
          accessibilityLabel="Search products by name, brand or barcode"
          style={styles.input}
        />
        <View style={styles.searchButton}>
          <PrimaryButton label="Search" onPress={submit} />
        </View>
      </View>
      <SecondaryButton
        label={scanning ? 'Stop scanning' : 'Scan a barcode'}
        accessibilityHint={scanning ? 'Closes the camera' : 'Opens the camera to read a barcode'}
        onPress={() => {
          setLookup({ status: 'idle' });
          setScanning((value) => !value);
        }}
      />
      {scanning ? <ScannerPanel onScanned={(code) => void openBarcode(code)} paused={lookup.status === 'loading'} /> : null}
      {lookup.status === 'loading' ? (
        <Text style={styles.status} accessibilityLiveRegion="polite">
          Looking up {lookup.barcode}...
        </Text>
      ) : null}
      {lookup.status === 'error' ? (
        <Text style={styles.error} accessibilityRole="alert">
          {lookup.message}
        </Text>
      ) : null}
      {lookup.status === 'error' && lookup.notFound && labelReader ? (
        <SecondaryButton
          label="Photograph the label instead"
          accessibilityHint="Reads the nutrition panel and ingredients from photos to score this product"
          onPress={() => navigation.navigate('LabelCapture', { barcode: lookup.barcode })}
        />
      ) : null}
      {searchStatus === 'loading' ? <Text style={styles.status}>Searching...</Text> : null}
      {searchStatus === 'error' && searchError ? (
        <Text style={styles.error} accessibilityRole="alert">
          {searchError}
        </Text>
      ) : null}
      {listTitle ? (
        <Text style={styles.listTitle} accessibilityRole="header">
          {listTitle}
        </Text>
      ) : null}
    </View>
  );

  return (
    <FlatList
      data={listData}
      keyExtractor={(item) => String(item.id)}
      renderItem={({ item }) => <ProductRow product={item} onPress={() => openProduct(item.id)} />}
      ListHeaderComponent={header}
      ListEmptyComponent={
        searchStatus === 'ready' ? <Text style={styles.empty}>No products match "{query.trim()}".</Text> : undefined
      }
      ItemSeparatorComponent={() => <View style={styles.separator} />}
      contentContainerStyle={styles.content}
      keyboardShouldPersistTaps="handled"
      contentInsetAdjustmentBehavior="automatic"
    />
  );
}

const styles = StyleSheet.create({
  content: {
    padding: 16,
    paddingBottom: 32,
  },
  header: {
    gap: 12,
    marginBottom: 12,
  },
  intro: {
    fontSize: 15,
    color: colors.textMuted,
  },
  searchRow: {
    flexDirection: 'row',
    gap: 8,
    alignItems: 'center',
  },
  input: {
    flex: 1,
    minHeight: 48,
    borderRadius: 12,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    paddingHorizontal: 14,
    fontSize: 16,
    color: colors.text,
  },
  searchButton: {
    minWidth: 96,
  },
  permission: {
    gap: 12,
    padding: 16,
    borderRadius: 12,
    backgroundColor: colors.surface,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  cameraFrame: {
    height: 260,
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
  body: {
    fontSize: 15,
    color: colors.text,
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
  listTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.text,
    marginTop: 4,
  },
  empty: {
    fontSize: 15,
    color: colors.textMuted,
    textAlign: 'center',
    paddingVertical: 24,
  },
  separator: {
    height: 10,
  },
});
