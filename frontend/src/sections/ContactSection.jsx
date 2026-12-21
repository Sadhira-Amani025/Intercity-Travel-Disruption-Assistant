import React from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, Compass, Mail, MapPin, Phone, ShieldCheck } from 'lucide-react';
import { getAuthSession } from '../services/authService';

export default function ContactSection() {
  const { token, role } = getAuthSession();
  const adminAccessTarget = token && role === 'admin' ? '/admin/dashboard' : '/admin/login';

  return (
    <section id="contact" className="contact-section">
      <div className="container">
        <div className="cta-panel">
          <div>
            <span
              className="section-eyebrow"
              style={{
                backgroundColor: 'rgba(43, 130, 246, 0.2)',
                color: '#cfe4ff',
              }}
            >
              Get Started Today
            </span>
            <h2>Ready for Smarter Intercity Travel Recovery?</h2>
            <p>
              Create your traveler account in seconds to access the TravelAssist platform, or sign
              in if you are already registered.
            </p>
            <div className="cta-buttons">
              <Link to="/register" className="btn btn-primary">
                Create Free Account
                <ArrowRight size={17} />
              </Link>
              <Link to="/login" className="btn btn-outline-light">
                User Login
              </Link>
            </div>
          </div>

          <div className="contact-info-card">
            <h3>Contact &amp; Support</h3>
            <div className="contact-item">
              <Mail size={18} />
              <div>
                <strong>Support Email</strong>
                <div>support@travelassist.io</div>
              </div>
            </div>
            <div className="contact-item">
              <Phone size={18} />
              <div>
                <strong>Traveler Assistance Desk</strong>
                <div>+1 (800) 555-0194 (Mon–Sun, 24/7 Info Line)</div>
              </div>
            </div>
            <div className="contact-item">
              <MapPin size={18} />
              <div>
                <strong>Operations Hub</strong>
                <div>420 Transit Plaza, Suite 300, Metro Center</div>
              </div>
            </div>
          </div>
        </div>

        <footer className="site-footer">
          <div className="footer-inner">
            <div className="footer-brand">
              <Compass size={18} />
              <span>Intercity Travel Disruption Assistant (TravelAssist)</span>
            </div>
            <div className="footer-links">
              <Link to="/login">User Login</Link>
              <Link to="/register">Register</Link>
              <Link
                to={adminAccessTarget}
                style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}
              >
                <ShieldCheck size={14} />
                Admin Access
              </Link>
            </div>
            <div>&copy; {new Date().getFullYear()} Intercity Travel Disruption Assistant. All rights reserved.</div>
          </div>
        </footer>
      </div>
    </section>
  );
}
