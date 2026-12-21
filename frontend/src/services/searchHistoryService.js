import { apiRequest } from './api';
import { getAuthSession } from './authService';

function requireToken() {
  const { token } = getAuthSession();
  if (!token) {
    throw new Error('Authentication required. Please sign in again.');
  }
  return token;
}

export async function saveSearchHistory(payload) {
  return apiRequest('/api/searches', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function fetchSearchHistory() {
  return apiRequest('/api/searches', {
    method: 'GET',
    token: requireToken(),
  });
}

export async function fetchSearchHistoryDetail(searchId) {
  return apiRequest(`/api/searches/${searchId}`, {
    method: 'GET',
    token: requireToken(),
  });
}

export async function deleteSearchHistory(searchId) {
  return apiRequest(`/api/searches/${searchId}`, {
    method: 'DELETE',
    token: requireToken(),
  });
}

export async function chatWithSearchedRoutes(searchId, message, history = []) {
  return apiRequest(`/api/searches/${searchId}/chat`, {
    method: 'POST',
    token: requireToken(),
    body: { message, history },
  });
}

export async function fetchAssistantSession(searchId = null) {
  const qs = searchId ? `?search_id=${encodeURIComponent(searchId)}` : '';
  return apiRequest(`/api/searches/assistant/session${qs}`, {
    method: 'GET',
    token: requireToken(),
  });
}

export async function submitAssistantChat({
  searchId = null,
  message,
  routeId = null,
  routeContext = null,
}) {
  return apiRequest('/api/searches/assistant/chat', {
    method: 'POST',
    token: requireToken(),
    body: {
      search_id: searchId ? Number(searchId) : null,
      message,
      route_id: routeId || null,
      route_context: routeContext || null,
    },
  });
}

export async function resetAssistantSession(searchId = null) {
  const qs = searchId ? `?search_id=${encodeURIComponent(searchId)}` : '';
  return apiRequest(`/api/searches/assistant/session${qs}`, {
    method: 'DELETE',
    token: requireToken(),
  });
}
