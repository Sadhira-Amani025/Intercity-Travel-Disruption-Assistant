import React, { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Bookmark,
  CheckCircle2,
  Eye,
  LogOut,
  Route,
  Search,
  ShieldCheck,
  Trash2,
  X,
} from 'lucide-react';
import { clearAuthSession, fetchAdminOverview } from '../services/authService';
import {
  deleteAdminUser,
  fetchAdminMonitoring,
  fetchAdminUserDetail,
} from '../services/adminService';
import './AdminDashboardPage.css';

const AVATAR_COLORS = [
  'linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%)',
  'linear-gradient(135deg, #4f46e5 0%, #4338ca 100%)',
  'linear-gradient(135deg, #0d9488 0%, #0f766e 100%)',
  'linear-gradient(135deg, #0b1f3a 0%, #1e40af 100%)',
  'linear-gradient(135deg, #7c3aed 0%, #5b21b6 100%)',
];

function getInitials(name = '') {
  const parts = String(name).trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'U';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function formatJoinDate(iso) {
  if (!iso) return '—';
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return '—';
  return dt.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export default function AdminDashboardPage() {
  const navigate = useNavigate();
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [userQuery, setUserQuery] = useState('');

  const [selectedUserDetail, setSelectedUserDetail] = useState(null);
  const [loadingUserDetailId, setLoadingUserDetailId] = useState(null);

  const [confirmDeleteUserId, setConfirmDeleteUserId] = useState(null);
  const [deletingUserId, setDeletingUserId] = useState(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const loadUsers = useCallback(async () => {
    const [ovData, monData] = await Promise.all([
      fetchAdminOverview(),
      fetchAdminMonitoring(),
    ]);
    setOverview(ovData);
    setUsers(monData?.users || []);
  }, []);

  useEffect(() => {
    let active = true;
    loadUsers()
      .catch((err) => {
        if (!active) return;
        if (err.status === 401 || err.status === 403) {
          clearAuthSession();
          navigate('/admin/login', { replace: true });
          return;
        }
        setError(err.message || 'Unable to load user management data.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [navigate, loadUsers]);

  // Allow closing the Activities dialog with Escape key
  useEffect(() => {
    if (!selectedUserDetail) return undefined;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setSelectedUserDetail(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedUserDetail]);

  const handleLogout = () => {
    clearAuthSession();
    navigate('/admin/login', { replace: true });
  };

  const handleInspectUser = async (userId) => {
    setError('');
    setLoadingUserDetailId(userId);
    try {
      const detail = await fetchAdminUserDetail(userId);
      setSelectedUserDetail(detail);
    } catch (err) {
      setError(err.message || 'Unable to load user activities.');
    } finally {
      setLoadingUserDetailId(null);
    }
  };

  const handleDeleteUser = async (userId, userName) => {
    setError('');
    setNotice('');
    setDeletingUserId(userId);
    try {
      await deleteAdminUser(userId);
      if (selectedUserDetail?.user?.id === userId) setSelectedUserDetail(null);
      setConfirmDeleteUserId(null);
      setNotice(`Deleted user "${userName}".`);
      await loadUsers();
    } catch (err) {
      setError(err.message || 'Unable to delete user.');
    } finally {
      setDeletingUserId(null);
    }
  };

  if (loading) {
    return (
      <main className="dashboard-page">
        <div className="container">
          <div className="dash-card">Loading administrator dashboard...</div>
        </div>
      </main>
    );
  }

  const admin = overview?.admin;
  const filteredUsers = users.filter((u) => {
    const q = userQuery.trim().toLowerCase();
    if (!q) return true;
    return (
      u.full_name.toLowerCase().includes(q) ||
      u.email.toLowerCase().includes(q) ||
      (u.mobile_number || '').toLowerCase().includes(q)
    );
  });

  const detailTrips = (selectedUserDetail?.trips || []).map((t) => ({
    key: `trip-${t.id}`,
    route: `${t.source_city} → ${t.destination_city}`,
    date: t.travel_date,
    badge: t.transport_type,
    meta: `${t.passenger_count} passenger(s) • Budget ₹${Math.round(t.budget)}`,
  }));

  const detailSavedPlans = (selectedUserDetail?.recovery_plans || []).filter(
    (p) => p.status === 'Saved' || p.status === 'Applied'
  );
  const detailRecoveredPlans = (selectedUserDetail?.recovery_plans || []).filter(
    (p) => p.status === 'Applied' || p.status === 'Recovered'
  );

  return (
    <main className="dashboard-page">
      <div className="container">
        {error && (
          <div className="alert alert-error" role="alert" style={{ marginBottom: '16px' }}>
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div className="alert alert-success" role="status" style={{ marginBottom: '16px' }}>
            <CheckCircle2 size={18} />
            <span>{notice}</span>
          </div>
        )}

        <div className="admin-vertical-layout">
          <aside className="admin-sidebar" aria-label="Administrator Console">
            <div className="admin-sidebar-top">
              <span className="admin-sidebar-eyebrow">
                Admin Dashboard &bull; {admin?.username || 'Administrator'}
              </span>
              <h1>Administrator Console</h1>
              <p>Manage registered traveler accounts and user details across TravelAssist.</p>
            </div>

            <div className="admin-sidebar-footer">
              <button
                type="button"
                onClick={handleLogout}
                className="btn btn-outline-light admin-sidebar-signout"
              >
                <LogOut size={17} />
                Sign Out
              </button>
            </div>
          </aside>

          <section className="admin-um-panel" aria-label="User Management">
            <div className="admin-um-toolbar">
            <div className="admin-um-search-wrap">
              <Search size={16} className="admin-um-search-icon" />
              <input
                type="search"
                className="admin-um-search-input"
                placeholder="Search users by name or email..."
                value={userQuery}
                onChange={(e) => setUserQuery(e.target.value)}
                aria-label="Search users by name or email"
              />
            </div>
          </div>

          {filteredUsers.length === 0 ? (
                <p style={{ color: '#64748b', margin: '12px 0 0' }}>No matching users found.</p>
              ) : (
                <div className="admin-um-table-wrap">
                  <table className="admin-um-table">
                    <thead>
                      <tr>
                        <th>User</th>
                        <th>Last Join</th>
                        <th style={{ textAlign: 'right' }}>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredUsers.map((u, idx) => {
                        const isConfirming = confirmDeleteUserId === u.id;
                        const isDeleting = deletingUserId === u.id;
                        const isLoadingDetail = loadingUserDetailId === u.id;
                        const avatarBg = AVATAR_COLORS[idx % AVATAR_COLORS.length];

                        return (
                          <React.Fragment key={u.id}>
                            <tr>
                              <td>
                                <div className="admin-um-user-cell">
                                  <span
                                    className="admin-um-avatar"
                                    style={{ background: avatarBg }}
                                    aria-hidden="true"
                                  >
                                    {getInitials(u.full_name)}
                                  </span>
                                  <div>
                                    <div className="admin-um-user-name">{u.full_name}</div>
                                    <div className="admin-um-user-sub">
                                      {u.email}
                                      {u.mobile_number ? ` · ${u.mobile_number}` : ''}
                                    </div>
                                  </div>
                                </div>
                              </td>
                              <td>
                                <span className="admin-um-date">{formatJoinDate(u.created_at)}</span>
                              </td>
                              <td style={{ textAlign: 'right' }}>
                                <div className="admin-um-actions">
                                  <button
                                    type="button"
                                    className="admin-um-icon-btn danger"
                                    title="Delete user"
                                    aria-label={`Delete ${u.full_name}`}
                                    onClick={() =>
                                      setConfirmDeleteUserId(isConfirming ? null : u.id)
                                    }
                                    disabled={isDeleting}
                                  >
                                    <Trash2 size={15} />
                                  </button>
                                  <button
                                    type="button"
                                    className="admin-um-activity-btn"
                                    onClick={() => handleInspectUser(u.id)}
                                    disabled={isLoadingDetail || isDeleting}
                                  >
                                    <Eye size={14} />
                                    <span>{isLoadingDetail ? 'Loading...' : 'View Activities'}</span>
                                  </button>
                                </div>
                              </td>
                            </tr>

                            {isConfirming && (
                              <tr>
                                <td colSpan={3} style={{ background: '#fef2f2', padding: '12px 16px' }}>
                                  <div
                                    style={{
                                      display: 'flex',
                                      justifyContent: 'space-between',
                                      alignItems: 'center',
                                      gap: '10px',
                                      flexWrap: 'wrap',
                                    }}
                                  >
                                    <span style={{ color: '#991b1b', fontWeight: 600, fontSize: '0.85rem' }}>
                                      Delete {u.full_name} ({u.email}) and all associated records?
                                    </span>
                                    <div style={{ display: 'flex', gap: '8px' }}>
                                      <button
                                        type="button"
                                        className="btn btn-primary btn-xs"
                                        style={{ backgroundColor: '#b42318', borderColor: '#b42318' }}
                                        disabled={isDeleting}
                                        onClick={() => handleDeleteUser(u.id, u.full_name)}
                                      >
                                        {isDeleting ? 'Deleting...' : 'Confirm Delete'}
                                      </button>
                                      <button
                                        type="button"
                                        className="btn btn-secondary btn-xs"
                                        disabled={isDeleting}
                                        onClick={() => setConfirmDeleteUserId(null)}
                                      >
                                        Cancel
                                      </button>
                                    </div>
                                  </div>
                                </td>
                              </tr>
                            )}
                          </React.Fragment>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
          </section>
        </div>

        {/* User Activities Dialog Box */}
        {selectedUserDetail && (
          <div
            className="admin-modal-backdrop"
            role="dialog"
            aria-modal="true"
            aria-labelledby="admin-activities-dialog-title"
            onClick={(e) => {
              if (e.target === e.currentTarget) {
                setSelectedUserDetail(null);
              }
            }}
          >
            <div className="admin-modal-dialog">
              <div className="admin-modal-header">
                <div>
                  <h3 id="admin-activities-dialog-title">
                    {selectedUserDetail.user.full_name} &mdash; User Activities
                  </h3>
                  <p>
                    {selectedUserDetail.user.email} &bull; {selectedUserDetail.user.mobile_number} &bull; Joined{' '}
                    {formatJoinDate(selectedUserDetail.user.created_at)}
                  </p>
                </div>
                <button
                  type="button"
                  className="admin-modal-close"
                  onClick={() => setSelectedUserDetail(null)}
                  aria-label="Close activities dialog"
                >
                  <X size={18} />
                </button>
              </div>

              <div className="admin-modal-body">
                <div className="overview-stats-grid" style={{ marginBottom: '4px' }}>
                  <article className="stat-card">
                    <div className="icon-box" aria-hidden="true" style={{ marginBottom: 0 }}>
                      <Route size={22} />
                    </div>
                    <div>
                      <div className="stat-card-value">{detailTrips.length}</div>
                      <div className="stat-card-label">Total Trips</div>
                    </div>
                  </article>

                  <article className="stat-card">
                    <div className="icon-box" aria-hidden="true" style={{ marginBottom: 0 }}>
                      <Bookmark size={22} />
                    </div>
                    <div>
                      <div className="stat-card-value">{detailSavedPlans.length}</div>
                      <div className="stat-card-label">Saved Plans</div>
                    </div>
                  </article>

                  <article className="stat-card">
                    <div className="icon-box" aria-hidden="true" style={{ marginBottom: 0 }}>
                      <ShieldCheck size={22} />
                    </div>
                    <div>
                      <div className="stat-card-value">{detailRecoveredPlans.length}</div>
                      <div className="stat-card-label">Recovered Plans</div>
                    </div>
                  </article>
                </div>

                <div className="admin-modal-section">
                  <h4>
                    <Route size={16} color="#1d6feb" />
                    Trips ({detailTrips.length})
                  </h4>
                  {detailTrips.length === 0 ? (
                    <p style={{ color: '#64748b', fontSize: '0.85rem', margin: 0 }}>
                      No trips found for this user.
                    </p>
                  ) : (
                    <div className="dash-list">
                      {detailTrips.map((item) => (
                        <article key={item.key} className="dash-item-card">
                          <div className="dash-item-top">
                            <div className="dash-item-title">{item.route}</div>
                            <span className="status-pill status-medium">{item.badge}</span>
                          </div>
                          <div className="dash-item-meta">
                            <span>Date: {item.date}</span>
                            <span>{item.meta}</span>
                          </div>
                        </article>
                      ))}
                    </div>
                  )}
                </div>

                <div className="admin-modal-section">
                  <h4>
                    <Bookmark size={16} color="#1d6feb" />
                    Saved Plans ({detailSavedPlans.length})
                  </h4>
                  {detailSavedPlans.length === 0 ? (
                    <p style={{ color: '#64748b', fontSize: '0.85rem', margin: 0 }}>
                      No saved plans found for this user.
                    </p>
                  ) : (
                    <div className="dash-list">
                      {detailSavedPlans.map((p) => {
                        const isRecovered = p.status === 'Applied' || p.status === 'Recovered';
                        return (
                          <article key={p.id} className="dash-item-card">
                            <div className="dash-item-top">
                              <div className="dash-item-title">
                                {p.recommended_mode}: {p.source} &rarr; {p.destination}
                              </div>
                              <span
                                className={`status-pill ${
                                  isRecovered ? 'status-resolved' : 'status-sample'
                                }`}
                              >
                                {isRecovered ? 'Recovered' : 'Saved'}
                              </span>
                            </div>
                            <div className="dash-item-meta">
                              <span>{p.operator_name}</span>
                              <span>Est. &#8377;{Math.round(p.estimated_cost)}</span>
                              <span>{p.duration_minutes}m</span>
                            </div>
                          </article>
                        );
                      })}
                    </div>
                  )}
                </div>

                <div className="admin-modal-section">
                  <h4>
                    <ShieldCheck size={16} color="#047857" />
                    Recovered Plans ({detailRecoveredPlans.length})
                  </h4>
                  {detailRecoveredPlans.length === 0 ? (
                    <p style={{ color: '#64748b', fontSize: '0.85rem', margin: 0 }}>
                      No recovered plans marked by this user yet.
                    </p>
                  ) : (
                    <div className="dash-list">
                      {detailRecoveredPlans.map((p) => (
                        <article key={p.id} className="dash-item-card">
                          <div className="dash-item-top">
                            <div className="dash-item-title">
                              {p.recommended_mode}: {p.source} &rarr; {p.destination}
                            </div>
                            <span className="status-pill status-resolved">Recovered</span>
                          </div>
                          <div className="dash-item-meta">
                            <span>{p.operator_name}</span>
                            <span>Est. &#8377;{Math.round(p.estimated_cost)}</span>
                            <span>{p.duration_minutes}m</span>
                          </div>
                        </article>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </main>
  );
}
