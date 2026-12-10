import { StyleSheet, Text, View } from 'react-native';
import Svg, { Circle } from 'react-native-svg';

import type { Band } from '../api/types';
import { colors, toneFor } from '../theme/colors';

export interface ScoreRingProps {
  score: number | null;
  band: Band | null;
  bandLabel: string | null;
  size?: number;
}

export function scoreRingLabel(score: number | null, bandLabel: string | null): string {
  if (score === null) {
    return 'TrueScore unavailable: insufficient data';
  }
  return bandLabel ? `TrueScore ${score} out of 100, ${bandLabel}` : `TrueScore ${score} out of 100`;
}

/**
 * The 0-100 TrueScore as a ring in its band colour. The band's text label is always
 * drawn inside the ring, so colour is never the only signal, and screen readers get
 * one spoken label for the whole ring.
 */
export function ScoreRing({ score, band, bandLabel, size = 168 }: ScoreRingProps) {
  const stroke = Math.max(5, Math.round(size / 12));
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const center = size / 2;
  const tone = toneFor(score === null ? null : band);
  const fraction = score === null ? 0 : Math.max(0, Math.min(100, score)) / 100;
  // Small rings (list rows) have no room for the long caption; their row spells it out.
  const caption = score === null ? (size < 100 ? 'No score' : 'Insufficient data') : bandLabel;

  return (
    <View
      accessible
      accessibilityRole="image"
      accessibilityLabel={scoreRingLabel(score, bandLabel)}
      testID="score-ring"
      style={{ width: size, height: size }}
    >
      <Svg width={size} height={size}>
        <Circle cx={center} cy={center} r={radius} stroke={colors.track} strokeWidth={stroke} fill="none" />
        {score !== null ? (
          <Circle
            cx={center}
            cy={center}
            r={radius}
            stroke={tone.foreground}
            strokeWidth={stroke}
            fill="none"
            strokeLinecap="round"
            strokeDasharray={`${circumference} ${circumference}`}
            strokeDashoffset={circumference * (1 - fraction)}
            transform={`rotate(-90 ${center} ${center})`}
          />
        ) : null}
      </Svg>
      <View style={[StyleSheet.absoluteFill, styles.center]}>
        <Text style={[styles.score, { color: tone.foreground, fontSize: Math.round(size * 0.3) }]}>
          {score === null ? '—' : score}
        </Text>
        {caption ? (
          <Text
            numberOfLines={2}
            style={[styles.caption, { color: tone.foreground, fontSize: Math.max(11, Math.round(size * 0.085)) }]}
          >
            {caption}
          </Text>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  center: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 8,
  },
  score: {
    fontWeight: '700',
    fontVariant: ['tabular-nums'],
  },
  caption: {
    fontWeight: '600',
    textAlign: 'center',
  },
});
