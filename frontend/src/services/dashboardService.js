import { apiRequest } from './api';
import { getAuthSession } from './authService';

function requireToken() {
  const { token } = getAuthSession();
  if (!token) {
    throw new Error('Authentication required. Please sign in again.');
  }
  return token;
}

export async function fetchDashboardOverview() {
  return apiRequest('/api/dashboard/overview', {
    method: 'GET',
    token: requireToken(),
  });
}

export async function fetchTrips() {
  return apiRequest('/api/trips', {
    method: 'GET',
    token: requireToken(),
  });
}

export async function createTrip(payload) {
  return apiRequest('/api/trips', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function updateTrip(tripId, payload) {
  return apiRequest(`/api/trips/${tripId}`, {
    method: 'PATCH',
    token: requireToken(),
    body: payload,
  });
}

export async function deleteTrip(tripId) {
  return apiRequest(`/api/trips/${tripId}`, {
    method: 'DELETE',
    token: requireToken(),
  });
}

export async function fetchDisruptions() {
  return apiRequest('/api/disruptions', {
    method: 'GET',
    token: requireToken(),
  });
}

export async function createDisruption(payload) {
  return apiRequest('/api/disruptions', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function updateDisruptionStatus(disruptionId, status) {
  return apiRequest(`/api/disruptions/${disruptionId}`, {
    method: 'PATCH',
    token: requireToken(),
    body: { status },
  });
}

export async function analyzeDisruption(disruptionId) {
  return apiRequest('/api/recovery/analyze', {
    method: 'POST',
    token: requireToken(),
    body: { disruption_id: disruptionId },
  });
}

export async function chatWithRecoveryAssistant(disruptionId, message, history = []) {
  return apiRequest('/api/recovery/chat', {
    method: 'POST',
    token: requireToken(),
    body: { disruption_id: disruptionId, message, history },
  });
}

export async function fetchRecoveryPlans() {
  return apiRequest('/api/recovery/plans', {
    method: 'GET',
    token: requireToken(),
  });
}

export async function saveRecoveryPlan(payload) {
  return apiRequest('/api/recovery/plans', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function saveQuickRecoveryRoute(payload) {
  return apiRequest('/api/recovery/plans/from-route', {
    method: 'POST',
    token: requireToken(),
    body: payload,
  });
}

export async function updateRecoveryPlanStatus(planId, status) {
  return apiRequest(`/api/recovery/plans/${planId}`, {
    method: 'PATCH',
    token: requireToken(),
    body: { status },
  });
}

export async function deleteRecoveryPlan(planId) {
  return apiRequest(`/api/recovery/plans/${planId}`, {
    method: 'DELETE',
    token: requireToken(),
  });
}

export async function fetchDisruptionAlerts() {
  return apiRequest('/api/alerts', {
    method: 'GET',
    token: requireToken(),
  });
}
