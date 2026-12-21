import React from 'react';
import { Bus, Plane, TrainFront } from 'lucide-react';
import {
  BusServiceIllustration,
  FlightServiceIllustration,
  TrainServiceIllustration,
} from '../assets/TravelIllustrations';

const SERVICES = [
  {
    title: 'Train Travel',
    icon: TrainFront,
    illustration: TrainServiceIllustration,
    description:
      'Recover from rail signal delays, line closures, or canceled express services by discovering alternate train corridors or nearby connecting stations.',
    tags: ['High-Speed Rail', 'Regional Lines', 'Station Transfers'],
  },
  {
    title: 'Bus Travel',
    icon: Bus,
    illustration: BusServiceIllustration,
    description:
      'Find dependable intercity coach alternatives when rail services stall or highways offer a direct, practical bypass to your destination.',
    tags: ['Intercity Coaches', 'Express Routes', 'Terminal Links'],
  },
  {
    title: 'Flight Travel',
    icon: Plane,
    illustration: FlightServiceIllustration,
    description:
      'Bridge long-distance disruptions or major weather backlogs with regional flight alternatives and coordinated airport ground connections.',
    tags: ['Regional Flights', 'Airport Shuttles', 'Same-Day Options'],
  },
];

export default function ServicesSection() {
  return (
    <section id="services" className="section-pad services-section">
      <div className="container">
        <div className="section-header">
          <span className="section-eyebrow">Transportation Services</span>
          <h2 className="section-title">Unified Coverage Across Intercity Modes</h2>
          <p className="section-subtitle">
            Whether you start by rail, road, or air, TravelAssist is structured to evaluate recovery
            paths across every major intercity transport option.
          </p>
        </div>

        <div className="services-grid">
          {SERVICES.map((service) => {
            const Icon = service.icon;
            const Illustration = service.illustration;
            return (
              <article key={service.title} className="service-card">
                <div className="service-visual">
                  <Illustration />
                </div>
                <div className="service-body">
                  <div className="service-title-row">
                    <span className="service-icon-pill" aria-hidden="true">
                      <Icon size={18} />
                    </span>
                    <h3>{service.title}</h3>
                  </div>
                  <p>{service.description}</p>
                  <div className="service-tags">
                    {service.tags.map((tag) => (
                      <span key={tag} className="service-tag">
                        {tag}
                      </span>
                    ))}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </section>
  );
}
