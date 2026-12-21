import React from 'react';
import { useNavigate } from 'react-router-dom';
import { ClipboardList, MessageSquareWarning, Sparkles } from 'lucide-react';

const STEPS = [
  {
    step: '01',
    icon: ClipboardList,
    title: 'Enter Your Journey Details',
    description:
      'Provide your origin, destination, scheduled departure window, and original transport mode to establish your itinerary context.',
  },
  {
    step: '02',
    icon: MessageSquareWarning,
    title: 'Report Your Travel Disruption',
    description:
      'Select the disruption affecting your trip—such as a service delay, full cancellation, or missed transfer connection.',
  },
  {
    step: '03',
    icon: Sparkles,
    title: 'AI Agent Searches Alternatives',
    description:
      'Our upcoming AI recovery agent evaluates alternative train, bus, and flight routes to recommend practical ways forward.',
  },
];

export default function HowItWorksSection() {
  const navigate = useNavigate();

  const handleCardClick = () => {
    navigate('/login');
  };

  return (
    <section id="how-it-works" className="section-pad how-section">
      <div className="container">
        <div className="section-header">
          <span className="section-eyebrow">How It Works</span>
          <h2 className="section-title">Three Clear Steps from Disruption to Recovery</h2>
          <p className="section-subtitle">
            Designed to keep intercity recovery straightforward and stress-free when schedules
            change unexpectedly.
          </p>
        </div>

        <div className="steps-grid">
          {STEPS.map((item) => {
            const Icon = item.icon;
            return (
              <article
                key={item.step}
                className="step-card"
                role="button"
                tabIndex={0}
                onClick={handleCardClick}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    handleCardClick();
                  }
                }}
                aria-label={`${item.title} — Go to User Login`}
              >
                <span className="step-number">{item.step}</span>
                <div className="icon-box" aria-hidden="true">
                  <Icon size={22} />
                </div>
                <h3>{item.title}</h3>
                <p>{item.description}</p>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
