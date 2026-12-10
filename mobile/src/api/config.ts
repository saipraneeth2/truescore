import Constants from 'expo-constants';
import { Platform } from 'react-native';

const API_PORT = 8000;

/**
 * Where the TrueScore API lives.
 *
 * 1. EXPO_PUBLIC_API_URL, when set (e.g. a deployed API or a tunnel).
 * 2. On web, the host that served the page.
 * 3. On a device or simulator, the machine running Metro: Expo reports it as
 *    hostUri ("192.168.1.20:8081"), and the API runs on the same machine.
 * 4. Otherwise localhost (10.0.2.2 on the Android emulator).
 */
export function resolveApiBaseUrl(): string {
  const fromEnv = process.env.EXPO_PUBLIC_API_URL;
  if (fromEnv) {
    return fromEnv.replace(/\/+$/, '');
  }
  if (Platform.OS === 'web' && typeof window !== 'undefined' && window.location?.hostname) {
    return `${window.location.protocol}//${window.location.hostname}:${API_PORT}`;
  }
  const host = Constants.expoConfig?.hostUri?.split(':')[0];
  if (host) {
    return `http://${host}:${API_PORT}`;
  }
  return Platform.OS === 'android' ? `http://10.0.2.2:${API_PORT}` : `http://localhost:${API_PORT}`;
}
