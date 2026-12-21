import { apiRequest } from './api';
import { getAuthSession } from './authService';

function requireToken() {
  const { token } = getAuthSession();
  if (!token) {
    throw new Error('Authentication required. Please sign in again.');
  }
  return token;
}

export async function submitJourneyRecovery(payload) {
  return apiRequest('/api/journey-recovery/submit', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function checkTrainDisruption(payload) {
  return apiRequest('/api/journey-recovery/disruption-check', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function runLiveWebSearch(payload) {
  return apiRequest('/api/journey-recovery/web-search', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function fetchJourneySearchHistory() {
  return apiRequest('/api/journey-recovery/history', {
    method: 'GET',
    token: requireToken(),
  });
}

export async function fetchJourneySearchDetail(searchId) {
  return apiRequest(`/api/journey-recovery/history/${searchId}`, {
    method: 'GET',
    token: requireToken(),
  });
}
