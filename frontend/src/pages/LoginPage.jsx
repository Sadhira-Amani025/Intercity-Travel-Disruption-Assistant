import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Compass,
  Eye,
  EyeOff,
  Lock,
  Mail,
} from 'lucide-react';
import { loginUser } from '../services/authService';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const initialEmail = location.state?.registeredEmail || '';
  const initialBanner = location.state?.successMessage || '';

  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Reset fields cleanly whenever /login is visited after sign-out so previous user credentials are not shown
  useEffect(() => {
    setEmail(location.state?.registeredEmail || '');
    setPassword('');
    setShowPassword(false);
    setErrors({});
    setServerError('');
  }, [location.key, location.state]);

  const validate = () => {
    const nextErrors = {};
    if (!email.trim()) {
      nextErrors.email = 'Email address is required.';
    } else if (!EMAIL_REGEX.test(email.trim())) {
      nextErrors.email = 'Please enter a valid email address.';
    }
    if (!password) {
      nextErrors.password = 'Password is required.';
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
      await loginUser({
        email: email.trim().toLowerCase(),
        password,
        rememberMe: false,
      });
      navigate('/dashboard', { replace: true });
    } catch (err) {
      setServerError(err.message || 'Unable to sign in. Please check your credentials.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-shell">
        <aside className="auth-aside">
          <div>
            <h2>Welcome Back to TravelAssist</h2>
            <p>
              Sign in to access your traveler dashboard and stay ready for upcoming intercity
              disruption recovery tools.
            </p>
            <ul className="auth-aside-list">
              <li>
                <Compass size={18} />
                <span>Fast access to your traveler profile</span>
              </li>
              <li>
                <Lock size={18} />
                <span>Signed JWT authentication verified by FastAPI</span>
              </li>
            </ul>
          </div>

          <div className="auth-aside-note">
            Forgot your password? Use <strong>Forgot Password?</strong> below the password field to
            reset it securely via email OTP.
          </div>
        </aside>

        <section className="auth-form-panel">
          <div className="auth-header">
            <h1>User Login</h1>
            <p>Sign in with your registered traveler email and password.</p>
          </div>

          {initialBanner && !serverError && (
            <div className="alert alert-success" role="status">
              <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{initialBanner}</span>
            </div>
          )}

          {serverError && (
            <div className="alert alert-error" role="alert">
              <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{serverError}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} autoComplete="off" noValidate>
            <div className="form-group">
              <label htmlFor="login-email" className="form-label">
                Email Address
              </label>
              <div className="input-wrapper">
                <Mail size={17} className="input-icon" />
                <input
                  id="login-email"
                  name="travelassist_user_email"
                  type="email"
                  className={`form-input ${errors.email ? 'invalid' : ''}`}
                  placeholder="you@example.com"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value);
                    setErrors((prev) => ({ ...prev, email: '' }));
                    setServerError('');
                  }}
                  autoComplete="off"
                  required
                />
              </div>
              {errors.email && <p className="field-error">{errors.email}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="login-password" className="form-label">
                Password
              </label>
              <div className="input-wrapper">
                <Lock size={17} className="input-icon" />
                <input
                  id="login-password"
                  name="travelassist_user_password"
                  type={showPassword ? 'text' : 'password'}
                  className={`form-input with-toggle ${errors.password ? 'invalid' : ''}`}
                  placeholder="Enter your password"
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

            <div className="form-row-between" style={{ justifyContent: 'flex-end' }}>
              <Link to="/forgot-password" className="text-link">
                Forgot Password?
              </Link>
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%' }}
              disabled={submitting}
            >
              {submitting ? 'Signing In...' : 'Login'}
            </button>
          </form>

          <p className="auth-footer-link">
            New to TravelAssist?{' '}
            <Link to="/register" className="text-link">
              Create an account
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
