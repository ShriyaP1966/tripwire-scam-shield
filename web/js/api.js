// Thin client for the Tripwire API.
/** An API failure with the server's structured error code. */
export class ApiError extends Error {
  constructor(status, code, message, retryAfter) {
    super(message);
    this.status = status;
    this.code = code;
    this.retryAfter = retryAfter;
  }
}

/**
 * Fetch JSON from the same-origin API with a timeout.
 * @param {string} path API path, e.g. "/api/meta".
 * @param {RequestInit} [options]
 * @returns {Promise<any>} Parsed JSON body.
 * @throws {ApiError} On a non-2xx status, a timeout or a network error.
 */
async function request(path, options = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 20000);
  let res;
  try {
    res = await fetch(path, { ...options, signal: ctrl.signal, credentials: "same-origin" });
  } catch {
    throw new ApiError(0, "network", "network");
  } finally {
    clearTimeout(timer);
  }
  let body;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (!res.ok) {
    const err = (body && body.error) || {};
    throw new ApiError(
      res.status,
      err.code || "http_error",
      err.message || res.statusText,
      res.headers.get("Retry-After"),
    );
  }
  return body;
}

/** Typed wrappers for every endpoint the UI calls. */
export const api = {
  analyse: (payload) =>
    request("/api/analyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  strings: (lang) => request(`/api/i18n/${lang}`),
  meta: () => request("/api/meta"),
  examples: (lang) => request(`/api/examples?lang=${lang}`),
  playbooks: (lang) => request(`/api/playbooks?lang=${lang}`),
  plans: (lang) => request(`/api/plans?lang=${lang}`),
  resources: (lang) => request(`/api/resources?lang=${lang}`),
};
