import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  Mail,
  Phone,
  ShieldCheck,
  User,
} from 'lucide-react';
import { registerUser } from '../services/authService';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const INDIAN_MOBILE_REGEX = /^(?:\+91|91|0)?[6-9]\d{9}$/;

export default function RegisterPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    fullName: '',
    email: '',
    mobileNumber: '',
    password: '',
    confirmPassword: '',
  });
  const [errors, setErrors] = useState({});
  const [serverError, setServerError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const handleChange = (field) => (e) => {
    setForm((prev) => ({ ...prev, [field]: e.target.value }));
    setErrors((prev) => ({ ...prev, [field]: '' }));
    setServerError('');
  };

  const validate = () => {
    const nextErrors = {};
    const name = form.fullName.trim();
    const email = form.email.trim();
    const mobile = form.mobileNumber.trim();
    const compactMobile = mobile.replace(/[\s\-()]/g, '');

    if (!name || name.length < 2) {
      nextErrors.fullName = 'Please enter your full name (at least 2 characters).';
    }
    if (!email) {
      nextErrors.email = 'Email address is required.';
    } else if (!EMAIL_REGEX.test(email)) {
      nextErrors.email = 'Please enter a valid email address.';
    }
    if (!mobile) {
      nextErrors.mobileNumber = 'Indian mobile number is required.';
    } else if (!INDIAN_MOBILE_REGEX.test(compactMobile)) {
      nextErrors.mobileNumber =
        'Enter a valid 10-digit Indian mobile number starting with 6–9 (e.g., 9876543210 or +91 9876543210).';
    }
    if (!form.password) {
      nextErrors.password = 'Password is required.';
    } else if (
      form.password.length < 8 ||
      !/[A-Za-z]/.test(form.password) ||
      !/\d/.test(form.password)
    ) {
      nextErrors.password =
        'Password must be at least 8 characters and include both letters and numbers.';
    }
    if (!form.confirmPassword) {
      nextErrors.confirmPassword = 'Please confirm your password.';
    } else if (form.password !== form.confirmPassword) {
      nextErrors.confirmPassword = 'Passwords do not match.';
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
      const normalizedEmail = form.email.trim().toLowerCase();
      await registerUser({
        full_name: form.fullName.trim(),
        email: normalizedEmail,
        mobile_number: form.mobileNumber.trim(),
        password: form.password,
        confirm_password: form.confirmPassword,
      });

      setSuccessMessage('Registration successful! Redirecting you to User Login...');
      setTimeout(() => {
        navigate('/login', {
          replace: true,
          state: {
            registeredEmail: normalizedEmail,
            successMessage: 'Your account has been created. Please sign in to continue.',
          },
        });
      }, 1400);
    } catch (err) {
      setServerError(err.message || 'Unable to complete registration.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-shell">
        <aside className="auth-aside">
          <div>
            <h2>Create Your TravelAssist Account</h2>
            <p>
              Register once to prepare your traveler profile for disruption alerts, multi-modal
              recovery assistance, and itinerary support.
            </p>
            <ul className="auth-aside-list">
              <li>
                <CheckCircle2 size={18} />
                <span>Encrypted password hashing with bcrypt</span>
              </li>
              <li>
                <CheckCircle2 size={18} />
                <span>Unified support across train, bus, and flight routes</span>
              </li>
              <li>
                <CheckCircle2 size={18} />
                <span>Secure JWT-based session protection</span>
              </li>
            </ul>
          </div>

          <div className="auth-aside-note">
            <div style={{ display: 'flex', alignItems: 'center', gap: '8px', fontWeight: 600 }}>
              <ShieldCheck size={16} />
              <span>Privacy First</span>
            </div>
            <p style={{ margin: '6px 0 0', fontSize: '0.82rem' }}>
              Your password is never stored in plain text and your contact information is reserved
              strictly for travel recovery services.
            </p>
          </div>
        </aside>

        <section className="auth-form-panel">
          <div className="auth-header">
            <h1>Traveler Registration</h1>
            <p>Enter your details below to create a new account.</p>
          </div>

          {serverError && (
            <div className="alert alert-error" role="alert">
              <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{serverError}</span>
            </div>
          )}

          {successMessage && (
            <div className="alert alert-success" role="status">
              <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{successMessage}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} noValidate>
            <div className="form-group">
              <label htmlFor="reg-full-name" className="form-label">
                Full Name
              </label>
              <div className="input-wrapper">
                <User size={17} className="input-icon" />
                <input
                  id="reg-full-name"
                  type="text"
                  className={`form-input ${errors.fullName ? 'invalid' : ''}`}
                  placeholder="Enter your full name"
                  value={form.fullName}
                  onChange={handleChange('fullName')}
                  autoComplete="name"
                  required
                />
              </div>
              {errors.fullName && <p className="field-error">{errors.fullName}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="reg-email" className="form-label">
                Email Address
              </label>
              <div className="input-wrapper">
                <Mail size={17} className="input-icon" />
                <input
                  id="reg-email"
                  type="email"
                  className={`form-input ${errors.email ? 'invalid' : ''}`}
                  placeholder="you@example.com"
                  value={form.email}
                  onChange={handleChange('email')}
                  autoComplete="email"
                  required
                />
              </div>
              {errors.email && <p className="field-error">{errors.email}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="reg-mobile" className="form-label">
                Mobile Number (India)
              </label>
              <div className="input-wrapper">
                <Phone size={17} className="input-icon" />
                <input
                  id="reg-mobile"
                  type="tel"
                  className={`form-input ${errors.mobileNumber ? 'invalid' : ''}`}
                  placeholder="+91 98765 43210"
                  value={form.mobileNumber}
                  onChange={handleChange('mobileNumber')}
                  autoComplete="tel"
                  required
                />
              </div>
              {errors.mobileNumber && <p className="field-error">{errors.mobileNumber}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="reg-password" className="form-label">
                Password
              </label>
              <div className="input-wrapper">
                <Lock size={17} className="input-icon" />
                <input
                  id="reg-password"
                  type={showPassword ? 'text' : 'password'}
                  className={`form-input with-toggle ${errors.password ? 'invalid' : ''}`}
                  placeholder="Minimum 8 chars with letters & numbers"
                  value={form.password}
                  onChange={handleChange('password')}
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

            <div className="form-group" style={{ marginBottom: '22px' }}>
              <label htmlFor="reg-confirm-password" className="form-label">
                Confirm Password
              </label>
              <div className="input-wrapper">
                <Lock size={17} className="input-icon" />
                <input
                  id="reg-confirm-password"
                  type={showConfirmPassword ? 'text' : 'password'}
                  className={`form-input with-toggle ${errors.confirmPassword ? 'invalid' : ''}`}
                  placeholder="Re-enter your password"
                  value={form.confirmPassword}
                  onChange={handleChange('confirmPassword')}
                  autoComplete="new-password"
                  required
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowConfirmPassword((prev) => !prev)}
                  aria-label={showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'}
                >
                  {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                </button>
              </div>
              {errors.confirmPassword && <p className="field-error">{errors.confirmPassword}</p>}
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: '100%' }}
              disabled={submitting || Boolean(successMessage)}
            >
              {submitting ? 'Creating Account...' : 'Register'}
            </button>
          </form>

          <p className="auth-footer-link">
            Already have an account?{' '}
            <Link to="/login" className="text-link">
              Sign in to User Login
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
