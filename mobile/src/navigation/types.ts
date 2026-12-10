export type RootStackParamList = {
  Scan: undefined;
  Product: { productId: number };
  Breakdown: { productId: number };
  Methodology: undefined;
  /** Photograph a product's label; productId is set when the product is already open. */
  LabelCapture: { barcode: string; productId?: number };
};
