import { useEffect } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import type { Methodology, MethodologyAdapter } from '../api/types';
import { BandBadge } from '../components/BandBadge';
import { ErrorView, LoadingView } from '../components/StatusViews';
import { useMethodologyStore } from '../store/methodologyStore';
import { colors } from '../theme/colors';
import { formatPercent } from '../utils/format';

function humanCategory(category: string): string {
  return category.replace(/_/g, ' ');
}

/** "a", "a and b", "a, b and c". */
function listText(items: string[]): string {
  if (items.length <= 1) {
    return items.join('');
  }
  return `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;
}

/** Which products a method scores: by data source first, then by category. */
export function usedFor(adapter: MethodologyAdapter): string {
  const categories = adapter.categories.map(humanCategory).join(', ');
  const parts: string[] = [];
  if (adapter.dataSources.length) {
    parts.push(`products from ${listText(adapter.dataSources)}`);
  }
  if (categories) {
    parts.push(categories);
  }
  if (adapter.isFallback) {
    parts.push('every category without its own method');
  }
  const reviews = adapter.usesReviews ? '' : ' Reviews are not part of this method.';
  return `Used for ${parts.join(', and ')}.${reviews}`;
}

/** The live weights file, rendered: bands, the authenticity filter, every adapter. */
export function MethodologyView({ methodology }: { methodology: Methodology }) {
  const { authenticity } = methodology;
  return (
    <ScrollView contentContainerStyle={styles.content} contentInsetAdjustmentBehavior="automatic">
      <View style={styles.section}>
        <Text style={styles.title} accessibilityRole="header">
          Methodology {methodology.methodologyVersion}
        </Text>
        <Text style={styles.body}>
          Every product gets one 0-100 TrueScore from category-specific sub-scores. Reviews only count after an
          authenticity filter has weighed each one, and when the data is too thin the app says "Insufficient data"
          instead of guessing.
        </Text>
        <Text style={styles.muted}>Weights fingerprint {methodology.configHash}</Text>
      </View>

      <View style={styles.section}>
        <Text style={styles.heading} accessibilityRole="header">
          Score bands
        </Text>
        {methodology.bands.map((band) => (
          <View key={band.key} style={styles.row}>
            <BandBadge band={band.key} label={band.label} />
            <Text style={styles.body}>
              {band.min} to {band.max}
            </Text>
          </View>
        ))}
      </View>

      <View style={styles.section}>
        <Text style={styles.heading} accessibilityRole="header">
          Review authenticity filter
        </Text>
        <Text style={styles.body}>
          Each review starts at weight 1.0. Every signal that fires multiplies it by the number shown. Reviews below{' '}
          {authenticity.exclusionThreshold} are excluded and counted in the excluded tally. A score needs at least{' '}
          {authenticity.minEffectiveReviews} effective reviews.
        </Text>
        {authenticity.signals.map((signal) => (
          <View
            key={signal.code}
            style={styles.item}
            accessible
            accessibilityLabel={`${signal.label}, multiplies weight by ${signal.multiplier}. ${signal.description}`}
          >
            <View style={styles.row}>
              <Text style={styles.itemTitle}>{signal.label}</Text>
              <Text style={styles.itemValue}>{`×${signal.multiplier.toFixed(2)}`}</Text>
            </View>
            <Text style={styles.muted}>{signal.description}</Text>
          </View>
        ))}
      </View>

      {methodology.adapters.map((adapter) => (
        <View key={adapter.key} style={styles.section}>
          <Text style={styles.heading} accessibilityRole="header">
            {adapter.label}
          </Text>
          <Text style={styles.muted}>
            {usedFor(adapter)}
          </Text>
          {adapter.subScores.map((subScore) => (
            <View
              key={subScore.key}
              style={styles.item}
              accessible
              accessibilityLabel={`${subScore.label}, weight ${formatPercent(subScore.weight)}. ${subScore.description}`}
            >
              <View style={styles.row}>
                <Text style={styles.itemTitle}>{subScore.label}</Text>
                <Text style={styles.itemValue}>{formatPercent(subScore.weight)}</Text>
              </View>
              <Text style={styles.muted}>{subScore.description}</Text>
            </View>
          ))}
        </View>
      ))}
    </ScrollView>
  );
}

export function MethodologyScreen() {
  const resource = useMethodologyStore((state) => state.methodology);
  const load = useMethodologyStore((state) => state.load);

  useEffect(() => {
    void load();
  }, [load]);

  if (resource.data) {
    return <MethodologyView methodology={resource.data} />;
  }
  if (resource.status === 'error') {
    return <ErrorView message={resource.error ?? 'Could not load the methodology.'} onRetry={() => void load({ force: true })} />;
  }
  return <LoadingView label="Loading methodology" />;
}

const styles = StyleSheet.create({
  content: {
    padding: 16,
    gap: 16,
  },
  section: {
    backgroundColor: colors.surface,
    borderRadius: 16,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    padding: 16,
    gap: 8,
  },
  title: {
    fontSize: 20,
    fontWeight: '700',
    color: colors.text,
  },
  heading: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.text,
  },
  body: {
    fontSize: 15,
    color: colors.text,
  },
  muted: {
    fontSize: 13,
    color: colors.textMuted,
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 12,
  },
  item: {
    paddingVertical: 6,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
    gap: 2,
  },
  itemTitle: {
    flex: 1,
    fontSize: 15,
    fontWeight: '600',
    color: colors.text,
  },
  itemValue: {
    fontSize: 15,
    fontWeight: '700',
    color: colors.text,
    fontVariant: ['tabular-nums'],
  },
});
