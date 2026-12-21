import React from 'react';
import { Bell, Info } from 'lucide-react';

export default function DisruptionAlertsSection({ alerts }) {
  return (
    <section className="dash-panel">
      <div className="dash-panel-header">
        <h2>
          <Bell size={20} color="#1d6feb" />
          Disruption Alerts &amp; Status Updates ({alerts.length})
        </h2>
      </div>

      <div className="alert alert-info" role="note">
        <Info size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
        <span>
          Active disruption alerts from your reported trips and affected schedules in the{' '}
          <strong>Sample Transport Dataset</strong> (delays, cancellations, route changes, and
          service suspensions) are shown below. Live carrier feeds are not connected yet.
        </span>
      </div>

      {alerts.length === 0 ? (
        <div className="empty-state">No alerts available right now.</div>
      ) : (
        <div className="dash-list">
          {alerts.map((alert) => (
            <article key={alert.id} className="dash-item-card">
              <div className="dash-item-top">
                <div className="dash-item-title">
                  <span>{alert.title}</span>
                </div>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  <span className={`status-pill status-${alert.severity.toLowerCase()}`}>
                    {alert.severity}
                  </span>
                  <span
                    className={`status-pill ${
                      alert.is_sample_data ? 'status-sample' : 'status-active'
                    }`}
                  >
                    {alert.source_label}
                  </span>
                </div>
              </div>

              <div className="dash-item-meta">
                <span>Mode: {alert.transport_type}</span>
                <span>Corridor: {alert.corridor}</span>
                <span>Updated: {new Date(alert.created_at).toLocaleString()}</span>
              </div>

              <p style={{ fontSize: '0.9rem', color: '#42546d' }}>{alert.message}</p>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
