import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertCircle,
  Eye,
  EyeOff,
  Lock,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { getAuthSession, loginAdmin } from '../services/authService';

export default function AdminLoginPage() {
  const navigate = useNavigate();
  const location = useLocation();

  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    const { token, role } = getAuthSession();
    if (token && role === 'admin') {
      navigate('/admin/dashboard', { replace: true });
      return;
    }
    setIdentifier('');
    setPassword('');
    setShowPassword(false);
    setErrors({});
    setServerError('');
  }, [location.key, navigate]);

  const validate = () => {
    const nextErrors = {};
    if (!identifier.trim()) {
      nextErrors.identifier = 'Administrator username or email is required.';
    }
    if (!password) {
      nextErrors.password = 'Administrator password is required.';
    }
    setErrors(nextErrors);
    return Object.keys(nextErrors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setServerError('');
    if (!validate()) return;

    setSubmitting(true);
    try {
      await loginAdmin({
        identifier: identifier.trim().toLowerCase(),
        password,
      });
      navigate('/admin/dashboard', { replace: true });
    } catch (err) {
      setServerError(err.message || 'Invalid administrator credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-shell">
        <aside
          className="auth-aside"
          style={{ background: 'linear-gradient(155deg, #0b1f3a 0%, #143666 100%)' }}
        >
          <div>
            <h2>TravelAssist Admin Access</h2>
            <p>
              Secure role-protected operations console to manage traveler accounts, monitor
              disruption searches, oversee recovery plans, and maintain transport schedules.
            </p>
            <ul className="auth-aside-list">
              <li>
                <Activity size={18} />
                <span>Real-time monitoring across travelers, searches, and recovery plans</span>
              </li>
              <li>
                <ShieldCheck size={18} />
                <span>Strict JWT role verification with session-only admin tokens</span>
              </li>
            </ul>
          </div>

          <div className="auth-aside-note">
            Restricted access: Administrator credentials are provisioned server-side and cannot be
            registered publicly.
          </div>
        </aside>

        <section className="auth-form-panel">
          <div className="auth-header">
            <h1>Administrator Sign In</h1>
            <p>Enter your administrator username or email and password.</p>
          </div>

          {serverError && (
            <div className="alert alert-error" role="alert">
              <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} autoComplete="off" noValidate>
            <div className="form-group">
              <label htmlFor="admin-identifier" className="form-label">
                Admin Username or Email
              </label>
              <div className="input-wrapper">
                <UserCheck size={17} className="input-icon" />
                <input
                  id="admin-identifier"
                  name="travelassist_admin_identifier"
                  type="text"
                  className={`form-input ${errors.identifier ? 'invalid' : ''}`}
                  placeholder="Enter admin username or email"
                  value={identifier}
                  onChange={(e) => {
                    setIdentifier(e.target.value);
                    setErrors((prev) => ({ ...prev, identifier: '' }));
                    setServerError('');
                  }}
                  autoComplete="off"
                  required
                />
              </div>
              {errors.identifier && <p className="field-error">{errors.identifier}</p>}
            </div>

            <div className="form-group" style={{ marginBottom: '22px' }}>
              <label htmlFor="admin-password" className="form-label">
                Password
              </label>
              <div className="input-wrapper">
                <Lock size={17} className="input-icon" />
                <input
                  id="admin-password"
                  name="travelassist_admin_password"
                  type={showPassword ? 'text' : 'password'}
                  className={`form-input with-toggle ${errors.password ? 'invalid' : ''}`}
                  placeholder="Enter administrator password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value);
                    setErrors((prev) => ({ ...prev, password: '' }));
                    setServerError('');
                  }}
                  autoComplete="new-password"
                  required
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                >
                  {showPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {errors.password && <p className="field-error">{errors.password}</p>}
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%' }}
              disabled={submitting}
            >
              {submitting ? 'Verifying Access...' : 'Sign In to Admin Console'}
            </button>
          </form>

          <p className="auth-footer-link">
            Traveler account?{' '}
            <Link to="/login" className="text-link">
              User Login
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
