import { type ReactNode, useEffect, useMemo } from 'react';
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import type { Alternative, ProductWithScore } from '../api/types';
import { useProductStore } from '../store/productStore';
import { colors } from '../theme/colors';
import { formatDelta, formatPrice } from '../utils/format';
import { scoreRingLabel, ScoreRing } from './ScoreRing';
import { ErrorView, LoadingView } from './StatusViews';

export interface CompetitorModalProps {
  visible: boolean;
  product: ProductWithScore;
  onClose: () => void;
  onSelect: (productId: number) => void;
}

function deltaText(alternative: Alternative): string {
  return alternative.scoreDelta === null
    ? 'Scored; this product has no TrueScore to compare'
    : `${formatDelta(alternative.scoreDelta)} points vs this product`;
}

function AlternativeCard({ alternative, onSelect }: { alternative: Alternative; onSelect: (id: number) => void }) {
  const { product, score, reason } = alternative;
  const price = formatPrice(product.price, product.currency);
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${product.name} by ${product.brand}. ${scoreRingLabel(score.trueScore, score.bandLabel)}. ${deltaText(alternative)}. ${price}. ${reason}.`}
      accessibilityHint="Opens this product"
      onPress={() => onSelect(product.id)}
      style={({ pressed }) => [styles.card, pressed && styles.pressed]}
      testID={`alternative-${product.id}`}
    >
      <View style={styles.cardTop}>
        <ScoreRing score={score.trueScore} band={score.band} bandLabel={score.bandLabel} size={72} />
        <View style={styles.cardText}>
          <Text style={styles.name}>{product.name}</Text>
          <Text style={styles.meta}>
            {product.brand} {'·'} {price}
          </Text>
          <Text style={styles.delta}>{deltaText(alternative)}</Text>
        </View>
      </View>
      <Text style={styles.reason}>{reason}</Text>
    </Pressable>
  );
}

/**
 * "Better options" popup: up to three same-category products that out-score this
 * one, best first. It is a modal over the product screen, so closing it returns to
 * that screen exactly as it was.
 */
export function CompetitorModal({ visible, product, onClose, onSelect }: CompetitorModalProps) {
  const resource = useProductStore((state) => state.alternatives[product.id]);
  const loadAlternatives = useProductStore((state) => state.loadAlternatives);

  useEffect(() => {
    if (visible) {
      void loadAlternatives(product.id);
    }
  }, [visible, product.id, loadAlternatives]);

  const alternatives = useMemo(
    () =>
      [...(resource?.data?.alternatives ?? [])].sort(
        (left, right) => (right.score.trueScore ?? -1) - (left.score.trueScore ?? -1),
      ),
    [resource?.data],
  );

  let body: ReactNode;
  if (!resource?.data && resource?.status === 'error') {
    body = (
      <ErrorView
        message={resource.error ?? 'Could not load better options.'}
        onRetry={() => void loadAlternatives(product.id, { force: true })}
      />
    );
  } else if (!resource?.data) {
    body = <LoadingView label="Finding better options" />;
  } else if (alternatives.length === 0) {
    body = (
      <Text style={styles.empty}>
        {product.score.trueScore === null
          ? `No other ${product.subcategory.toLowerCase()} product has enough data for a TrueScore yet.`
          : `Nothing in ${product.subcategory.toLowerCase()} scores higher than ${product.name}. It is the best option we have data for.`}
      </Text>
    );
  } else {
    body = alternatives.map((alternative) => (
      <AlternativeCard key={alternative.product.id} alternative={alternative} onSelect={onSelect} />
    ));
  }

  return (
    <Modal visible={visible} animationType="slide" transparent onRequestClose={onClose}>
      <View style={styles.backdrop}>
        <Pressable
          style={StyleSheet.absoluteFill}
          onPress={onClose}
          accessible={false}
          importantForAccessibility="no"
          testID="competitor-backdrop"
        />
        <View style={styles.sheet} accessibilityViewIsModal>
          <View style={styles.header}>
            <View style={styles.headerText}>
              <Text style={styles.title} accessibilityRole="header">
                Better options
              </Text>
              <Text style={styles.subtitle}>Same category: {product.subcategory}</Text>
            </View>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel="Close better options"
              onPress={onClose}
              hitSlop={12}
              style={styles.close}
            >
              <Text style={styles.closeText}>Close</Text>
            </Pressable>
          </View>
          <ScrollView contentContainerStyle={styles.body}>{body}</ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: {
    flex: 1,
    justifyContent: 'flex-end',
    backgroundColor: colors.overlay,
  },
  sheet: {
    maxHeight: '85%',
    backgroundColor: colors.background,
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    paddingBottom: 24,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    padding: 20,
    paddingBottom: 8,
    gap: 12,
  },
  headerText: {
    flex: 1,
    gap: 2,
  },
  title: {
    fontSize: 20,
    fontWeight: '700',
    color: colors.text,
  },
  subtitle: {
    fontSize: 14,
    color: colors.textMuted,
  },
  close: {
    minHeight: 44,
    justifyContent: 'center',
  },
  closeText: {
    fontSize: 16,
    fontWeight: '600',
    color: colors.accent,
  },
  body: {
    paddingHorizontal: 16,
    gap: 12,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: 14,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    padding: 14,
    gap: 10,
  },
  pressed: {
    backgroundColor: colors.accentTint,
  },
  cardTop: {
    flexDirection: 'row',
    gap: 14,
    alignItems: 'center',
  },
  cardText: {
    flex: 1,
    gap: 2,
  },
  name: {
    fontSize: 16,
    fontWeight: '600',
    color: colors.text,
  },
  meta: {
    fontSize: 14,
    color: colors.textMuted,
  },
  delta: {
    fontSize: 14,
    fontWeight: '700',
    color: colors.text,
  },
  reason: {
    fontSize: 14,
    color: colors.text,
  },
  empty: {
    fontSize: 15,
    color: colors.text,
    paddingVertical: 24,
    textAlign: 'center',
  },
});
