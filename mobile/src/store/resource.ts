export type LoadStatus = 'idle' | 'loading' | 'ready' | 'error';

/** One piece of server data and where its request stands. */
export interface Resource<T> {
  status: LoadStatus;
  data: T | null;
  error: string | null;
}

export const idle = <T>(): Resource<T> => ({ status: 'idle', data: null, error: null });

/** Keeps any previous data visible while it reloads. */
export const loading = <T>(previous?: Resource<T>): Resource<T> => ({
  status: 'loading',
  data: previous?.data ?? null,
  error: null,
});

export const ready = <T>(data: T): Resource<T> => ({ status: 'ready', data, error: null });

export const failed = <T>(error: string, previous?: Resource<T>): Resource<T> => ({
  status: 'error',
  data: previous?.data ?? null,
  error,
});
