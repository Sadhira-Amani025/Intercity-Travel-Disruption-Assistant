import React from 'react';
import { Bookmark, Route, ShieldCheck } from 'lucide-react';

export default function DashboardOverviewSection({
  overview,
  savedRoutesCount,
  recoveredPlansCount,
}) {
  const stats = [
    {
      label: 'Total Trips',
      value: overview?.total_trips ?? 0,
      icon: Route,
    },
    {
      label: 'Saved Routes',
      value: savedRoutesCount ?? overview?.recovery_plans ?? 0,
      icon: Bookmark,
    },
    {
      label: 'Recovery Plans',
      value: recoveredPlansCount ?? overview?.recovery_plans ?? 0,
      icon: ShieldCheck,
    },
  ];

  return (
    <section aria-label="Dashboard Overview" className="overview-stats-grid">
      {stats.map((item) => {
        const Icon = item.icon;
        return (
          <article key={item.label} className="stat-card">
            <div className="icon-box" aria-hidden="true" style={{ marginBottom: 0 }}>
              <Icon size={22} />
            </div>
            <div>
              <div className="stat-card-value">{item.value}</div>
              <div className="stat-card-label">{item.label}</div>
            </div>
          </article>
        );
      })}
    </section>
  );
}
