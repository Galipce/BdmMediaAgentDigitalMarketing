declare module 'react-native' {
  export const StyleSheet: {
    create: <T extends Record<string, any>>(styles: T) => T;
  };
  export const Text: any;
  export const View: any;
  export const SafeAreaView: any;
  export const StatusBar: any;
  export const ScrollView: any;
  export const TouchableOpacity: any;
  export const Pressable: any;
  export const FlatList: any;
}
