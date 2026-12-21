import React, { useEffect, useState } from 'react';
import { AlertCircle, AlertTriangle, CheckCircle2, Sparkles } from 'lucide-react';
import {
  analyzeDisruption,
  createDisruption,
  updateDisruptionStatus,
} from '../../services/dashboardService';

const DISRUPTION_TYPES = [
  'Major Delay',
  'Cancellation',
  'Route Change',
  'Missed Connection',
];

export default function ReportDisruptionSection({
  trips,
  disruptions,
  preselectedTripId,
  onRefresh,
  onAnalyzeDisruption,
  onAnalysisReady,
}) {
  const [tripId, setTripId] = useState(preselectedTripId ? String(preselectedTripId) : '');
  const [disruptionType, setDisruptionType] = useState('Major Delay');
  const [severity, setSeverity] = useState('Medium');
  const [delayMinutes, setDelayMinutes] = useState('');
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [latestSummary, setLatestSummary] = useState(null);

  useEffect(() => {
    if (preselectedTripId) {
      setTripId(String(preselectedTripId));
    } else if (!tripId && trips.length > 0) {
      setTripId(String(trips[0].id));
    }
  }, [preselectedTripId, trips, tripId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    setLatestSummary(null);

    if (!tripId) {
      setError('Please add and select a trip before reporting a disruption.');
      return;
    }

    setSubmitting(true);
    try {
      const created = await createDisruption({
        trip_id: Number(tripId),
        disruption_type: disruptionType,
        severity,
        delay_minutes: delayMinutes !== '' ? Number(delayMinutes) : null,
        description: description.trim(),
      });
      setDescription('');
      setDelayMinutes('');
      await onRefresh();

      if (created?.id) {
        onAnalyzeDisruption(created.id, false);
        try {
          const analysisResult = await analyzeDisruption(created.id);
          if (onAnalysisReady) onAnalysisReady(created.id, analysisResult);
          setLatestSummary({
            disruptionId: created.id,
            summary: analysisResult.analysis_summary,
            optionCount: analysisResult.options?.length || 0,
          });
          setNotice(
            `Disruption reported and analyzed: ${analysisResult.options?.length || 0} multi-modal recovery option(s) found.`
          );
        } catch {
          setNotice(
            'Disruption reported and saved. Click "Analyze with AI Assistant" to review recovery options.'
          );
        }
      }
    } catch (err) {
      setError(err.message || 'Unable to report disruption.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleStatus = async (disruption) => {
    setError('');
    const nextStatus = disruption.status === 'Active' ? 'Resolved' : 'Active';
    try {
      await updateDisruptionStatus(disruption.id, nextStatus);
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to update disruption status.');
    }
  };

  return (
    <section className="dash-split-grid">
      <div className="dash-panel">
        <div className="dash-panel-header">
          <h2>
            <AlertTriangle size={20} color="#1d6feb" />
            Report a Travel Disruption
          </h2>
        </div>

        {error && (
          <div className="alert alert-error" role="alert">
            <AlertCircle size={18} />
            <span>{error}</span>
          </div>
        )}
        {notice && (
          <div className="alert alert-success" role="status">
            <div style={{ flex: 1 }}>
              <div>{notice}</div>
              {latestSummary && (
                <div style={{ marginTop: '8px' }}>
                  <p style={{ fontSize: '0.84rem', marginBottom: '8px' }}>
                    {latestSummary.summary}
                  </p>
                  <button
                    type="button"
                    className="btn btn-primary btn-xs"
                    onClick={() => onAnalyzeDisruption(latestSummary.disruptionId, true)}
                  >
                    <Sparkles size={14} />
                    View Recovery Recommendations
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

        {trips.length === 0 ? (
          <div className="empty-state">
            You do not have any saved trips yet. Please add a journey in <strong>My Trips</strong>{' '}
            first so we can attach the disruption report to your itinerary.
          </div>
        ) : (
          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="dis-trip" className="form-label">
                Select Saved Journey
              </label>
              <select
                id="dis-trip"
                className="dash-select"
                value={tripId}
                onChange={(e) => setTripId(e.target.value)}
                required
              >
                {trips.map((trip) => (
                  <option key={trip.id} value={trip.id}>
                    {trip.source} &rarr; {trip.destination} ({trip.transport_type} &bull;{' '}
                    {new Date(trip.travel_datetime).toLocaleDateString()} &bull; {trip.passenger_count ?? 1} pax)
                  </option>
                ))}
              </select>
            </div>

            <div className="dash-form-row-2">
              <div className="form-group">
                <label htmlFor="dis-type" className="form-label">
                  Disruption Type
                </label>
                <select
                  id="dis-type"
                  className="dash-select"
                  value={disruptionType}
                  onChange={(e) => setDisruptionType(e.target.value)}
                >
                  {DISRUPTION_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
              </div>

              <div className="form-group">
                <label htmlFor="dis-severity" className="form-label">
                  Impact Severity
                </label>
                <select
                  id="dis-severity"
                  className="dash-select"
                  value={severity}
                  onChange={(e) => setSeverity(e.target.value)}
                >
                  <option value="Low">Low</option>
                  <option value="Medium">Medium</option>
                  <option value="High">High</option>
                </select>
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="dis-delay" className="form-label">
                Estimated Delay in Minutes (Optional)
              </label>
              <input
                id="dis-delay"
                type="number"
                min="0"
                max="2880"
                className="dash-input"
                placeholder="e.g., 60"
                value={delayMinutes}
                onChange={(e) => setDelayMinutes(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label htmlFor="dis-desc" className="form-label">
                Additional Description (Optional)
              </label>
              <textarea
                id="dis-desc"
                rows={3}
                className="dash-textarea"
                placeholder="Optional details (e.g., signal failure delayed departure, missed onward rail transfer)..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>

            <button type="submit" className="btn btn-primary" disabled={submitting} style={{ width: '100%' }}>
              {submitting ? 'Submitting & Analyzing...' : 'Submit Disruption Report'}
            </button>
          </form>
        )}
      </div>

      <div className="dash-panel">
        <div className="dash-panel-header">
          <h2>Reported Disruptions ({disruptions.length})</h2>
        </div>

        {disruptions.length === 0 ? (
          <div className="empty-state">No disruptions reported for your journeys yet.</div>
        ) : (
          <div className="dash-list">
            {disruptions.map((item) => (
              <article key={item.id} className="dash-item-card">
                <div className="dash-item-top">
                  <div className="dash-item-title">
                    <span>
                      {item.disruption_type}: {item.trip_source} &rarr; {item.trip_destination}
                    </span>
                  </div>
                  <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                    <span className={`status-pill status-${item.severity.toLowerCase()}`}>
                      {item.severity}
                    </span>
                    <span
                      className={`status-pill ${
                        item.status === 'Active' ? 'status-active' : 'status-resolved'
                      }`}
                    >
                      {item.status}
                    </span>
                  </div>
                </div>

                <div className="dash-item-meta">
                  <span>Original Mode: {item.trip_transport_type}</span>
                  <span>{item.trip_passenger_count ?? 1} pax</span>
                  <span>Budget: ${Number(item.trip_budget ?? 100).toFixed(2)}</span>
                  {item.delay_minutes !== null && item.delay_minutes !== undefined && (
                    <span>Delay: {item.delay_minutes} mins</span>
                  )}
                  <span>Reported: {new Date(item.created_at).toLocaleString()}</span>
                </div>

                {item.description && (
                  <p style={{ fontSize: '0.9rem', color: '#42546d', marginBottom: '10px' }}>
                    {item.description}
                  </p>
                )}

                <div className="dash-item-actions">
                  <button
                    type="button"
                    className="btn btn-primary btn-xs"
                    onClick={() => onAnalyzeDisruption(item.id, true)}
                  >
                    <Sparkles size={14} />
                    Analyze with AI Assistant
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-xs"
                    onClick={() => handleToggleStatus(item)}
                  >
                    <CheckCircle2 size={14} />
                    {item.status === 'Active' ? 'Mark Resolved' : 'Reopen'}
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
