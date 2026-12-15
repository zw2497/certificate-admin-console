import { useEffect, useState } from 'react';

export async function requestApi(path, token, options = {}) {
  const response = await fetch(`/api${path}`, {
    ...options,
    headers: { Authorization: `Bearer ${token}`, ...options.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    const error = new Error(body?.error?.message ?? 'The request failed. Try again.');
    error.status = response.status;
    throw error;
  }
  return response;
}

export function useResource(path, token, revision = 0) {
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    const { signal } = controller;
    requestApi(path, token, { signal })
      .then(response => response.json())
      .then(data => {
        if (!signal.aborted) setResult({ path, revision, data });
      })
      .catch(error => {
        if (!signal.aborted) setResult({ path, revision, error: error.message });
      });
    return () => controller.abort();
  }, [path, token, revision]);

  if (!path || result?.path !== path || result.revision !== revision) return { loading: Boolean(path) };
  return result;
}
