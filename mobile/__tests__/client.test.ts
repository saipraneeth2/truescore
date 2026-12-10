import { ApiError, createApiClient, type FetchLike } from '../src/api/client';
import { productScored } from './helpers';

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: () => Promise.resolve(body),
  } as Response;
}

describe('api client', () => {
  test('builds the documented URLs', async () => {
    const calls: string[] = [];
    const fetchImpl: FetchLike = (input) => {
      calls.push(input);
      return Promise.resolve(jsonResponse(productScored));
    };
    const client = createApiClient('http://api.test', fetchImpl);
    await client.getProductByBarcode('2000000000299');
    await client.getProduct(29);
    await client.getScoreBreakdown(29);
    await client.getAlternatives(29);
    await client.searchProducts('greek yogurt');
    await client.getMethodology();
    expect(calls).toEqual([
      'http://api.test/api/v1/products/barcode/2000000000299',
      'http://api.test/api/v1/products/29',
      'http://api.test/api/v1/products/29/score',
      'http://api.test/api/v1/products/29/alternatives?limit=3',
      'http://api.test/api/v1/products?q=greek%20yogurt&limit=30',
      'http://api.test/api/v1/methodology',
    ]);
  });

  test('sends label photos as JSON and reads the features', async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    const fetchImpl: FetchLike = (input, init) => {
      calls.push({ url: input, init });
      return Promise.resolve(jsonResponse(productScored));
    };
    const client = createApiClient('http://api.test', fetchImpl);
    const photos = [{ mediaType: 'image/jpeg' as const, data: 'AAAA' }];
    await client.readLabel('0028000648503', photos);
    await client.getFeatures();
    expect(calls[0]?.url).toBe('http://api.test/api/v1/products/barcode/0028000648503/label');
    expect(calls[0]?.init?.method).toBe('POST');
    expect(calls[0]?.init?.headers).toEqual({ Accept: 'application/json', 'Content-Type': 'application/json' });
    expect(JSON.parse(String(calls[0]?.init?.body))).toEqual({ images: photos });
    expect(calls[1]?.url).toBe('http://api.test/api/v1/features');
    expect(calls[1]?.init?.method).toBeUndefined();
  });

  test('passes the server detail through on errors', async () => {
    const client = createApiClient('http://api.test', () =>
      Promise.resolve(jsonResponse({ detail: 'No product with barcode 123.' }, 404)),
    );
    await expect(client.getProductByBarcode('123')).rejects.toEqual(new ApiError('No product with barcode 123.', 404));
  });

  test('explains an unreachable server', async () => {
    const client = createApiClient('http://api.test', () => Promise.reject(new TypeError('Network request failed')));
    const error = await client.getProduct(1).catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBeNull();
    expect((error as ApiError).message).toMatch(/Can't reach the TrueScore server at http:\/\/api\.test/);
  });
});
