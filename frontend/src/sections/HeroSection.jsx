import React from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ArrowRight, Bus, Compass, Plane, TrainFront } from 'lucide-react';
import { HeroNetworkIllustration } from '../assets/TravelIllustrations';
import { getAuthSession } from '../services/authService';

export default function HeroSection() {
  const navigate = useNavigate();
  const { token, role } = getAuthSession();
  const getStartedTarget = token
    ? role === 'admin'
      ? '/admin/dashboard'
      : '/dashboard'
    : '/register';

  const handleGetStarted = (e) => {
    const session = getAuthSession();
    if (session.token) {
      e.preventDefault();
      navigate(session.role === 'admin' ? '/admin/dashboard' : '/dashboard');
    }
  };

  const scrollToFeatures = () => {
    const el = document.getElementById('features');
    if (el) el.scrollIntoView({ behavior: 'smooth' });
  };

  return (
    <section id="home" className="hero-section">
      <div className="hero-bg-pattern" aria-hidden="true" />
      <div className="container hero-grid">
        <div>
          <div className="hero-app-pill">
            <Compass size={16} />
            <span>Intercity Travel Disruption Assistant</span>
          </div>

          <h1 className="hero-title">
            Your Journey. Our Recovery. Smarter Travel Solutions.
          </h1>

          <p className="hero-description">
            An intelligent intercity recovery platform designed to help travelers navigate train
            delays, bus cancellations, and missed connections with fast, structured multi-modal
            alternatives.
          </p>

          <div className="hero-actions">
            <Link to={getStartedTarget} onClick={handleGetStarted} className="btn btn-primary">
              Get Started
              <ArrowRight size={17} />
            </Link>
            <button type="button" onClick={scrollToFeatures} className="btn btn-outline-light">
              Explore Features
            </button>
          </div>

          <div className="hero-modes-strip" aria-label="Supported travel modes">
            <span className="hero-mode-chip">
              <TrainFront size={16} />
              Rail Recovery
            </span>
            <span className="hero-mode-chip">
              <Bus size={16} />
              Coach &amp; Bus
            </span>
            <span className="hero-mode-chip">
              <Plane size={16} />
              Regional Flights
            </span>
          </div>
        </div>

        <div className="hero-visual-card">
          <div className="hero-visual-header">
            <span className="hero-visual-label">Multi-Modal Disruption Recovery View</span>
          </div>

          <div className="hero-svg-frame">
            <HeroNetworkIllustration />
          </div>

          <div className="hero-mini-stats">
            <div className="hero-mini-stat">
              <span>Rail Network</span>
              <strong>Train Routes</strong>
            </div>
            <div className="hero-mini-stat">
              <span>Intercity Coach</span>
              <strong>Bus Options</strong>
            </div>
            <div className="hero-mini-stat">
              <span>Air Corridors</span>
              <strong>Flight Links</strong>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
