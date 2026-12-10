import { api } from '../src/api/client';
import { useProductStore } from '../src/store/productStore';
import { useSearchStore } from '../src/store/searchStore';
import { productInsufficient, productScored, resetStores, searchYogurt } from './helpers';

beforeEach(resetStores);

describe('product store', () => {
  test('loads a product once and serves it from the cache afterwards', async () => {
    const getProduct = jest.spyOn(api, 'getProduct').mockResolvedValue(productScored);
    await useProductStore.getState().loadProduct(productScored.id);
    await useProductStore.getState().loadProduct(productScored.id);
    expect(getProduct).toHaveBeenCalledTimes(1);
    expect(useProductStore.getState().products[productScored.id]).toEqual({
      status: 'ready',
      data: productScored,
      error: null,
    });
    await useProductStore.getState().loadProduct(productScored.id, { force: true });
    expect(getProduct).toHaveBeenCalledTimes(2);
  });

  test('barcode lookups are cached and remembered as recent', async () => {
    jest.spyOn(api, 'getProductByBarcode').mockResolvedValue(productInsufficient);
    jest.spyOn(api, 'getProduct').mockResolvedValue(productScored);
    await useProductStore.getState().loadProduct(productScored.id);
    const id = await useProductStore.getState().loadByBarcode(` ${productInsufficient.barcode} `);
    expect(id).toBe(productInsufficient.id);
    expect(useProductStore.getState().recentIds).toEqual([productInsufficient.id, productScored.id]);
  });

  test('a failed load keeps the error for the screen to show', async () => {
    jest.spyOn(api, 'getProduct').mockRejectedValue(new Error('offline'));
    await useProductStore.getState().loadProduct(7);
    expect(useProductStore.getState().products[7]?.status).toBe('error');
  });

  test('search results land in the product cache', async () => {
    jest.spyOn(api, 'searchProducts').mockResolvedValue(searchYogurt);
    await useSearchStore.getState().search('yogurt');
    expect(useSearchStore.getState().results).toHaveLength(searchYogurt.items.length);
    for (const item of searchYogurt.items) {
      expect(useProductStore.getState().products[item.id]?.data).toEqual(item);
    }
  });

  test('a slow earlier search cannot overwrite a newer one', async () => {
    let finishFirst: (value: typeof searchYogurt) => void = () => undefined;
    jest
      .spyOn(api, 'searchProducts')
      .mockImplementationOnce(() => new Promise((resolve) => (finishFirst = resolve)))
      .mockResolvedValueOnce({ query: 'skyr', items: searchYogurt.items.slice(0, 1) });
    const first = useSearchStore.getState().search('yogurt');
    await useSearchStore.getState().search('skyr');
    finishFirst(searchYogurt);
    await first;
    expect(useSearchStore.getState().results).toHaveLength(1);
  });
});
