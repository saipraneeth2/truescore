import { Pressable, StyleSheet, Text } from 'react-native';

import { colors } from '../theme/colors';

export interface ButtonProps {
  label: string;
  onPress: () => void;
  accessibilityHint?: string;
  disabled?: boolean;
}

export function PrimaryButton({ label, onPress, accessibilityHint, disabled }: ButtonProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: Boolean(disabled) }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [styles.base, styles.primary, (pressed || disabled) && styles.dimmed]}
    >
      <Text style={[styles.text, styles.primaryText]}>{label}</Text>
    </Pressable>
  );
}

export function SecondaryButton({ label, onPress, accessibilityHint, disabled }: ButtonProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: Boolean(disabled) }}
      disabled={disabled}
      onPress={onPress}
      style={({ pressed }) => [styles.base, styles.secondary, (pressed || disabled) && styles.dimmed]}
    >
      <Text style={[styles.text, styles.secondaryText]}>{label}</Text>
    </Pressable>
  );
}

export function TextButton({ label, onPress, accessibilityHint }: ButtonProps) {
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityHint={accessibilityHint}
      onPress={onPress}
      hitSlop={8}
      style={({ pressed }) => [styles.textButton, pressed && styles.dimmed]}
    >
      <Text style={[styles.text, styles.secondaryText]}>{label}</Text>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  base: {
    minHeight: 48,
    borderRadius: 12,
    paddingHorizontal: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  primary: {
    backgroundColor: colors.accent,
  },
  secondary: {
    backgroundColor: colors.surface,
    borderWidth: 1.5,
    borderColor: colors.accent,
  },
  textButton: {
    minHeight: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dimmed: {
    opacity: 0.7,
  },
  text: {
    fontSize: 16,
    fontWeight: '600',
  },
  primaryText: {
    color: colors.onAccent,
  },
  secondaryText: {
    color: colors.accent,
  },
});
