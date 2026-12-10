import { StyleSheet, Text, View } from 'react-native';

import type { SubScore } from '../api/types';
import { colors } from '../theme/colors';
import { formatPercent, plural } from '../utils/format';

export interface SubScoreBarProps {
  subScore: SubScore;
}

export function subScoreLabel(subScore: SubScore): string {
  const value = subScore.score === null ? 'no data' : `${Math.round(subScore.score)} out of 100`;
  return `${subScore.label}: ${value}, weight ${formatPercent(subScore.weight)}, ${plural(subScore.sourceCount, 'source')}`;
}

/** One sub-score exactly as the API reported it: score, weight, contribution, sources. */
export function SubScoreBar({ subScore }: SubScoreBarProps) {
  const { label, score, weight, weightedContribution, sourceCount, sources, detail, missingFields, description } =
    subScore;
  const counted = weight > 0;
  const filled = score === null ? 0 : Math.max(0, Math.min(100, score));

  return (
    <View style={styles.container} accessible accessibilityLabel={subScoreLabel(subScore)}>
      <View style={styles.header}>
        <Text style={styles.label}>{label}</Text>
        <Text style={[styles.score, score === null && styles.noData]}>
          {score === null ? 'No data' : Math.round(score)}
        </Text>
      </View>
      <View style={styles.track}>
        <View style={[styles.fill, { width: `${filled}%` }]} />
      </View>
      <Text style={styles.meta}>
        {counted ? `Weight ${formatPercent(weight)}` : 'Weight 0% (not counted)'}
        {counted && weightedContribution !== null ? ` · adds ${weightedContribution.toFixed(1)} points` : ''}
        {` · ${plural(sourceCount, 'source')}`}
      </Text>
      {sources.length > 0 ? <Text style={styles.sources}>Sources: {sources.join(', ')}</Text> : null}
      <Text style={styles.detail}>{detail}</Text>
      {missingFields.length > 0 ? (
        <Text style={styles.missing}>Missing: {missingFields.join(', ')}</Text>
      ) : null}
      <Text style={styles.description}>{description}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    paddingVertical: 12,
    borderBottomWidth: StyleSheet.hairlineWidth,
    borderBottomColor: colors.border,
    gap: 4,
  },
  header: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'baseline',
    gap: 12,
  },
  label: {
    flex: 1,
    fontSize: 16,
    fontWeight: '600',
    color: colors.text,
  },
  score: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.text,
    fontVariant: ['tabular-nums'],
  },
  noData: {
    fontSize: 15,
    color: colors.textMuted,
  },
  track: {
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.track,
    overflow: 'hidden',
    marginVertical: 2,
  },
  fill: {
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.accent,
  },
  meta: {
    fontSize: 13,
    color: colors.textMuted,
    fontWeight: '600',
  },
  sources: {
    fontSize: 13,
    color: colors.textMuted,
  },
  detail: {
    fontSize: 14,
    color: colors.text,
  },
  missing: {
    fontSize: 14,
    color: colors.text,
    fontWeight: '600',
  },
  description: {
    fontSize: 13,
    color: colors.textMuted,
  },
});
