import type { Band } from '../api/types';

/**
 * Every text colour here reaches at least 4.5:1 against each background it is drawn
 * on (white, the screen background, and its own tint). __tests__/colors.test.ts
 * checks this, so a palette change that breaks contrast fails the build.
 */
export const colors = {
  background: '#F9FAFB',
  surface: '#FFFFFF',
  text: '#101828',
  textMuted: '#475467',
  border: '#D0D5DD',
  track: '#EAECF0',
  accent: '#1D4ED8',
  accentTint: '#EFF8FF',
  onAccent: '#FFFFFF',
  overlay: 'rgba(16, 24, 40, 0.45)',
} as const;

export interface ToneColors {
  foreground: string;
  tint: string;
}

/** Colour for each band. The band's text label is always shown next to it. */
export const bandColors: Record<Band, ToneColors> = {
  red: { foreground: '#B42318', tint: '#FEF3F2' },
  amber: { foreground: '#B54708', tint: '#FFFAEB' },
  green: { foreground: '#067647', tint: '#ECFDF3' },
};

export const insufficientColors: ToneColors = { foreground: '#475467', tint: '#F2F4F7' };

export function toneFor(band: Band | null): ToneColors {
  return band ? bandColors[band] : insufficientColors;
}
