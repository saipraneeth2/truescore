import { bandColors, colors, insufficientColors } from '../src/theme/colors';
import { contrastRatio } from '../src/theme/contrast';

const MINIMUM = 4.5;
const backgrounds = [colors.surface, colors.background];

describe('colour contrast (WCAG AA, 4.5:1)', () => {
  test.each([...Object.entries(bandColors), ['insufficient', insufficientColors] as const])(
    '%s text passes on white, the screen background and its own tint',
    (_, tone) => {
      for (const background of [...backgrounds, tone.tint]) {
        expect(contrastRatio(tone.foreground, background)).toBeGreaterThanOrEqual(MINIMUM);
      }
    },
  );

  test('body, muted and accent text pass on every background', () => {
    for (const foreground of [colors.text, colors.textMuted, colors.accent]) {
      for (const background of [...backgrounds, colors.accentTint]) {
        expect(contrastRatio(foreground, background)).toBeGreaterThanOrEqual(MINIMUM);
      }
    }
  });

  test('button label passes on the accent colour', () => {
    expect(contrastRatio(colors.onAccent, colors.accent)).toBeGreaterThanOrEqual(MINIMUM);
  });

  test('the contrast function matches known values', () => {
    expect(contrastRatio('#000000', '#FFFFFF')).toBeCloseTo(21, 5);
    expect(contrastRatio('#FFFFFF', '#FFFFFF')).toBeCloseTo(1, 5);
  });
});
