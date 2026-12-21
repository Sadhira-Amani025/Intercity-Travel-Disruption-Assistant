const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000').replace(
  /\/$/,
  ''
);

export class ApiError extends Error {
  constructor(message, status, details = null) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.details = details;
  }
}

function extractErrorMessage(data, fallback) {
  if (!data) return fallback;
  if (typeof data.detail === 'string') return data.detail;
  if (Array.isArray(data.detail) && data.detail.length > 0) {
    const first = data.detail[0];
    if (typeof first === 'string') return first;
    if (first?.msg) {
      return first.msg.replace(/^Value error,\s*/i, '');
    }
  }
  if (typeof data.message === 'string') return data.message;
  return fallback;
}

export async function apiRequest(path, { method = 'GET', body = null, token = null } = {}) {
  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;
  const headers = {
    Accept: 'application/json',
  };

  if (body !== null && !isFormData) {
    headers['Content-Type'] = 'application/json';
  }
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  let response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body !== null ? (isFormData ? body : JSON.stringify(body)) : undefined,
    });
  } catch (err) {
    if (API_BASE_URL && path.startsWith('/api')) {
      try {
        response = await fetch(path, {
          method,
          headers,
          body: body !== null ? (isFormData ? body : JSON.stringify(body)) : undefined,
        });
      } catch {
        throw new ApiError(
          'Unable to reach the server. Please make sure the backend API is running on http://127.0.0.1:8000.',
          0
        );
      }
    } else {
      throw new ApiError(
        'Unable to reach the server. Please make sure the backend API is running on http://127.0.0.1:8000.',
        0
      );
    }
  }

  const contentType = response.headers.get('content-type') || '';
  const data = contentType.includes('application/json')
    ? await response.json().catch(() => null)
    : contentType.includes('text/')
      ? await response.text().catch(() => null)
      : null;

  if (!response.ok) {
    throw new ApiError(
      extractErrorMessage(data, `Request failed with status ${response.status}`),
      response.status,
      data
    );
  }

  return data;
}
