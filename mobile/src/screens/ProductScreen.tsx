import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { useEffect, useState } from 'react';
import { Linking, ScrollView, StyleSheet, Text, View } from 'react-native';

import type { ScoreSummary } from '../api/types';
import { PrimaryButton, SecondaryButton, TextButton } from '../components/Buttons';
import { CompetitorModal } from '../components/CompetitorModal';
import { ScoreRing } from '../components/ScoreRing';
import { ErrorView, LoadingView } from '../components/StatusViews';
import type { RootStackParamList } from '../navigation/types';
import { useFeaturesStore, useLabelReaderAvailable } from '../store/featuresStore';
import { useProductStore } from '../store/productStore';
import { colors } from '../theme/colors';
import { formatDate, formatPercent, formatPrice, plural } from '../utils/format';

type Props = NativeStackScreenProps<RootStackParamList, 'Product'>;

function reviewLine(score: ScoreSummary): string {
  if (!score.usesReviews) {
    return `${score.adapterLabel} score: reviews are not part of this method.`;
  }
  if (score.reviewCount === 0) {
    return 'No reviews yet.';
  }
  const counted = score.reviewCount - score.excludedReviewCount;
  return `${counted} of ${plural(score.reviewCount, 'review')} counted; ${score.excludedReviewCount} excluded as inauthentic.`;
}

export function ProductScreen({ route, navigation }: Props) {
  const { productId } = route.params;
  const resource = useProductStore((state) => state.products[productId]);
  const loadProduct = useProductStore((state) => state.loadProduct);
  const [showAlternatives, setShowAlternatives] = useState(false);
  const loadFeatures = useFeaturesStore((state) => state.load);
  const labelReader = useLabelReaderAvailable();

  useEffect(() => {
    void loadProduct(productId);
  }, [productId, loadProduct]);

  useEffect(() => {
    void loadFeatures();
  }, [loadFeatures]);

  const product = resource?.data;
  if (!product) {
    if (resource?.status === 'error') {
      return (
        <ErrorView
          message={resource.error ?? 'Could not load this product.'}
          onRetry={() => void loadProduct(productId, { force: true })}
        />
      );
    }
    return <LoadingView label="Loading product" />;
  }

  const { score } = product;
  const insufficient = score.status === 'insufficient_data';
  // Real food with gaps can be completed from a photo of its label.
  const canReadLabel = labelReader && insufficient && product.category === 'food' && product.dataSource !== 'demo';

  return (
    <>
      <ScrollView contentContainerStyle={styles.content} contentInsetAdjustmentBehavior="automatic">
        <View style={styles.card}>
          <Text style={styles.name} accessibilityRole="header">
            {product.name}
          </Text>
          <Text style={styles.meta}>
            {product.brand} {'·'} {product.subcategory} {'·'} {formatPrice(product.price, product.currency)}
          </Text>
          <View style={styles.ring}>
            <ScoreRing score={score.trueScore} band={score.band} bandLabel={score.bandLabel} />
          </View>
          <Text style={styles.verdict}>{score.verdict}</Text>
          {insufficient ? (
            <View style={styles.notice}>
              <Text style={styles.noticeTitle}>Why there is no score</Text>
              {score.insufficientReasons.map((reason) => (
                <Text key={reason} style={styles.noticeText}>
                  {'•'} {reason}
                </Text>
              ))}
              {score.missingFields.length > 0 ? (
                <Text style={styles.noticeText}>Missing data: {score.missingFields.join(', ')}</Text>
              ) : null}
              <Text style={styles.noticeText}>
                TrueScore never estimates a number when the data is thin.
              </Text>
            </View>
          ) : null}
          <Text style={styles.small}>{reviewLine(score)}</Text>
          <Text style={styles.small}>
            {insufficient ? '' : `Confidence ${formatPercent(score.confidence)} · `}Method {score.methodologyVersion}{' '}
            {'·'} Updated {formatDate(score.lastUpdated)}
          </Text>
          {product.dataSource === 'label_photo' ? (
            <Text style={styles.small}>Product data read from a photo of its label.</Text>
          ) : null}
          {product.sourceUrl ? (
            <View style={styles.source}>
              <Text style={styles.small}>Product data from {product.dataSourceLabel}.</Text>
              <TextButton
                label={`View on ${product.dataSourceLabel}`}
                accessibilityHint="Opens the product's label data in your browser"
                onPress={() => {
                  if (product.sourceUrl) {
                    void Linking.openURL(product.sourceUrl);
                  }
                }}
              />
            </View>
          ) : null}
        </View>

        <View style={styles.actions}>
          {canReadLabel ? (
            <PrimaryButton
              label="Fill in from a label photo"
              accessibilityHint="Photograph the nutrition panel and ingredient list so TrueScore can score this product"
              onPress={() => navigation.navigate('LabelCapture', { barcode: product.barcode, productId })}
            />
          ) : null}
          <PrimaryButton
            label="See the full breakdown"
            accessibilityHint="Shows every sub-score, its weight and its sources"
            onPress={() => navigation.navigate('Breakdown', { productId })}
          />
          <SecondaryButton
            label="Better options"
            accessibilityHint="Shows up to three better-scoring products in the same category"
            onPress={() => setShowAlternatives(true)}
          />
          <TextButton label="How TrueScore works" onPress={() => navigation.navigate('Methodology')} />
        </View>
      </ScrollView>

      <CompetitorModal
        visible={showAlternatives}
        product={product}
        onClose={() => setShowAlternatives(false)}
        onSelect={(otherId) => {
          setShowAlternatives(false);
          navigation.push('Product', { productId: otherId });
        }}
      />
    </>
  );
}

const styles = StyleSheet.create({
  content: {
    padding: 16,
    gap: 16,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: 16,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    padding: 20,
    gap: 8,
  },
  name: {
    fontSize: 24,
    fontWeight: '700',
    color: colors.text,
  },
  meta: {
    fontSize: 15,
    color: colors.textMuted,
  },
  ring: {
    alignItems: 'center',
    paddingVertical: 12,
  },
  verdict: {
    fontSize: 17,
    fontWeight: '600',
    color: colors.text,
    textAlign: 'center',
  },
  notice: {
    backgroundColor: colors.background,
    borderRadius: 12,
    padding: 12,
    gap: 4,
    marginTop: 4,
  },
  noticeTitle: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.text,
  },
  noticeText: {
    fontSize: 14,
    color: colors.text,
  },
  small: {
    fontSize: 13,
    color: colors.textMuted,
    textAlign: 'center',
  },
  source: {
    alignItems: 'center',
    marginTop: 4,
  },
  actions: {
    gap: 12,
  },
});
