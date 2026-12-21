import React, { useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  Bus,
  Calendar,
  DollarSign,
  Pencil,
  Plane,
  PlusCircle,
  Route,
  Save,
  TrainFront,
  Trash2,
  Users,
  X,
} from 'lucide-react';
import { createTrip, deleteTrip, updateTrip } from '../../services/dashboardService';

const MODE_ICONS = {
  Train: TrainFront,
  Bus: Bus,
  Flight: Plane,
};

function statusClass(status) {
  switch (status) {
    case 'Disrupted':
      return 'status-disrupted';
    case 'Recovered':
    case 'Completed':
      return 'status-recovered';
    case 'Cancelled':
      return 'status-cancelled';
    default:
      return 'status-scheduled';
  }
}

function toDatetimeLocalValue(isoString) {
  if (!isoString) return '';
  const dt = new Date(isoString);
  if (Number.isNaN(dt.getTime())) return String(isoString).slice(0, 16);
  const pad = (n) => String(n).padStart(2, '0');
  return `${dt.getFullYear()}-${pad(dt.getMonth() + 1)}-${pad(dt.getDate())}T${pad(dt.getHours())}:${pad(dt.getMinutes())}`;
}

const INITIAL_FORM = {
  source: '',
  destination: '',
  travel_datetime: '',
  transport_type: 'Train',
  passenger_count: '1',
  budget: '',
  carrier_name: '',
  notes: '',
};

export default function MyTripsSection({ trips, onRefresh, onReportForTrip }) {
  const [form, setForm] = useState(INITIAL_FORM);
  const [editingTripId, setEditingTripId] = useState(null);
  const [editForm, setEditForm] = useState(INITIAL_FORM);
  const [submitting, setSubmitting] = useState(false);
  const [savingEdit, setSavingEdit] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const validateTripFields = (values) => {
    const src = values.source.trim();
    const dst = values.destination.trim();
    const pax = Number(values.passenger_count);
    const budget = Number(values.budget);

    if (src.length < 2 || dst.length < 2 || !values.travel_datetime) {
      return 'Source city, destination city, and travel date & time are required.';
    }
    if (src.toLowerCase() === dst.toLowerCase()) {
      return 'Source and destination cities must be different.';
    }
    if (!Number.isInteger(pax) || pax < 1 || pax > 20) {
      return 'Number of passengers must be a whole number between 1 and 20.';
    }
    if (values.budget === '' || Number.isNaN(budget) || budget < 0) {
      return 'Please enter a valid travel budget (0 or greater).';
    }
    return null;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');

    const validationError = validateTripFields(form);
    if (validationError) {
      setError(validationError);
      return;
    }

    setSubmitting(true);
    try {
      await createTrip({
        source: form.source.trim(),
        destination: form.destination.trim(),
        travel_datetime: form.travel_datetime,
        transport_type: form.transport_type,
        passenger_count: Number(form.passenger_count),
        budget: Number(form.budget),
        carrier_name: form.carrier_name.trim() || null,
        notes: form.notes.trim() || null,
      });
      setForm(INITIAL_FORM);
      setNotice('Journey added and saved to your account.');
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to create trip.');
    } finally {
      setSubmitting(false);
    }
  };

  const startEditing = (trip) => {
    setError('');
    setNotice('');
    setEditingTripId(trip.id);
    setEditForm({
      source: trip.source,
      destination: trip.destination,
      travel_datetime: toDatetimeLocalValue(trip.travel_datetime),
      transport_type: trip.transport_type,
      passenger_count: String(trip.passenger_count ?? 1),
      budget: String(trip.budget ?? 100),
      carrier_name: trip.carrier_name || '',
      notes: trip.notes || '',
    });
  };

  const handleSaveEdit = async (e, tripId) => {
    e.preventDefault();
    setError('');
    setNotice('');
    const validationError = validateTripFields(editForm);
    if (validationError) {
      setError(validationError);
      return;
    }
    setSavingEdit(true);
    try {
      await updateTrip(tripId, {
        source: editForm.source.trim(),
        destination: editForm.destination.trim(),
        travel_datetime: editForm.travel_datetime,
        transport_type: editForm.transport_type,
        passenger_count: Number(editForm.passenger_count),
        budget: Number(editForm.budget),
        carrier_name: editForm.carrier_name.trim() || null,
        notes: editForm.notes.trim() || null,
      });
      setEditingTripId(null);
      setNotice('Journey updated successfully.');
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to update trip.');
    } finally {
      setSavingEdit(false);
    }
  };

  const handleStatusChange = async (tripId, nextStatus) => {
    setError('');
    try {
      await updateTrip(tripId, { status: nextStatus });
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to update trip status.');
    }
  };

  const handleDelete = async (tripId) => {
    setError('');
    try {
      await deleteTrip(tripId);
      if (editingTripId === tripId) setEditingTripId(null);
      setNotice('Trip removed.');
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to delete trip.');
    }
  };

  return (
    <section className="dash-split-grid">
      <div className="dash-panel">
        <div className="dash-panel-header">
          <h2>
            <PlusCircle size={20} color="#1d6feb" />
            Add New Journey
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
            <span>{notice}</span>
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="dash-form-row-2">
            <div className="form-group">
              <label htmlFor="trip-source" className="form-label">
                Source City
              </label>
              <input
                id="trip-source"
                type="text"
                className="dash-input"
                placeholder="e.g., Tirupati"
                value={form.source}
                onChange={(e) => setForm((p) => ({ ...p, source: e.target.value }))}
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="trip-dest" className="form-label">
                Destination City
              </label>
              <input
                id="trip-dest"
                type="text"
                className="dash-input"
                placeholder="e.g., Vijayawada"
                value={form.destination}
                onChange={(e) => setForm((p) => ({ ...p, destination: e.target.value }))}
                required
              />
            </div>
          </div>

          <div className="dash-form-row-2">
            <div className="form-group">
              <label htmlFor="trip-datetime" className="form-label">
                Travel Date &amp; Time
              </label>
              <input
                id="trip-datetime"
                type="datetime-local"
                className="dash-input"
                value={form.travel_datetime}
                onChange={(e) => setForm((p) => ({ ...p, travel_datetime: e.target.value }))}
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="trip-mode" className="form-label">
                Transport Type
              </label>
              <select
                id="trip-mode"
                className="dash-select"
                value={form.transport_type}
                onChange={(e) => setForm((p) => ({ ...p, transport_type: e.target.value }))}
              >
                <option value="Train">Train</option>
                <option value="Bus">Bus</option>
                <option value="Flight">Flight</option>
              </select>
            </div>
          </div>

          <div className="dash-form-row-2">
            <div className="form-group">
              <label htmlFor="trip-passengers" className="form-label">
                Number of Passengers
              </label>
              <input
                id="trip-passengers"
                type="number"
                min="1"
                max="20"
                className="dash-input"
                value={form.passenger_count}
                onChange={(e) => setForm((p) => ({ ...p, passenger_count: e.target.value }))}
                required
              />
            </div>

            <div className="form-group">
              <label htmlFor="trip-budget" className="form-label">
                Travel Budget ($)
              </label>
              <input
                id="trip-budget"
                type="number"
                min="0"
                step="0.01"
                className="dash-input"
                placeholder="e.g., 150"
                value={form.budget}
                onChange={(e) => setForm((p) => ({ ...p, budget: e.target.value }))}
                required
              />
            </div>
          </div>

          <div className="form-group">
            <label htmlFor="trip-carrier" className="form-label">
              Carrier / Service Name or Number (Optional)
            </label>
            <input
              id="trip-carrier"
              type="text"
              className="dash-input"
              placeholder="e.g., Vande Bharat 20677 / APSRTC / IndiGo"
              value={form.carrier_name}
              onChange={(e) => setForm((p) => ({ ...p, carrier_name: e.target.value }))}
            />
          </div>

          <div className="form-group">
            <label htmlFor="trip-notes" className="form-label">
              Journey Notes (Optional)
            </label>
            <textarea
              id="trip-notes"
              rows={2}
              className="dash-textarea"
              placeholder="Connection details, booking reference notes, etc."
              value={form.notes}
              onChange={(e) => setForm((p) => ({ ...p, notes: e.target.value }))}
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting} style={{ width: '100%' }}>
            {submitting ? 'Saving Journey...' : 'Save Journey'}
          </button>
        </form>
      </div>

      <div className="dash-panel">
        <div className="dash-panel-header">
          <h2>
            <Route size={20} color="#1d6feb" />
            My Saved Trips ({trips.length})
          </h2>
        </div>

        {trips.length === 0 ? (
          <div className="empty-state">
            No trips added yet. Add your first intercity journey on the left to start tracking
            disruptions and recovery options.
          </div>
        ) : (
          <div className="dash-list">
            {trips.map((trip) => {
              const ModeIcon = MODE_ICONS[trip.transport_type] || Route;
              const isEditing = editingTripId === trip.id;

              return (
                <article key={trip.id} className="dash-item-card">
                  {isEditing ? (
                    <form onSubmit={(e) => handleSaveEdit(e, trip.id)}>
                      <div className="dash-form-row-2">
                        <div className="form-group">
                          <label className="form-label">Source City</label>
                          <input
                            type="text"
                            className="dash-input"
                            value={editForm.source}
                            onChange={(e) => setEditForm((p) => ({ ...p, source: e.target.value }))}
                            required
                          />
                        </div>
                        <div className="form-group">
                          <label className="form-label">Destination City</label>
                          <input
                            type="text"
                            className="dash-input"
                            value={editForm.destination}
                            onChange={(e) => setEditForm((p) => ({ ...p, destination: e.target.value }))}
                            required
                          />
                        </div>
                      </div>

                      <div className="dash-form-row-2">
                        <div className="form-group">
                          <label className="form-label">Travel Date &amp; Time</label>
                          <input
                            type="datetime-local"
                            className="dash-input"
                            value={editForm.travel_datetime}
                            onChange={(e) =>
                              setEditForm((p) => ({ ...p, travel_datetime: e.target.value }))
                            }
                            required
                          />
                        </div>
                        <div className="form-group">
                          <label className="form-label">Transport Type</label>
                          <select
                            className="dash-select"
                            value={editForm.transport_type}
                            onChange={(e) =>
                              setEditForm((p) => ({ ...p, transport_type: e.target.value }))
                            }
                          >
                            <option value="Train">Train</option>
                            <option value="Bus">Bus</option>
                            <option value="Flight">Flight</option>
                          </select>
                        </div>
                      </div>

                      <div className="dash-form-row-2">
                        <div className="form-group">
                          <label className="form-label">Passengers</label>
                          <input
                            type="number"
                            min="1"
                            max="20"
                            className="dash-input"
                            value={editForm.passenger_count}
                            onChange={(e) =>
                              setEditForm((p) => ({ ...p, passenger_count: e.target.value }))
                            }
                            required
                          />
                        </div>
                        <div className="form-group">
                          <label className="form-label">Budget ($)</label>
                          <input
                            type="number"
                            min="0"
                            step="0.01"
                            className="dash-input"
                            value={editForm.budget}
                            onChange={(e) => setEditForm((p) => ({ ...p, budget: e.target.value }))}
                            required
                          />
                        </div>
                      </div>

                      <div className="form-group">
                        <label className="form-label">Carrier / Service (Optional)</label>
                        <input
                          type="text"
                          className="dash-input"
                          value={editForm.carrier_name}
                          onChange={(e) =>
                            setEditForm((p) => ({ ...p, carrier_name: e.target.value }))
                          }
                        />
                      </div>

                      <div className="dash-item-actions">
                        <button type="submit" className="btn btn-primary btn-xs" disabled={savingEdit}>
                          <Save size={14} />
                          {savingEdit ? 'Saving...' : 'Save Changes'}
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          onClick={() => setEditingTripId(null)}
                        >
                          <X size={14} />
                          Cancel
                        </button>
                      </div>
                    </form>
                  ) : (
                    <>
                      <div className="dash-item-top">
                        <div className="dash-item-title">
                          <ModeIcon size={18} color="#1d6feb" />
                          <span>
                            {trip.source} &rarr; {trip.destination}
                          </span>
                        </div>
                        <span className={`status-pill ${statusClass(trip.status)}`}>{trip.status}</span>
                      </div>

                      <div className="dash-item-meta">
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}>
                          <Calendar size={14} />
                          {new Date(trip.travel_datetime).toLocaleString()}
                        </span>
                        <span>Mode: {trip.transport_type}</span>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <Users size={14} />
                          {trip.passenger_count ?? 1} pax
                        </span>
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px' }}>
                          <DollarSign size={14} />
                          Budget: ${Number(trip.budget ?? 100).toFixed(2)}
                        </span>
                        {trip.carrier_name && <span>Carrier: {trip.carrier_name}</span>}
                      </div>

                      {trip.notes && (
                        <p style={{ fontSize: '0.86rem', color: '#42546d', marginBottom: '8px' }}>
                          {trip.notes}
                        </p>
                      )}

                      <div className="dash-item-actions">
                        <button
                          type="button"
                          className="btn btn-primary btn-xs"
                          onClick={() => onReportForTrip(trip.id)}
                        >
                          <AlertTriangle size={14} />
                          Report Disruption
                        </button>

                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          onClick={() => startEditing(trip)}
                        >
                          <Pencil size={14} />
                          Edit
                        </button>

                        {trip.status !== 'Completed' && (
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            onClick={() => handleStatusChange(trip.id, 'Completed')}
                          >
                            Mark Completed
                          </button>
                        )}

                        <button
                          type="button"
                          className="btn btn-secondary btn-xs"
                          onClick={() => handleDelete(trip.id)}
                          aria-label={`Delete trip ${trip.source} to ${trip.destination}`}
                        >
                          <Trash2 size={14} />
                          Delete
                        </button>
                      </div>
                    </>
                  )}
                </article>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
