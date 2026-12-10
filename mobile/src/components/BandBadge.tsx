import { StyleSheet, Text, View } from 'react-native';

import type { Band } from '../api/types';
import { toneFor } from '../theme/colors';

export interface BandBadgeProps {
  band: Band | null;
  label: string | null;
  score?: number | null;
}

/** A band as a pill: tinted background, band-coloured text, always with its label. */
export function BandBadge({ band, label, score }: BandBadgeProps) {
  const unscored = band === null || label === null;
  const tone = toneFor(unscored ? null : band);
  const text = unscored ? 'Insufficient data' : score !== undefined && score !== null ? `${score} · ${label}` : label;
  const spoken = unscored
    ? 'Insufficient data'
    : score !== undefined && score !== null
      ? `TrueScore ${score}, ${label}`
      : label;
  return (
    <View
      accessible
      accessibilityLabel={spoken}
      style={[styles.badge, { backgroundColor: tone.tint, borderColor: tone.foreground }]}
    >
      <Text style={[styles.text, { color: tone.foreground }]}>{text}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    alignSelf: 'flex-start',
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 3,
  },
  text: {
    fontSize: 13,
    fontWeight: '700',
  },
});
