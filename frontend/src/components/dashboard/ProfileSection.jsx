import React, { useEffect, useState } from 'react';
import { AlertCircle, CheckCircle2, Pencil, Save, UserCheck, X } from 'lucide-react';
import { updateUserProfile } from '../../services/authService';

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function ProfileSection({ profile, onProfileUpdated }) {
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState({
    full_name: profile?.full_name || '',
    email: profile?.email || '',
    mobile_number: profile?.mobile_number || '',
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');

  useEffect(() => {
    setForm({
      full_name: profile?.full_name || '',
      email: profile?.email || '',
      mobile_number: profile?.mobile_number || '',
    });
  }, [profile]);

  const handleSave = async (e) => {
    e.preventDefault();
    setError('');
    setSuccess('');

    const fullName = form.full_name.trim();
    const email = form.email.trim().toLowerCase();
    const mobile = form.mobile_number.trim();
    const compactMobile = mobile.replace(/[\s\-()]/g, '');

    if (fullName.length < 2) {
      setError('Full name must be at least 2 characters.');
      return;
    }
    if (!EMAIL_REGEX.test(email)) {
      setError('Please enter a valid email address.');
      return;
    }
    if (!/^(?:\+91|91|0)?[6-9]\d{9}$/.test(compactMobile)) {
      setError('Please enter a valid 10-digit Indian mobile number starting with 6-9 (e.g. 9876543210 or +91 9876543210).');
      return;
    }

    setSaving(true);
    try {
      const updated = await updateUserProfile({
        full_name: fullName,
        email,
        mobile_number: mobile,
      });
      onProfileUpdated(updated);
      setEditing(false);
      setSuccess('Your account details have been updated.');
    } catch (err) {
      setError(err.message || 'Unable to update profile.');
    } finally {
      setSaving(false);
    }
  };

  if (!profile) return null;

  return (
    <section className="profile-summary-card">
      <div className="dash-panel-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <UserCheck size={20} color="#1d6feb" />
          <h2 style={{ fontSize: '1.2rem' }}>Authenticated Account Details</h2>
        </div>

        {!editing ? (
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={() => {
              setEditing(true);
              setError('');
              setSuccess('');
            }}
          >
            <Pencil size={14} />
            Edit Profile
          </button>
        ) : (
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={() => {
              setEditing(false);
              setError('');
              setForm({
                full_name: profile.full_name,
                email: profile.email,
                mobile_number: profile.mobile_number,
              });
            }}
          >
            <X size={14} />
            Cancel
          </button>
        )}
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {success && (
        <div className="alert alert-success" role="status">
          <CheckCircle2 size={18} />
          <span>{success}</span>
        </div>
      )}

      {!editing ? (
        <div className="profile-details-grid">
          <div className="profile-detail-item">
            <span>Full Name</span>
            <strong>{profile.full_name}</strong>
          </div>
          <div className="profile-detail-item">
            <span>Email Address</span>
            <strong>{profile.email}</strong>
          </div>
          <div className="profile-detail-item">
            <span>Mobile Number</span>
            <strong>{profile.mobile_number}</strong>
          </div>
          <div className="profile-detail-item">
            <span>Account Role</span>
            <strong style={{ textTransform: 'capitalize' }}>{profile.role}</strong>
          </div>
          <div className="profile-detail-item">
            <span>Registered On</span>
            <strong>{new Date(profile.created_at).toLocaleDateString()}</strong>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSave}>
          <div className="profile-details-grid" style={{ marginBottom: '18px' }}>
            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="prof-name" className="form-label">
                Full Name
              </label>
              <input
                id="prof-name"
                type="text"
                className="dash-input"
                value={form.full_name}
                onChange={(e) => setForm((p) => ({ ...p, full_name: e.target.value }))}
                required
              />
            </div>

            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="prof-email" className="form-label">
                Email Address
              </label>
              <input
                id="prof-email"
                type="email"
                className="dash-input"
                value={form.email}
                onChange={(e) => setForm((p) => ({ ...p, email: e.target.value }))}
                required
              />
            </div>

            <div className="form-group" style={{ marginBottom: 0 }}>
              <label htmlFor="prof-mobile" className="form-label">
                Mobile Number
              </label>
              <input
                id="prof-mobile"
                type="tel"
                className="dash-input"
                value={form.mobile_number}
                onChange={(e) => setForm((p) => ({ ...p, mobile_number: e.target.value }))}
                required
              />
            </div>
          </div>

          <button type="submit" className="btn btn-primary" disabled={saving}>
            <Save size={16} />
            {saving ? 'Saving Changes...' : 'Save Account Details'}
          </button>
        </form>
      )}
    </section>
  );
}
