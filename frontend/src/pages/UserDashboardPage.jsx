import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ClipboardCheck,
  History,
  LogOut,
  Search,
  Sparkles,
  UserCheck,
} from 'lucide-react';
import { clearAuthSession, fetchCurrentProfile } from '../services/authService';
import {
  fetchDashboardOverview,
  fetchDisruptions,
  fetchRecoveryPlans,
} from '../services/dashboardService';
import { fetchSearchHistory } from '../services/searchHistoryService';
import DashboardOverviewSection from '../components/dashboard/DashboardOverviewSection';
import TrainRecoverySection from '../components/dashboard/TrainRecoverySection';
import PreviousSearchesSection from '../components/dashboard/PreviousSearchesSection';
import AiRecoverySection from '../components/dashboard/AiRecoverySection';
import RecoveryPlansSection from '../components/dashboard/RecoveryPlansSection';
import ProfileSection from '../components/dashboard/ProfileSection';

export default function UserDashboardPage() {
  const navigate = useNavigate();
  const [profile, setProfile] = useState(null);
  const [overview, setOverview] = useState(null);
  const [disruptions, setDisruptions] = useState([]);
  const [plans, setPlans] = useState([]);
  const [searchHistory, setSearchHistory] = useState([]);

  const [activeTab, setActiveTab] = useState(null);
  const [aiExplainRequest, setAiExplainRequest] = useState(null);
  const [aiReturnTab, setAiReturnTab] = useState(null);
  const [searchesResetKey, setSearchesResetKey] = useState(0);

  const tabsRef = useRef(null);
  const tabsAnchorRef = useRef(null);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadDashboardData = useCallback(async () => {
    const [ovData, disData, plansData, historyData] = await Promise.all([
      fetchDashboardOverview(),
      fetchDisruptions(),
      fetchRecoveryPlans(),
      fetchSearchHistory().catch(() => []),
    ]);
    setOverview(ovData);
    setDisruptions(disData);
    setPlans(plansData);
    setSearchHistory(historyData);
  }, []);

  useEffect(() => {
    let active = true;
    fetchCurrentProfile()
      .then(async (data) => {
        if (!active) return;
        if (data.role !== 'user') {
          navigate('/admin/dashboard', { replace: true });
          return;
        }
        setProfile(data);
        await loadDashboardData();
      })
      .catch((err) => {
        if (!active) return;
        if (err.status === 401 || err.status === 403 || err.message?.includes('session')) {
          clearAuthSession();
          navigate('/login', { replace: true });
          return;
        }
        setError(err.message || 'Unable to load dashboard data.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [navigate, loadDashboardData]);

  const handleLogout = () => {
    clearAuthSession();
    navigate('/login', { replace: true });
  };

  const scrollToTabsView = useCallback(() => {
    window.requestAnimationFrame(() => {
      window.requestAnimationFrame(() => {
        const anchorEl = tabsAnchorRef.current || tabsRef.current;
        if (!anchorEl) return;
        const navHeight = document.querySelector('.navbar')?.offsetHeight || 72;
        const targetTop =
          anchorEl.getBoundingClientRect().top + window.scrollY - navHeight - 12;
        window.scrollTo({
          top: Math.max(0, targetTop),
          behavior: 'smooth',
        });
      });
    });
  }, []);

  const handleSelectTab = useCallback(
    (tabId) => {
      if (tabId === 'searches') {
        setSearchesResetKey((k) => k + 1);
        fetchSearchHistory().then(setSearchHistory).catch(() => {});
      }
      setActiveTab(tabId);
      scrollToTabsView();
    },
    [scrollToTabsView]
  );

  const handleAskAiAboutRoute = (route) => {
    setAiReturnTab(activeTab);
    setAiExplainRequest({ route, requestedAt: Date.now() });
    setActiveTab('assistant');
    scrollToTabsView();
  };

  if (loading) {
    return (
      <main className="dashboard-page">
        <div className="container">
          <div className="dash-card">Verifying your authenticated traveler session...</div>
        </div>
      </main>
    );
  }

  const activeSavedPlans = plans.filter((p) => p.status === 'Saved' || p.status === 'Applied');
  const highlightedPlansCount = plans.filter((p) => p.status === 'Applied').length;

  const tabs = [
    { id: 'recover', label: 'Find Alternative Routes', icon: Search },
    { id: 'searches', label: 'My Previous Searches', icon: History },
    { id: 'assistant', label: 'AI Recovery Assistant', icon: Sparkles },
    { id: 'plans', label: 'My Recovery Plans', icon: ClipboardCheck },
    { id: 'profile', label: 'Profile', icon: UserCheck },
  ];

  return (
    <main className="dashboard-page">
      <div className="container">
        {error && (
          <div className="alert alert-error" role="alert">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}

        <div className="dashboard-banner">
          <div>
            <span
              className="section-eyebrow"
              style={{ backgroundColor: 'rgba(43, 130, 246, 0.2)', color: '#cfe4ff' }}
            >
              Traveler Dashboard &bull; Active Recovery Workspace
            </span>
            <h1>Welcome, {profile?.full_name || 'Traveler'}</h1>
            <p>
              Manage your intercity journeys, report travel disruptions, compare multi-modal
              recovery plans, and keep your account details up to date.
            </p>
          </div>

          <button type="button" onClick={handleLogout} className="btn btn-outline-light">
            <LogOut size={17} />
            Sign Out
          </button>
        </div>

        {/* Section 1: Dashboard Overview */}
        <DashboardOverviewSection
          overview={overview}
          savedRoutesCount={activeSavedPlans.length}
          recoveredPlansCount={highlightedPlansCount}
        />

        {/* Non-sticky anchor for accurate scroll restoration when tabs are sticky */}
        <div ref={tabsAnchorRef} id="dashboard-tabs-anchor" aria-hidden="true" />

        {/* Workspace Navigation Tabs */}
        <nav
          ref={tabsRef}
          className="dashboard-tabs"
          aria-label="Traveler dashboard sections"
        >
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                className={`dashboard-tab-btn ${isActive ? 'active' : ''}`}
                onClick={() => handleSelectTab(tab.id)}
              >
                <Icon size={16} />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </nav>

        {/* Active Dashboard Section (keep Recover, Searches & Plans mounted so cards stay intact on Back navigation) */}
        <div
          style={
            activeTab
              ? {
                  minHeight:
                    activeTab === 'assistant'
                      ? 'calc(100vh - 236px)'
                      : 'calc(100vh - 200px)',
                }
              : undefined
          }
        >
          <div style={{ display: activeTab === 'recover' ? 'block' : 'none' }}>
            <TrainRecoverySection
              savedPlans={plans}
              onSearchSaved={loadDashboardData}
              onAskAi={handleAskAiAboutRoute}
            />
          </div>

          <div style={{ display: activeTab === 'searches' ? 'block' : 'none' }}>
            <PreviousSearchesSection
              searches={searchHistory}
              savedPlans={plans}
              resetToListKey={searchesResetKey}
              onRefresh={loadDashboardData}
              onAskAi={handleAskAiAboutRoute}
            />
          </div>

          {activeTab === 'assistant' && (
            <AiRecoverySection
              pendingRouteRequest={aiExplainRequest}
              onConsumePendingRoute={() => setAiExplainRequest(null)}
              returnTabLabel={
                aiReturnTab === 'recover'
                  ? 'Alternative Routes'
                  : aiReturnTab === 'searches'
                    ? 'Previous Searches'
                    : aiReturnTab === 'plans'
                      ? 'Recovery Plans'
                      : null
              }
              onBackToCards={
                aiReturnTab
                  ? () => {
                      const target = aiReturnTab;
                      setAiReturnTab(null);
                      setActiveTab(target);
                      window.requestAnimationFrame(() => {
                        window.requestAnimationFrame(() => {
                          if (target === 'recover') {
                            const resultsEl = document.getElementById('recovery-results-section');
                            if (resultsEl) {
                              const navHeight =
                                document.querySelector('.navbar')?.offsetHeight || 72;
                              const tabsHeight = tabsRef.current?.offsetHeight || 63;
                              const stickyBottom = navHeight + 12 + tabsHeight + 14;
                              const targetTop =
                                resultsEl.getBoundingClientRect().top +
                                window.scrollY -
                                stickyBottom;
                              window.scrollTo({
                                top: Math.max(0, targetTop),
                                behavior: 'smooth',
                              });
                              return;
                            }
                          }
                          scrollToTabsView();
                        });
                      });
                    }
                  : null
              }
              onClearReturn={() => setAiReturnTab(null)}
            />
          )}

          <div style={{ display: activeTab === 'plans' ? 'block' : 'none' }}>
            <RecoveryPlansSection
              plans={plans}
              onRefresh={loadDashboardData}
              onAskAi={handleAskAiAboutRoute}
            />
          </div>

          {activeTab === 'profile' && (
            <ProfileSection profile={profile} onProfileUpdated={setProfile} />
          )}
        </div>
      </div>
    </main>
  );
}
