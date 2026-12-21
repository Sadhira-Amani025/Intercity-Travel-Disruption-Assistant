import { apiRequest } from './api';
import { getAuthSession } from './authService';

function requireAdminToken() {
  const { token } = getAuthSession();
  if (!token) {
    throw new Error('Administrator authentication required.');
  }
  return token;
}

export async function fetchAdminSchedules(filters = {}) {
  const params = new URLSearchParams();
  if (filters.mode) params.set('mode', filters.mode);
  if (filters.origin) params.set('origin', filters.origin);
  if (filters.destination) params.set('destination', filters.destination);
  if (filters.service_status) params.set('service_status', filters.service_status);
  const qs = params.toString();
  return apiRequest(`/api/admin/schedules${qs ? `?${qs}` : ''}`, {
    method: 'GET',
    token: requireAdminToken(),
  });
}

export async function createAdminSchedule(payload) {
  return apiRequest('/api/admin/schedules', {
    method: 'POST',
    token: requireAdminToken(),
    body: payload,
  });
}

export async function updateAdminSchedule(scheduleId, payload) {
  return apiRequest(`/api/admin/schedules/${scheduleId}`, {
    method: 'PATCH',
    token: requireAdminToken(),
    body: payload,
  });
}

export async function deleteAdminSchedule(scheduleId) {
  return apiRequest(`/api/admin/schedules/${scheduleId}`, {
    method: 'DELETE',
    token: requireAdminToken(),
  });
}

export async function uploadSchedulesCsv(file) {
  const csvContent = await file.text();
  return apiRequest('/api/admin/schedules/upload-csv', {
    method: 'POST',
    token: requireAdminToken(),
    body: { csv_content: csvContent },
  });
}

export async function fetchScheduleCsvTemplate() {
  return apiRequest('/api/admin/schedules/csv-template', {
    method: 'GET',
    token: requireAdminToken(),
  });
}

export async function fetchAdminMonitoring() {
  return apiRequest('/api/admin/monitoring', {
    method: 'GET',
    token: requireAdminToken(),
  });
}

export async function testAdminSmtp() {
  return apiRequest('/api/admin/test-smtp', {
    method: 'POST',
    token: requireAdminToken(),
  });
}

export async function createAdminUser(payload) {
  return apiRequest('/api/admin/users', {
    method: 'POST',
    token: requireAdminToken(),
    body: payload,
  });
}

export async function fetchAdminUserDetail(userId) {
  return apiRequest(`/api/admin/users/${userId}`, {
    method: 'GET',
    token: requireAdminToken(),
  });
}

export async function updateAdminUser(userId, payload) {
  return apiRequest(`/api/admin/users/${userId}`, {
    method: 'PATCH',
    token: requireAdminToken(),
    body: payload,
  });
}

export async function resetAdminUserPassword(userId, newPassword) {
  return apiRequest(`/api/admin/users/${userId}/reset-password`, {
    method: 'POST',
    token: requireAdminToken(),
    body: { new_password: newPassword },
  });
}

export async function deleteAdminUser(userId) {
  return apiRequest(`/api/admin/users/${userId}`, {
    method: 'DELETE',
    token: requireAdminToken(),
  });
}
