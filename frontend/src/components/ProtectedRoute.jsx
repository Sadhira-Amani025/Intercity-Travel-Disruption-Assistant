import React from 'react';
import { Navigate } from 'react-router-dom';
import { getAuthSession } from '../services/authService';

export default function ProtectedRoute({ allowedRole, children }) {
  const { token, role } = getAuthSession();

  if (!token) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRole && role !== allowedRole) {
    return <Navigate to={role === 'admin' ? '/admin/dashboard' : '/dashboard'} replace />;
  }

  return children;
}
