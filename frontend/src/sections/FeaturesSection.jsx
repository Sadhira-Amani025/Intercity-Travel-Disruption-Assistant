import React from 'react';
import {
  Bot,
  GitBranch,
  Layers,
  Radio,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import './FeaturesSection.css';

const FEATURES = [
  {
    icon: Bot,
    badge: 'Core Intelligence',
    theme: 'theme-purple',
    title: 'AI-Powered Travel Assistance',
    description:
      'Context-aware travel recovery guidance tailored to your departure city, destination, and disruption constraints.',
  },
  {
    icon: GitBranch,
    badge: 'Smart Routing',
    theme: 'theme-blue',
    title: 'Alternative Route Suggestions',
    description:
      'Clear fallback corridors and transfer options designed to bypass blocked lines or suspended regional services.',
  },
  {
    icon: ShieldAlert,
    badge: 'Disruption Care',
    theme: 'theme-teal',
    title: 'Delay & Cancellation Support',
    description:
      'Structured recovery workflows built specifically for sudden cancellations and prolonged departure delays.',
  },
  {
    icon: Layers,
    badge: 'Cross-Modal',
    theme: 'theme-indigo-teal',
    title: 'Multi-Transport Journey Planning',
    description:
      'Combine rail, intercity coach, and regional flight segments seamlessly when no single carrier covers the route.',
  },
  {
    icon: RefreshCw,
    badge: 'Connection Guard',
    theme: 'theme-navy',
    title: 'Missed Connection Recovery',
    description:
      'Re-sequence downstream legs quickly when an upstream delay causes you to miss an essential transfer.',
  },
  {
    icon: Radio,
    badge: 'Live Integration',
    theme: 'theme-sky-mint',
    title: 'Real-Time Travel Data Integration',
    description:
      'Connected architecture for live operator feeds, schedule telemetry, and automated disruption updates across routes.',
  },
];

export default function FeaturesSection() {
  return (
    <section id="features" className="ta-features-section">
      <div className="container">
        <div className="ta-features-header">
          <span className="ta-features-badge">KEY FEATURES</span>
          <h2 className="ta-features-title">
            Everything You Need for Smarter Travel Recovery
          </h2>
          <p className="ta-features-subtitle">
            Powerful travel intelligence to help you overcome disruptions, discover alternative
            routes and continue your journey confidently.
          </p>
        </div>

        <div className="ta-features-grid">
          {FEATURES.map((feature) => {
            const Icon = feature.icon;
            return (
              <article
                key={feature.title}
                className={`ta-feature-card ${feature.theme}`}
              >
                <div className="ta-feature-top">
                  <div className="ta-feature-icon" aria-hidden="true">
                    <Icon size={25} strokeWidth={2.1} />
                  </div>
                  <span className="ta-feature-cat">{feature.badge}</span>
                </div>
                <h3>{feature.title}</h3>
                <p>{feature.description}</p>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
