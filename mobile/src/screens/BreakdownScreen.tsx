import type { NativeStackScreenProps } from '@react-navigation/native-stack';
import { type ReactNode, useEffect } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';

import type { ReasonCount, ScoreBreakdown, SourceCount } from '../api/types';
import { ScoreRing } from '../components/ScoreRing';
import { ErrorView, LoadingView } from '../components/StatusViews';
import { SubScoreBar } from '../components/SubScoreBar';
import type { RootStackParamList } from '../navigation/types';
import { useProductStore } from '../store/productStore';
import { colors } from '../theme/colors';
import { formatDateTime, formatPercent, plural } from '../utils/format';

type Props = NativeStackScreenProps<RootStackParamList, 'Breakdown'>;

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <View style={styles.section}>
      <Text style={styles.sectionTitle} accessibilityRole="header">
        {title}
      </Text>
      {children}
    </View>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.fact} accessible accessibilityLabel={`${label}: ${value}`}>
      <Text style={styles.factLabel}>{label}</Text>
      <Text style={styles.factValue}>{value}</Text>
    </View>
  );
}

function sourceCountText(source: SourceCount): string {
  return source.kind === 'reviews'
    ? `${plural(source.count, 'review')} counted`
    : `feeds ${plural(source.count, 'sub-score')}`;
}

function ReasonList({ reasons }: { reasons: ReasonCount[] }) {
  return (
    <>
      {reasons.map((reason) => (
        <Fact key={reason.code} label={reason.label} value={String(reason.count)} />
      ))}
    </>
  );
}

function scoreText(value: number | null): string {
  return value === null ? 'No data' : `${Math.round(value)} / 100`;
}

function ReviewFacts({ breakdown }: { breakdown: ScoreBreakdown }) {
  const stats = breakdown.reviewStats;
  return (
    <>
      <Fact label="Reviews collected" value={String(stats.total)} />
      <Fact label="Counted toward the score" value={String(stats.included)} />
      <Fact label="Excluded as inauthentic" value={String(breakdown.excludedReviewCount)} />
      <Fact label="Counted at reduced weight" value={String(stats.downWeighted)} />
      <Fact label="Effective sample size" value={stats.effectiveSampleSize.toFixed(1)} />
      <Fact label="Real user score after filtering" value={scoreText(stats.realUserScore)} />
      <Fact label="Without the filter it would be" value={scoreText(stats.unfilteredRealUserScore)} />
      <Text style={styles.muted}>
        A review is excluded when its authenticity weight falls below {stats.exclusionThreshold}. At least{' '}
        {stats.minimumEffectiveReviews} effective reviews are needed for a score.
      </Text>
      {stats.excludedByReason.length > 0 ? (
        <>
          <Text style={styles.subheading}>Why reviews were excluded (a review can have several reasons)</Text>
          <ReasonList reasons={stats.excludedByReason} />
        </>
      ) : null}
    </>
  );
}

/** Renders exactly what /products/{id}/score returns; nothing here is hardcoded. */
export function BreakdownView({ breakdown }: { breakdown: ScoreBreakdown }) {
  return (
    <ScrollView contentContainerStyle={styles.content} contentInsetAdjustmentBehavior="automatic">
      <View style={styles.summary}>
        <ScoreRing score={breakdown.trueScore} band={breakdown.band} bandLabel={breakdown.bandLabel} size={112} />
        <View style={styles.summaryText}>
          <Text style={styles.verdict}>{breakdown.verdict}</Text>
          <Text style={styles.muted}>
            {breakdown.status === 'scored'
              ? `Scored with the ${breakdown.adapterLabel} method · confidence ${formatPercent(breakdown.confidence)}`
              : `Assessed with the ${breakdown.adapterLabel} method; no score until the missing data arrives`}
          </Text>
        </View>
      </View>

      {breakdown.status === 'insufficient_data' ? (
        <Section title="Why there is no score">
          {breakdown.insufficientReasons.map((reason) => (
            <Text key={reason} style={styles.body}>
              {'•'} {reason}
            </Text>
          ))}
          <Text style={styles.body}>Missing data: {breakdown.missingFields.join(', ')}</Text>
        </Section>
      ) : null}

      <Section title={`Sub-scores (${breakdown.subScores.length})`}>
        {breakdown.subScores.map((subScore) => (
          <SubScoreBar key={subScore.key} subScore={subScore} />
        ))}
      </Section>

      <Section title="Reviews">
        {breakdown.usesReviews ? (
          <ReviewFacts breakdown={breakdown} />
        ) : (
          <Text style={styles.body}>
            Not part of this score. The {breakdown.adapterLabel} method scores only what the label shows, because
            this product's data source has no reviews.
          </Text>
        )}
      </Section>

      <Section title={`Data sources (${breakdown.sources.length})`}>
        {breakdown.sources.map((source) => (
          <Fact key={`${source.kind}:${source.name}`} label={source.name} value={sourceCountText(source)} />
        ))}
      </Section>

      <Section title="Methodology">
        <Fact label="Methodology version" value={breakdown.methodologyVersion} />
        <Fact label="Weights fingerprint" value={breakdown.configHash} />
        <Fact label="Score last updated" value={formatDateTime(breakdown.lastUpdated)} />
        <Fact label="Data as of" value={formatDateTime(breakdown.dataAsOf)} />
      </Section>
    </ScrollView>
  );
}

export function BreakdownScreen({ route }: Props) {
  const { productId } = route.params;
  const resource = useProductStore((state) => state.breakdowns[productId]);
  const loadBreakdown = useProductStore((state) => state.loadBreakdown);

  useEffect(() => {
    void loadBreakdown(productId);
  }, [productId, loadBreakdown]);

  if (resource?.data) {
    return <BreakdownView breakdown={resource.data} />;
  }
  if (resource?.status === 'error') {
    return (
      <ErrorView
        message={resource.error ?? 'Could not load the breakdown.'}
        onRetry={() => void loadBreakdown(productId, { force: true })}
      />
    );
  }
  return <LoadingView label="Loading score breakdown" />;
}

const styles = StyleSheet.create({
  content: {
    padding: 16,
    gap: 16,
  },
  summary: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 16,
    backgroundColor: colors.surface,
    borderRadius: 16,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    padding: 16,
  },
  summaryText: {
    flex: 1,
    gap: 6,
  },
  verdict: {
    fontSize: 16,
    fontWeight: '600',
    color: colors.text,
  },
  section: {
    backgroundColor: colors.surface,
    borderRadius: 16,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
    paddingHorizontal: 16,
    paddingVertical: 12,
    gap: 6,
  },
  sectionTitle: {
    fontSize: 18,
    fontWeight: '700',
    color: colors.text,
    marginBottom: 2,
  },
  subheading: {
    fontSize: 15,
    fontWeight: '600',
    color: colors.text,
    marginTop: 8,
  },
  fact: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: 12,
    paddingVertical: 4,
  },
  factLabel: {
    flex: 1,
    fontSize: 15,
    color: colors.text,
  },
  factValue: {
    fontSize: 15,
    fontWeight: '600',
    color: colors.text,
    textAlign: 'right',
    flexShrink: 1,
  },
  body: {
    fontSize: 15,
    color: colors.text,
  },
  muted: {
    fontSize: 13,
    color: colors.textMuted,
  },
});
