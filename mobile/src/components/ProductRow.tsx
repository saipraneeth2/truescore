import { Pressable, StyleSheet, Text, View } from 'react-native';

import type { ProductWithScore } from '../api/types';
import { colors } from '../theme/colors';
import { formatPrice } from '../utils/format';
import { scoreRingLabel, ScoreRing } from './ScoreRing';

export function ProductRow({ product, onPress }: { product: ProductWithScore; onPress: () => void }) {
  const { score } = product;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={`${product.name}, ${product.brand}. ${scoreRingLabel(score.trueScore, score.bandLabel)}`}
      accessibilityHint="Opens the product's TrueScore"
      onPress={onPress}
      style={({ pressed }) => [styles.row, pressed && styles.pressed]}
    >
      <ScoreRing score={score.trueScore} band={score.band} bandLabel={score.bandLabel} size={60} />
      <View style={styles.text}>
        <Text style={styles.name} numberOfLines={2}>
          {product.name}
        </Text>
        <Text style={styles.meta} numberOfLines={1}>
          {product.brand} {'·'} {product.subcategory}
        </Text>
        <Text style={styles.meta}>
          {formatPrice(product.price, product.currency)}
          {score.trueScore === null ? ' \u00b7 Insufficient data' : ''}
        </Text>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 14,
    paddingVertical: 10,
    paddingHorizontal: 12,
    backgroundColor: colors.surface,
    borderRadius: 12,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  pressed: {
    backgroundColor: colors.accentTint,
  },
  text: {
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
});
