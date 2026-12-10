import { createNativeStackNavigator } from '@react-navigation/native-stack';

import { BreakdownScreen } from '../screens/BreakdownScreen';
import { MethodologyScreen } from '../screens/MethodologyScreen';
import { ProductScreen } from '../screens/ProductScreen';
import { ScanScreen } from '../screens/ScanScreen';
import { colors } from '../theme/colors';
import type { RootStackParamList } from './types';

const Stack = createNativeStackNavigator<RootStackParamList>();

export function RootNavigator() {
  return (
    <Stack.Navigator
      initialRouteName="Scan"
      screenOptions={{
        headerTintColor: colors.accent,
        headerTitleStyle: { color: colors.text },
        contentStyle: { backgroundColor: colors.background },
      }}
    >
      <Stack.Screen name="Scan" component={ScanScreen} options={{ title: 'TrueScore' }} />
      <Stack.Screen name="Product" component={ProductScreen} options={{ title: 'Product' }} />
      <Stack.Screen name="Breakdown" component={BreakdownScreen} options={{ title: 'Score breakdown' }} />
      <Stack.Screen name="Methodology" component={MethodologyScreen} options={{ title: 'How TrueScore works' }} />
    </Stack.Navigator>
  );
}
