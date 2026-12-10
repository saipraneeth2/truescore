import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { colors } from '../theme/colors';
import { SecondaryButton } from './Buttons';

export function LoadingView({ label }: { label: string }) {
  return (
    <View style={styles.container} accessible accessibilityLabel={label} accessibilityState={{ busy: true }}>
      <ActivityIndicator color={colors.accent} size="large" />
      <Text style={styles.text}>{label}</Text>
    </View>
  );
}

export function ErrorView({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <View style={styles.container}>
      <Text style={styles.title} accessibilityRole="alert">
        {message}
      </Text>
      {onRetry ? <SecondaryButton label="Try again" onPress={onRetry} /> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    padding: 24,
    gap: 16,
    alignItems: 'center',
    justifyContent: 'center',
  },
  text: {
    fontSize: 15,
    color: colors.textMuted,
  },
  title: {
    fontSize: 16,
    color: colors.text,
    textAlign: 'center',
  },
});
