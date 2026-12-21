import { apiRequest } from './api';

const TOKEN_KEY = 'travelassist_access_token';
const ROLE_KEY = 'travelassist_user_role';
const PROFILE_KEY = 'travelassist_user_profile';

export function storeAuthSession({ access_token, role, user }, rememberMe = false) {
  clearAuthSession();
  const storage = rememberMe ? window.localStorage : window.sessionStorage;
  storage.setItem(TOKEN_KEY, access_token);
  storage.setItem(ROLE_KEY, role);
  storage.setItem(PROFILE_KEY, JSON.stringify(user));
}

export function getAuthSession() {
  const storages = [window.sessionStorage, window.localStorage];
  for (const storage of storages) {
    const token = storage.getItem(TOKEN_KEY);
    const role = storage.getItem(ROLE_KEY);
    const rawProfile = storage.getItem(PROFILE_KEY);
    if (token && role) {
      let user = null;
      try {
        user = rawProfile ? JSON.parse(rawProfile) : null;
      } catch {
        user = null;
      }
      return { token, role, user };
    }
  }
  return { token: null, role: null, user: null };
}

export function clearAuthSession() {
  for (const storage of [window.sessionStorage, window.localStorage]) {
    storage.removeItem(TOKEN_KEY);
    storage.removeItem(ROLE_KEY);
    storage.removeItem(PROFILE_KEY);
  }
}

export async function registerUser(payload) {
  return apiRequest('/api/auth/register', {
    method: 'POST',
    body: payload,
  });
}

export async function loginUser({ email, password, rememberMe }) {
  const data = await apiRequest('/api/auth/login', {
    method: 'POST',
    body: {
      email,
      password,
      remember_me: Boolean(rememberMe),
    },
  });
  storeAuthSession(data, Boolean(rememberMe));
  return data;
}

export async function loginAdmin({ identifier, password }) {
  const data = await apiRequest('/api/admin/login', {
    method: 'POST',
    body: {
      identifier,
      password,
    },
  });
  // Admin sessions stay in sessionStorage by default for tighter security
  storeAuthSession(data, false);
  return data;
}

export async function fetchCurrentProfile() {
  const { token } = getAuthSession();
  if (!token) {
    throw new Error('No active session token');
  }
  return apiRequest('/api/auth/me', {
    method: 'GET',
    token,
  });
}

export async function fetchAdminOverview() {
  const { token } = getAuthSession();
  if (!token) {
    throw new Error('No active session token');
  }
  return apiRequest('/api/admin/overview', {
    method: 'GET',
    token,
  });
}

export async function updateUserProfile(payload) {
  const { token } = getAuthSession();
  if (!token) {
    throw new Error('No active session token');
  }
  const updated = await apiRequest('/api/auth/profile', {
    method: 'PUT',
    token,
    body: payload,
  });

  // Keep cached profile in sync inside whichever storage holds the active token
  for (const storage of [window.sessionStorage, window.localStorage]) {
    if (storage.getItem(TOKEN_KEY)) {
      storage.setItem(PROFILE_KEY, JSON.stringify(updated));
    }
  }
  return updated;
}

export async function sendForgotPasswordOtp(email) {
  return apiRequest('/api/auth/forgot-password/send-otp', {
    method: 'POST',
    body: { email },
  });
}

export async function resetPasswordWithOtp({ email, otp, newPassword, confirmPassword }) {
  return apiRequest('/api/auth/forgot-password/reset', {
    method: 'POST',
    body: {
      email,
      otp,
      new_password: newPassword,
      confirm_password: confirmPassword,
    },
  });
}
