import React from 'react';
import { AlertTriangle, Ban, CheckCircle2, Clock, GitMerge } from 'lucide-react';

const DISRUPTION_TYPES = [
  {
    icon: Clock,
    title: 'Train or Bus Delays',
    description:
      'Stay ahead of cascading schedule setbacks with structured guidance when primary rail or coach departures run behind schedule.',
  },
  {
    icon: Ban,
    title: 'Journey Cancellations',
    description:
      'Quickly pivot to alternative carriers or neighboring transport hubs when an intercity service is canceled unexpectedly.',
  },
  {
    icon: GitMerge,
    title: 'Missed Connections',
    description:
      'Identify practical onward connections across rail, bus, and flight legs so one delayed segment does not strand your trip.',
  },
  {
    icon: AlertTriangle,
    title: 'Major Travel Disruptions',
    description:
      'Navigate weather shutdowns, route closures, and network-wide service interruptions with calm, organized recovery options.',
  },
];

export default function AboutSection() {
  return (
    <section id="about" className="section-pad about-section">
      <div className="container about-grid">
        <div className="about-copy">
          <span className="section-eyebrow">About Our Application</span>
          <h2>Built for Calm Decisions When Intercity Travel Breaks Down</h2>
          <p>
            <strong>Intercity Travel Disruption Assistant</strong> is an AI-powered travel recovery
            application created to help passengers discover alternative travel options whenever their
            planned journey faces unexpected interruptions.
          </p>
          <p>
            Instead of scrambling across separate operator schedules during stressful transit
            moments, travelers have a single reliable companion built to evaluate multi-mode
            alternatives across rail, bus, and air corridors.
          </p>
          <div className="about-pillars">
            <span className="about-pillar-item">
              <CheckCircle2 size={15} />
              Rail, Bus &amp; Air Alternatives
            </span>
            <span className="about-pillar-item">
              <CheckCircle2 size={15} />
              Connection Feasibility Reasoning
            </span>
            <span className="about-pillar-item">
              <CheckCircle2 size={15} />
              Direct Official Booking Links
            </span>
          </div>
        </div>

        <div className="disruption-grid">
          {DISRUPTION_TYPES.map((item) => {
            const Icon = item.icon;
            return (
              <article key={item.title} className="disruption-card">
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
