import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Lock,
  Mail,
  RefreshCw,
} from 'lucide-react';
import { resetPasswordWithOtp, sendForgotPasswordOtp } from '../services/authService';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ForgotPasswordPage() {
  const navigate = useNavigate();

  const [step, setStep] = useState('request'); // 'request' | 'verify'
  const [email, setEmail] = useState('');
  const [otp, setOtp] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

  const [expireMinutes, setExpireMinutes] = useState(10);
  const [submitting, setSubmitting] = useState(false);
  const [resending, setResending] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const normalizedEmail = email.trim().toLowerCase();

  const handleRequestOtp = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');

    if (!normalizedEmail || !EMAIL_REGEX.test(normalizedEmail)) {
      setError('Please enter a valid registered email address.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await sendForgotPasswordOtp(normalizedEmail);
      setExpireMinutes(res.expires_in_minutes || 10);
      setNotice(
        res.message ||
          `A 6-digit verification OTP has been sent to ${normalizedEmail} via SMTP email.`
      );
      setOtp('');
      setStep('verify');
    } catch (err) {
      setError(err.message || 'Unable to send OTP email. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleResendOtp = async () => {
    setError('');
    setNotice('');
    setResending(true);
    try {
      const res = await sendForgotPasswordOtp(normalizedEmail);
      setExpireMinutes(res.expires_in_minutes || 10);
      setNotice(
        res.message || `A fresh 6-digit OTP has been sent to ${normalizedEmail}.`
      );
    } catch (err) {
      setError(err.message || 'Unable to resend OTP email.');
    } finally {
      setResending(false);
    }
  };

  const handleVerifyAndReset = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');

    const cleanOtp = otp.trim();
    if (!/^\d{6}$/.test(cleanOtp)) {
      setError('Enter the 6-digit numeric OTP sent to your email.');
      return;
    }
    if (newPassword.length < 8 || !/[a-zA-Z]/.test(newPassword) || !/\d/.test(newPassword)) {
      setError('New password must be at least 8 characters and include both letters and numbers.');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirm password do not match.');
      return;
    }

    setSubmitting(true);
    try {
      const res = await resetPasswordWithOtp({
        email: normalizedEmail,
        otp: cleanOtp,
        newPassword,
        confirmPassword,
      });
      navigate('/login', {
        replace: true,
        state: {
          registeredEmail: normalizedEmail,
          successMessage:
            res.message || 'Password reset successfully. Sign in with your new password.',
        },
      });
    } catch (err) {
      setError(err.message || 'OTP verification failed. Please check the code and try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="auth-page">
      <div className="auth-shell compact">
        <section className="auth-form-panel">
          <div className="auth-header">
            <h1>{step === 'request' ? 'Forgot Password' : 'Verify OTP & Reset Password'}</h1>
            <p>
              {step === 'request'
                ? 'Enter your registered traveler email address to receive a 6-digit OTP via email.'
                : `Enter the 6-digit code sent to ${normalizedEmail} (expires in ${expireMinutes} mins) and set your new password.`}
            </p>
          </div>

          {error && (
            <div className="alert alert-error" role="alert">
              <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{error}</span>
            </div>
          )}

          {notice && (
            <div className="alert alert-success" role="status">
              <CheckCircle2 size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span>{notice}</span>
            </div>
          )}

          {step === 'request' ? (
            <form onSubmit={handleRequestOtp} autoComplete="off" noValidate>
              <div className="form-group" style={{ marginBottom: '20px' }}>
                <label htmlFor="reset-email" className="form-label">
                  Registered Email Address
                </label>
                <div className="input-wrapper">
                  <Mail size={17} className="input-icon" />
                  <input
                    id="reset-email"
                    name="travelassist_reset_email"
                    type="email"
                    className="form-input"
                    placeholder="you@example.com"
                    value={email}
                    onChange={(e) => {
                      setEmail(e.target.value);
                      setError('');
                    }}
                    autoComplete="off"
                    required
                  />
                </div>
              </div>

              <button
                type="submit"
                className="btn btn-primary"
                style={{ width: '100%' }}
                disabled={submitting}
              >
                {submitting ? 'Sending OTP...' : 'Send OTP to Email'}
              </button>
            </form>
          ) : (
            <form onSubmit={handleVerifyAndReset} autoComplete="off" noValidate>
              <div className="form-group">
                <label htmlFor="reset-otp" className="form-label">
                  6-Digit Email OTP
                </label>
                <div className="input-wrapper">
                  <KeyRound size={17} className="input-icon" />
                  <input
                    id="reset-otp"
                    name="travelassist_reset_otp"
                    type="text"
                    inputMode="numeric"
                    maxLength={6}
                    className="form-input"
                    placeholder="Enter 6-digit OTP"
                    value={otp}
                    onChange={(e) => {
                      setOtp(e.target.value.replace(/\D/g, '').slice(0, 6));
                      setError('');
                    }}
                    autoComplete="one-time-code"
                    required
                  />
                </div>
              </div>

              <div className="form-group">
                <label htmlFor="reset-new-password" className="form-label">
                  New Password
                </label>
                <div className="input-wrapper">
                  <Lock size={17} className="input-icon" />
                  <input
                    id="reset-new-password"
                    name="travelassist_new_password"
                    type={showNewPassword ? 'text' : 'password'}
                    className="form-input with-toggle"
                    placeholder="Min 8 chars, letters & numbers"
                    value={newPassword}
                    onChange={(e) => {
                      setNewPassword(e.target.value);
                      setError('');
                    }}
                    autoComplete="new-password"
                    required
                  />
                  <button
                    type="button"
                    className="password-toggle-btn"
                    onClick={() => setShowNewPassword((prev) => !prev)}
                    aria-label={showNewPassword ? 'Hide new password' : 'Show new password'}
                  >
                    {showNewPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>

              <div className="form-group" style={{ marginBottom: '20px' }}>
                <label htmlFor="reset-confirm-password" className="form-label">
                  Confirm New Password
                </label>
                <div className="input-wrapper">
                  <Lock size={17} className="input-icon" />
                  <input
                    id="reset-confirm-password"
                    name="travelassist_confirm_new_password"
                    type={showConfirmPassword ? 'text' : 'password'}
                    className="form-input with-toggle"
                    placeholder="Re-enter your new password"
                    value={confirmPassword}
                    onChange={(e) => {
                      setConfirmPassword(e.target.value);
                      setError('');
                    }}
                    autoComplete="new-password"
                    required
                  />
                  <button
                    type="button"
                    className="password-toggle-btn"
                    onClick={() => setShowConfirmPassword((prev) => !prev)}
                    aria-label={
                      showConfirmPassword ? 'Hide confirm password' : 'Show confirm password'
                    }
                  >
                    {showConfirmPassword ? <EyeOff size={18} /> : <Eye size={18} />}
                  </button>
                </div>
              </div>

              <button
                type="submit"
                className="btn btn-primary"
                style={{ width: '100%' }}
                disabled={submitting}
              >
                {submitting ? 'Verifying OTP & Updating...' : 'Verify OTP & Reset Password'}
              </button>

              <div
                style={{
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  marginTop: '14px',
                  gap: '12px',
                  flexWrap: 'wrap',
                }}
              >
                <button
                  type="button"
                  className="text-link"
                  style={{
                    background: 'none',
                    border: 'none',
                    padding: 0,
                    cursor: 'pointer',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '6px',
                  }}
                  onClick={handleResendOtp}
                  disabled={resending}
                >
                  <RefreshCw size={14} />
                  {resending ? 'Resending OTP...' : 'Resend OTP'}
                </button>

                <button
                  type="button"
                  className="text-link"
                  style={{ background: 'none', border: 'none', padding: 0, cursor: 'pointer' }}
                  onClick={() => {
                    setStep('request');
                    setOtp('');
                    setError('');
                    setNotice('');
                  }}
                >
                  Use Different Email
                </button>
              </div>
            </form>
          )}

          <p className="auth-footer-link">
            <Link
              to="/login"
              className="text-link"
              style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}
            >
              <ArrowLeft size={16} />
              Back to User Login
            </Link>
          </p>
        </section>
      </div>
    </main>
  );
}
