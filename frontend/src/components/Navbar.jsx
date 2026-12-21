import React, { useEffect, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Compass, LayoutDashboard, LogOut, Menu, X } from 'lucide-react';
import { clearAuthSession, getAuthSession } from '../services/authService';

const SECTION_LINKS = [
  { label: 'Home', id: 'home' },
  { label: 'About', id: 'about' },
  { label: 'How It Works', id: 'how-it-works' },
  { label: 'Features', id: 'features' },
  { label: 'Contact', id: 'contact' },
];

const TRACKED_SECTION_IDS = ['home', 'about', 'how-it-works', 'features', 'services', 'contact'];

export default function Navbar() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [activeSection, setActiveSection] = useState('home');
  const location = useLocation();
  const navigate = useNavigate();
  const { token, role } = getAuthSession();

  useEffect(() => {
    const clearSectionHighlights = () => {
      TRACKED_SECTION_IDS.forEach((secId) => {
        document.getElementById(secId)?.classList.remove('section-in-view');
      });
    };

    if (location.pathname !== '/') {
      setActiveSection('');
      clearSectionHighlights();
      return undefined;
    }

    let rafId = null;

    const updateActiveOnScroll = () => {
      rafId = null;
      const doc = document.documentElement;
      const nearBottom = window.innerHeight + window.scrollY >= doc.scrollHeight - 48;

      let currentDomId = 'home';
      if (nearBottom) {
        currentDomId = 'contact';
      } else {
        const triggerOffset = 140;
        for (const secId of TRACKED_SECTION_IDS) {
          const el = document.getElementById(secId);
          if (!el) continue;
          const rect = el.getBoundingClientRect();
          if (rect.top <= triggerOffset) {
            currentDomId = secId;
          }
        }
      }

      TRACKED_SECTION_IDS.forEach((secId) => {
        const el = document.getElementById(secId);
        if (el) {
          el.classList.toggle('section-in-view', secId === currentDomId);
        }
      });

      const navId = currentDomId === 'services' ? 'features' : currentDomId;
      setActiveSection(navId);
    };

    const onScrollOrResize = () => {
      if (rafId !== null) return;
      rafId = window.requestAnimationFrame(updateActiveOnScroll);
    };

    // Run immediately (and after any hash navigation settles)
    updateActiveOnScroll();
    const timer = window.setTimeout(updateActiveOnScroll, 80);

    window.addEventListener('scroll', onScrollOrResize, { passive: true });
    window.addEventListener('resize', onScrollOrResize, { passive: true });

    return () => {
      window.clearTimeout(timer);
      if (rafId !== null) window.cancelAnimationFrame(rafId);
      window.removeEventListener('scroll', onScrollOrResize);
      window.removeEventListener('resize', onScrollOrResize);
    };
  }, [location.pathname, location.hash]);

  const handleSectionClick = (sectionId) => {
    setMobileOpen(false);
    if (location.pathname !== '/') {
      navigate(`/#${sectionId}`);
      setTimeout(() => {
        const el = document.getElementById(sectionId);
        if (el) el.scrollIntoView({ behavior: 'smooth' });
      }, 60);
      return;
    }

    const el = document.getElementById(sectionId);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth' });
    } else if (sectionId === 'home') {
      window.scrollTo({ top: 0, behavior: 'smooth' });
    }
  };

  const handleLogout = () => {
    clearAuthSession();
    setMobileOpen(false);
    navigate('/');
  };

  const dashboardPath = role === 'admin' ? '/admin/dashboard' : '/dashboard';

  return (
    <header className="navbar">
      <div className="container navbar-inner">
        <Link
          to="/"
          className="brand-link"
          onClick={() => {
            setMobileOpen(false);
            window.scrollTo({ top: 0, behavior: 'smooth' });
          }}
        >
          <span className="brand-badge" aria-hidden="true">
            <Compass size={20} />
          </span>
          <span>TravelAssist</span>
        </Link>

        <nav className="nav-desktop" aria-label="Main navigation">
          <div className="nav-links-group">
            {SECTION_LINKS.map((item) => {
              const isSectionActive = location.pathname === '/' && activeSection === item.id;
              return (
                <a
                  key={item.id}
                  href={`/#${item.id}`}
                  className={`nav-link ${isSectionActive ? 'active' : ''}`}
                  aria-current={isSectionActive ? 'true' : undefined}
                  onClick={(e) => {
                    e.preventDefault();
                    setActiveSection(item.id);
                    handleSectionClick(item.id);
                  }}
                >
                  {item.label}
                </a>
              );
            })}
          </div>

          <span className="nav-divider" aria-hidden="true" />

          <div className="nav-auth-group">
            {!token ? (
              <>
                <Link
                  to="/login"
                  className={`nav-link ${location.pathname === '/login' ? 'active' : ''}`}
                >
                  User Login
                </Link>
                <Link to="/register" className="btn btn-primary nav-btn-sm">
                  Register
                </Link>
              </>
            ) : (
              <>
                <Link to={dashboardPath} className="btn btn-secondary nav-btn-sm">
                  <LayoutDashboard size={15} />
                  Dashboard
                </Link>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="btn btn-secondary nav-btn-sm"
                  aria-label="Sign out"
                >
                  <LogOut size={15} />
                </button>
              </>
            )}
          </div>
        </nav>

        <button
          type="button"
          className="mobile-menu-toggle"
          aria-expanded={mobileOpen}
          aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
          onClick={() => setMobileOpen((prev) => !prev)}
        >
          {mobileOpen ? <X size={22} /> : <Menu size={22} />}
        </button>
      </div>

      <div className={`mobile-drawer ${mobileOpen ? 'open' : ''}`}>
        <div className="mobile-drawer-list">
          {SECTION_LINKS.map((item) => {
            const isSectionActive = location.pathname === '/' && activeSection === item.id;
            return (
              <a
                key={item.id}
                href={`/#${item.id}`}
                className={`nav-link ${isSectionActive ? 'active' : ''}`}
                aria-current={isSectionActive ? 'true' : undefined}
                onClick={(e) => {
                  e.preventDefault();
                  setActiveSection(item.id);
                  handleSectionClick(item.id);
                }}
              >
                {item.label}
              </a>
            );
          })}
        </div>

        <div className="mobile-drawer-actions">
          {!token ? (
            <>
              <Link
                to="/login"
                className="btn btn-secondary"
                onClick={() => setMobileOpen(false)}
              >
                User Login
              </Link>
              <Link
                to="/register"
                className="btn btn-primary"
                onClick={() => setMobileOpen(false)}
              >
                Register
              </Link>
            </>
          ) : (
            <>
              <Link
                to={dashboardPath}
                className="btn btn-secondary"
                onClick={() => setMobileOpen(false)}
              >
                <LayoutDashboard size={16} />
                Open Dashboard
              </Link>
              <button type="button" onClick={handleLogout} className="btn btn-secondary">
                <LogOut size={16} />
                Sign Out
              </button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}
