import React, { useCallback, useMemo, useRef, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Bus,
  Calendar,
  CheckCircle2,
  Clock,
  Edit3,
  Filter,
  Loader2,
  MapPin,
  Plane,
  RotateCcw,
  Search,
  Sparkles,
  Star,
  TrainFront,
} from 'lucide-react';
import { submitJourneyRecovery } from '../../services/journeyRecoveryService';
import { deleteRecoveryPlan, saveQuickRecoveryRoute } from '../../services/dashboardService';
import { formatSystemDateTime } from '../../utils/dateFormat';
import AlternativeRouteCard from './AlternativeRouteCard';

const MODE_OPTIONS = [
  { id: 'Train', label: 'Train', icon: TrainFront },
  { id: 'Bus', label: 'Bus', icon: Bus },
  { id: 'Flight', label: 'Flight', icon: Plane },
];

function formatDuration(minutes) {
  const hrs = Math.floor(minutes / 60);
  const mins = minutes % 60;
  return hrs > 0 ? `${hrs}h ${mins}m` : `${mins}m`;
}

function defaultTodayDate() {
  const d = new Date();
  const yyyy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, '0');
  const dd = String(d.getDate()).padStart(2, '0');
  return `${yyyy}-${mm}-${dd}`;
}

const INITIAL_FORM = {
  train_number: '',
  train_name: '',
  from_station: '',
  to_station: '',
  journey_date: defaultTodayDate(),
  scheduled_departure: '00:00',
  expected_departure: '00:00',
  current_status: 'Delayed',
  selected_modes: [],
  max_budget: '',
  preferred_departure_time: '',
  max_duration_hours: '',
  use_web_search: true,
};

export default function TrainRecoverySection({
  savedPlans = [],
  onSearchSaved,
  onAskAi,
}) {
  const [form, setForm] = useState(INITIAL_FORM);
  const [searching, setSearching] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [result, setResult] = useState(null);

  const [sortBy, setSortBy] = useState('recommended');
  const [modeFilter, setModeFilter] = useState('ALL');
  const [routeTypeFilter, setRouteTypeFilter] = useState('ALL');
  const [maxDurationFilter, setMaxDurationFilter] = useState('ANY');
  const [savedRouteIds, setSavedRouteIds] = useState({});
  const [savingRouteId, setSavingRouteId] = useState(null);

  const formRef = useRef(null);
  const resultsRef = useRef(null);

  const toggleMode = (mode) => {
    setForm((prev) => {
      const exists = prev.selected_modes.includes(mode);
      const nextModes = exists
        ? prev.selected_modes.filter((m) => m !== mode)
        : [...prev.selected_modes, mode];
      return { ...prev, selected_modes: nextModes };
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');

    if (!form.from_station.trim() || !form.to_station.trim()) {
      setError('Source Station and Destination Station are required.');
      return;
    }
    if (form.from_station.trim().toLowerCase() === form.to_station.trim().toLowerCase()) {
      setError('Source Station and Destination Station must be different.');
      return;
    }
    if (!form.journey_date || !form.scheduled_departure) {
      setError('Journey Date and Scheduled Departure Time are required.');
      return;
    }
    if (form.journey_date < defaultTodayDate()) {
      setError('Journey Date cannot be in the past.');
      return;
    }
    if (form.current_status === 'Delayed' && !form.expected_departure) {
      setError('Expected Departure Time is required when the train status is Delayed.');
      return;
    }
    if (form.selected_modes.length === 0) {
      setError('Please select at least one preferred transport mode (Train, Bus, or Flight).');
      return;
    }

    const maxDurationMinutes =
      form.max_duration_hours !== '' && Number(form.max_duration_hours) > 0
        ? Math.round(Number(form.max_duration_hours) * 60)
        : null;

    setSearching(true);
    try {
      const response = await submitJourneyRecovery({
        train_number: form.train_number.trim() || null,
        train_name: form.train_name.trim() || null,
        from_station: form.from_station.trim(),
        to_station: form.to_station.trim(),
        journey_date: form.journey_date,
        scheduled_departure: form.scheduled_departure,
        expected_departure:
          form.current_status === 'Delayed' ? form.expected_departure || null : null,
        current_status: form.current_status,
        selected_modes: form.selected_modes,
        max_budget: form.max_budget !== '' ? Number(form.max_budget) : null,
        preferred_departure_time: form.preferred_departure_time || null,
        max_duration_minutes: maxDurationMinutes,
        use_web_search: form.use_web_search,
      });
      setResult(response);
      setSortBy('recommended');
      setModeFilter('ALL');
      setRouteTypeFilter('ALL');
      setMaxDurationFilter('ANY');
      setSavedRouteIds({});
      if (response.saved_search_id) {
        setNotice(
          `${response.routes?.length ?? 0} alternative route(s) saved to My Previous Searches.`
        );
      }
      if (onSearchSaved) {
        await onSearchSaved();
      }
      setTimeout(() => {
        resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }, 60);
    } catch (err) {
      setError(err.message || 'Unable to search alternative routes.');
    } finally {
      setSearching(false);
    }
  };

  const handleSearchAgain = () => {
    setError('');
    setNotice('');
    formRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const handleResetFilters = () => {
    setSortBy('recommended');
    setModeFilter('ALL');
    setRouteTypeFilter('ALL');
    setMaxDurationFilter('ANY');
  };

  const findSavedPlanId = useCallback(
    (route) => {
      const localId = savedRouteIds[route.route_id];
      if (localId && localId !== true) return localId;
      const src = (route.departure_location || result?.disruption?.from_station || '').trim().toLowerCase();
      const dst = (route.destination_location || result?.disruption?.to_station || '').trim().toLowerCase();
      const op = (route.service_name_or_number || '').trim().slice(0, 160).toLowerCase();
      const comb = (route.transport_mode || '').trim().slice(0, 80).toLowerCase();
      const dep = (route.departure_datetime || '').trim().slice(0, 60).toLowerCase();
      const match = savedPlans.find(
        (p) =>
          (p.source || '').trim().toLowerCase() === src &&
          (p.destination || '').trim().toLowerCase() === dst &&
          (p.operator_name || '').trim().toLowerCase() === op &&
          (p.transport_combination || p.recommended_mode || '').trim().toLowerCase() === comb &&
          (!dep || (p.departure_time || '').trim().toLowerCase() === dep)
      );
      return match?.id || null;
    },
    [savedRouteIds, savedPlans, result]
  );

  const handleSaveRoute = async (route) => {
    if (!result) return;
    setError('');
    setSavingRouteId(route.route_id);
    try {
      const existingPlanId = findSavedPlanId(route);
      if (existingPlanId) {
        await deleteRecoveryPlan(existingPlanId);
        setSavedRouteIds((prev) => {
          const next = { ...prev };
          delete next[route.route_id];
          return next;
        });
        setNotice(`Removed "${route.service_name_or_number}" from My Recovery Plans.`);
      } else {
        const primaryMode = route.transport_modes_used?.[0] || 'Train';
        const saved = await saveQuickRecoveryRoute({
          source: (route.departure_location || result.disruption.from_station).slice(0, 120),
          destination: (route.destination_location || result.disruption.to_station).slice(0, 120),
          journey_date: result.disruption.journey_date,
          scheduled_departure: result.original_journey?.scheduled_departure || '08:00',
          recommended_mode: primaryMode,
          transport_combination: (route.transport_mode || primaryMode).slice(0, 80),
          operator_name: (route.service_name_or_number || primaryMode).slice(0, 160),
          route_summary: `${route.departure_location} -> ${route.destination_location}`.slice(0, 300),
          departure_time: (route.departure_datetime || 'Check Schedule').slice(0, 60),
          arrival_time: (route.arrival_datetime || 'Check Website').slice(0, 60),
          duration_minutes: Math.max(1, Number(route.total_duration_minutes || 60)),
          estimated_cost: Number(route.estimated_fare || 0),
          transfer_locations: (route.transfer_details || 'Direct (No transfer)').slice(0, 240),
          connection_waiting_minutes: Number(route.connection_wait_minutes || 0),
          ranking_category: (route.ranking_badges?.[0] || route.route_category || '').slice(0, 60) || null,
          availability_status: (route.availability_status || 'Check Website').slice(0, 180),
          booking_links: route.booking_links || [],
          legs: route.segments || [],
          feasibility_score: Math.min(100, Math.max(50, Math.round(Number(route.rank_score || 80)))),
          ai_rationale: (route.ai_explanation || 'Saved from Smart Journey Recovery Results.').slice(0, 600),
          data_source_label: (route.data_source || 'Live Web Search').slice(0, 160),
        });
        setSavedRouteIds((prev) => ({ ...prev, [route.route_id]: saved.id }));
        setNotice(`Saved "${route.service_name_or_number}" to My Recovery Plans.`);
      }
      if (onSearchSaved) {
        await onSearchSaved();
      }
    } catch (err) {
      setError(err.message || 'Unable to update saved recovery route.');
    } finally {
      setSavingRouteId(null);
    }
  };

  const sortAndFilter = useCallback(
    (routesList) => {
      if (!routesList) return [];
      let list = [...routesList];
      if (modeFilter !== 'ALL') {
        list = list.filter((r) => r.transport_modes_used?.includes(modeFilter));
      }
      if (maxDurationFilter !== 'ANY') {
        const limitMins = Number(maxDurationFilter);
        list = list.filter(
          (r) => r.total_duration_minutes > 0 && r.total_duration_minutes <= limitMins
        );
      }
      list.sort((a, b) => {
        if (sortBy === 'fare') {
          const af = a.estimated_fare > 0 ? a.estimated_fare : 999999;
          const bf = b.estimated_fare > 0 ? b.estimated_fare : 999999;
          return af - bf || a.total_duration_minutes - b.total_duration_minutes;
        }
        if (sortBy === 'duration') {
          const ad = a.total_duration_minutes > 0 ? a.total_duration_minutes : 999999;
          const bd = b.total_duration_minutes > 0 ? b.total_duration_minutes : 999999;
          return ad - bd;
        }
        if (sortBy === 'departure') {
          return a.departure_datetime.localeCompare(b.departure_datetime);
        }
        if (sortBy === 'transfers') {
          return (
            a.transfers_count - b.transfers_count ||
            a.total_duration_minutes - b.total_duration_minutes
          );
        }
        return a.rank_position - b.rank_position;
      });
      return list;
    },
    [modeFilter, maxDurationFilter, sortBy]
  );

  const directRoutes = useMemo(() => {
    if (routeTypeFilter === 'Connecting') return [];
    return sortAndFilter(
      result?.direct_routes?.length
        ? result.direct_routes
        : result?.routes?.filter((r) => r.route_category === 'Direct')
    );
  }, [result, routeTypeFilter, sortAndFilter]);

  const connectingAndMultiRoutes = useMemo(() => {
    if (routeTypeFilter === 'Direct') return [];
    const combined = [
      ...(result?.connecting_routes?.length
        ? result.connecting_routes
        : result?.routes?.filter((r) => r.route_category === 'Connecting') || []),
      ...(result?.multimodal_routes?.length
        ? result.multimodal_routes
        : result?.routes?.filter((r) => r.route_category === 'Multi-Modal') || []),
    ];
    return sortAndFilter(combined);
  }, [result, routeTypeFilter, sortAndFilter]);

  const totalVisible = directRoutes.length + connectingAndMultiRoutes.length;

  const renderRouteCard = (route, idx) => (
    <AlternativeRouteCard
      key={route.route_id}
      route={route}
      index={idx}
      checkedAt={result?.created_at}
      onSaveRoute={handleSaveRoute}
      onAskAi={onAskAi}
      isSaved={Boolean(findSavedPlanId(route))}
      isSaving={savingRouteId === route.route_id}
    />
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
      <section ref={formRef}>
        {/* Booked Details Form */}
        <div className="dash-panel">
          <div className="dash-panel-header">
            <h2>
              <TrainFront size={20} color="#1d6feb" />
              Booked Details &amp; Transport Preferences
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
              <CheckCircle2 size={18} />
              <span>{notice}</span>
            </div>
          )}

          <form onSubmit={handleSubmit}>
            <div className="recovery-subsection-title">1. Booked Details</div>

            <div className="dash-form-row-2">
              <div className="form-group">
                <label htmlFor="rec-from" className="form-label">
                  Source Station
                </label>
                <input
                  id="rec-from"
                  type="text"
                  className="dash-input"
                  placeholder="e.g., Tirupati"
                  value={form.from_station}
                  onChange={(e) => setForm((p) => ({ ...p, from_station: e.target.value }))}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="rec-to" className="form-label">
                  Destination Station
                </label>
                <input
                  id="rec-to"
                  type="text"
                  className="dash-input"
                  placeholder="e.g., Vijayawada"
                  value={form.to_station}
                  onChange={(e) => setForm((p) => ({ ...p, to_station: e.target.value }))}
                  required
                />
              </div>
            </div>

            <div className="dash-form-row-2">
              <div className="form-group">
                <label htmlFor="rec-date" className="form-label">
                  Journey Date
                </label>
                <input
                  id="rec-date"
                  type="date"
                  min={defaultTodayDate()}
                  className="dash-input"
                  value={form.journey_date}
                  onChange={(e) => setForm((p) => ({ ...p, journey_date: e.target.value }))}
                  required
                />
              </div>

              <div className="form-group">
                <label htmlFor="rec-status" className="form-label">
                  Current Status
                </label>
                <select
                  id="rec-status"
                  className="dash-select"
                  value={form.current_status}
                  onChange={(e) => setForm((p) => ({ ...p, current_status: e.target.value }))}
                >
                  <option value="Delayed">Delayed</option>
                  <option value="Cancelled">Cancelled</option>
                  <option value="Missed Connection">Missed Connection</option>
                </select>
              </div>
            </div>

            <div className="dash-form-row-2">
              <div className="form-group">
                <label htmlFor="rec-dep-time" className="form-label">
                  Scheduled Departure Time
                </label>
                <input
                  id="rec-dep-time"
                  type="time"
                  className="dash-input"
                  value={form.scheduled_departure}
                  onChange={(e) => setForm((p) => ({ ...p, scheduled_departure: e.target.value }))}
                  required
                />
              </div>

              {form.current_status === 'Delayed' && (
                <div className="form-group">
                  <label htmlFor="rec-exp-dep" className="form-label">
                    Expected Departure Time (Delayed)
                  </label>
                  <input
                    id="rec-exp-dep"
                    type="time"
                    className="dash-input"
                    value={form.expected_departure}
                    onChange={(e) =>
                      setForm((p) => ({ ...p, expected_departure: e.target.value }))
                    }
                    required
                  />
                </div>
              )}
            </div>

            <div className="recovery-subsection-title">2. Preferred Alternative Transport Modes</div>
            <p style={{ fontSize: '0.82rem', color: '#42546d', marginBottom: '10px' }}>
              Only routes using the mode(s) selected below will be searched and displayed.
            </p>

            <div
              className="mode-checkbox-grid"
              role="group"
              aria-label="Preferred alternative transport modes"
            >
              {MODE_OPTIONS.map(({ id, label, icon: Icon }) => {
                const checked = form.selected_modes.includes(id);
                return (
                  <label key={id} className={`mode-checkbox-pill ${checked ? 'checked' : ''}`}>
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleMode(id)}
                    />
                    <Icon size={16} />
                    <span>{label}</span>
                  </label>
                );
              })}
            </div>

            <div className="recovery-subsection-title">3. Optional Filters</div>
            <div className="dash-form-row-3">
              <div className="form-group">
                <label htmlFor="rec-budget" className="form-label">
                  Max Budget (₹)
                </label>
                <input
                  id="rec-budget"
                  type="number"
                  min="0"
                  step="1"
                  className="dash-input"
                  placeholder="Optional"
                  value={form.max_budget}
                  onChange={(e) => setForm((p) => ({ ...p, max_budget: e.target.value }))}
                />
              </div>

              <div className="form-group">
                <label htmlFor="rec-pref-dep" className="form-label">
                  Preferred Departure
                </label>
                <input
                  id="rec-pref-dep"
                  type="time"
                  className="dash-input"
                  value={form.preferred_departure_time}
                  onChange={(e) =>
                    setForm((p) => ({ ...p, preferred_departure_time: e.target.value }))
                  }
                />
              </div>

              <div className="form-group">
                <label htmlFor="rec-max-dur" className="form-label">
                  Max Duration (Hours)
                </label>
                <input
                  id="rec-max-dur"
                  type="number"
                  min="0.1"
                  max="48"
                  step="0.5"
                  className="dash-input"
                  placeholder="Optional"
                  value={form.max_duration_hours}
                  onChange={(e) =>
                    setForm((p) => ({ ...p, max_duration_hours: e.target.value }))
                  }
                />
              </div>
            </div>

            <div className="form-group" style={{ marginBottom: '12px' }}>
              <label className="checkbox-label" style={{ fontSize: '0.88rem', fontWeight: 600 }}>
                <input
                  type="checkbox"
                  checked={form.use_web_search}
                  onChange={(e) =>
                    setForm((p) => ({ ...p, use_web_search: e.target.checked }))
                  }
                />
                <span>
                  Search Live Indian Web Results Only (Train, Bus &amp; Flight via Web Search — No Dummy Data)
                </span>
              </label>
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              disabled={searching}
              style={{ width: '100%', padding: '13px 20px', fontSize: '1rem', marginTop: '6px' }}
            >
              {searching ? (
                <>
                  <Loader2 size={18} className="spin-icon" />
                  Searching Alternative Routes...
                </>
              ) : (
                <>
                  <Search size={18} />
                  Find Alternative Routes
                </>
              )}
            </button>
          </form>
        </div>
      </section>

      {/* Loading Indicator */}
      {searching && (
        <section className="dash-panel" aria-live="polite">
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px', color: '#0b1f3a' }}>
            <Loader2 size={22} className="spin-icon" color="#1d6feb" />
            <div>
              <strong>Searching for alternative routes...</strong>
              <p style={{ fontSize: '0.88rem', color: '#42546d' }}>
                Analyzing your train disruption, searching {form.selected_modes.join(', ')} direct
                and connecting options, and ranking all feasible routes.
              </p>
            </div>
          </div>
        </section>
      )}

      {/* Smart Journey Recovery Results Dashboard */}
      {!searching && result && (
        <section
          ref={resultsRef}
          id="recovery-results-section"
          className="smart-results-shell"
          aria-label="Smart Journey Recovery Results"
        >
          {/* 2. Journey Summary Header */}
          <div className="recovery-hero-banner">
            <div className="recovery-hero-left">
              <div className="recovery-hero-check">
                <CheckCircle2 size={20} />
              </div>
              <div>
                <h2>Smart Journey Recovery Results</h2>
                <p>Here are the best alternative options for your disrupted journey.</p>
              </div>
            </div>

            <div className="recovery-hero-right">
              <span className="recovery-search-time">
                <Clock size={15} color="#1d6feb" />
                Search Time:{' '}
                {formatSystemDateTime(result.created_at) || formatSystemDateTime(new Date())}
              </span>
              <button type="button" className="btn btn-secondary btn-xs" onClick={handleSearchAgain}>
                <Edit3 size={14} />
                Edit Journey
              </button>
            </div>
          </div>

          {/* Journey Summary Bar */}
          <div className="recovery-summary-strip">
            <div className="recovery-summary-route">
              <div className="recovery-summary-item">
                <MapPin size={18} color="#1d6feb" />
                <div>
                  <span>From</span>
                  <strong>{result.disruption.from_station}</strong>
                </div>
              </div>
              <ArrowRight size={16} color="#64748b" />
              <div className="recovery-summary-item">
                <MapPin size={18} color="#dc2626" />
                <div>
                  <span>To</span>
                  <strong>{result.disruption.to_station}</strong>
                </div>
              </div>
            </div>

            <div className="recovery-summary-item">
              <Calendar size={17} color="#1d6feb" />
              <div>
                <span>Journey Date</span>
                <strong>{result.disruption.journey_date}</strong>
              </div>
            </div>

            {result.disruption.train_number &&
              result.disruption.train_number !== 'Not Specified' && (
                <div className="recovery-summary-item">
                  <TrainFront size={17} color="#0b1f3a" />
                  <div>
                    <span>Train No.</span>
                    <strong>{result.disruption.train_number}</strong>
                  </div>
                </div>
              )}

            <div
              className={`recovery-summary-item ${
                result.disruption.is_cancelled
                  ? 'status-cancelled'
                  : result.disruption.is_disrupted
                    ? 'status-disrupted'
                    : 'status-normal'
              }`}
            >
              <AlertTriangle
                size={17}
                color={result.disruption.is_disrupted ? '#b42318' : '#15803d'}
              />
              <div>
                <span>Disruption Status</span>
                <strong>
                  {result.disruption.detected_status}
                  {result.disruption.delay_minutes > 0
                    ? ` (+${result.disruption.delay_minutes}m)`
                    : ''}
                </strong>
              </div>
            </div>
          </div>

          {/* 3. Structured Two-Column Responsive Layout */}
          <div className="recovery-2col-layout">
            {/* LEFT COLUMN – Filters */}
            <aside className="recovery-side-panel" aria-label="Filters">
              <div className="recovery-side-heading">
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '7px' }}>
                  <Filter size={16} color="#1d6feb" />
                  Filters
                </span>
              </div>

              <div className="recovery-filter-group">
                <span className="recovery-filter-label">Sort By</span>
                <div className="sort-pill-list">
                  {[
                    { id: 'recommended', label: 'AI Recommended', icon: Star },
                    { id: 'fare', label: 'Cheapest', icon: Sparkles },
                    { id: 'duration', label: 'Fastest', icon: Clock },
                    { id: 'departure', label: 'Earliest Departure', icon: Clock },
                    { id: 'transfers', label: 'Fewest Transfers', icon: TrainFront },
                  ].map((opt) => {
                    const Icon = opt.icon;
                    return (
                      <button
                        key={opt.id}
                        type="button"
                        className={`sort-pill-btn ${sortBy === opt.id ? 'active' : ''}`}
                        onClick={() => setSortBy(opt.id)}
                      >
                        <Icon size={14} />
                        {opt.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="recovery-filter-group">
                <span className="recovery-filter-label">Transport Type</span>
                <div className="filter-radio-list">
                  <label className="filter-radio-item">
                    <input
                      type="radio"
                      name="transport-filter"
                      checked={modeFilter === 'ALL'}
                      onChange={() => setModeFilter('ALL')}
                    />
                    <span>All Transport</span>
                  </label>
                  {result.searched_modes.map((m) => (
                    <label key={m} className="filter-radio-item">
                      <input
                        type="radio"
                        name="transport-filter"
                        checked={modeFilter === m}
                        onChange={() => setModeFilter(m)}
                      />
                      <span>{m}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="recovery-filter-group">
                <span className="recovery-filter-label">Route Type</span>
                <div className="filter-radio-list">
                  {[
                    { id: 'ALL', label: 'All Routes' },
                    { id: 'Direct', label: 'Direct Routes' },
                    { id: 'Connecting', label: 'Connecting Routes' },
                  ].map((rt) => (
                    <label key={rt.id} className="filter-radio-item">
                      <input
                        type="radio"
                        name="route-type-filter"
                        checked={routeTypeFilter === rt.id}
                        onChange={() => setRouteTypeFilter(rt.id)}
                      />
                      <span>{rt.label}</span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="recovery-filter-group">
                <label htmlFor="filter-max-dur" className="recovery-filter-label">
                  Max Duration
                </label>
                <select
                  id="filter-max-dur"
                  className="dash-select"
                  value={maxDurationFilter}
                  onChange={(e) => setMaxDurationFilter(e.target.value)}
                >
                  <option value="ANY">Any</option>
                  <option value="180">Under 3 Hours</option>
                  <option value="360">Under 6 Hours</option>
                  <option value="600">Under 10 Hours</option>
                  <option value="840">Under 14 Hours</option>
                </select>
              </div>

              <button
                type="button"
                className="btn btn-secondary btn-xs"
                style={{ width: '100%' }}
                onClick={handleResetFilters}
              >
                <RotateCcw size={13} />
                Reset Filters
              </button>
            </aside>

            {/* CENTER COLUMN – Available Alternative Routes */}
            <div className="recovery-center-panel">
              <div className="recovery-center-header">
                <h3>
                  <Sparkles size={18} color="#1d6feb" />
                  Available Options ({totalVisible})
                </h3>
              </div>

              {totalVisible === 0 ? (
                <div className="empty-state">
                  <p style={{ fontWeight: 700, color: '#0b1f3a', marginBottom: '6px' }}>
                    No feasible alternative routes match your selection
                  </p>
                  <p style={{ marginBottom: '12px' }}>
                    {result.no_results_suggestion ||
                      'Try resetting filters or retrying your live recovery search.'}
                  </p>
                  <div style={{ display: 'flex', gap: '8px', justifyContent: 'center', flexWrap: 'wrap' }}>
                    <button
                      type="button"
                      className="btn btn-primary btn-xs"
                      onClick={handleSubmit}
                    >
                      <RotateCcw size={13} />
                      Retry Search
                    </button>
                    {result.routes.length > 0 && (
                      <button
                        type="button"
                        className="btn btn-secondary btn-xs"
                        onClick={handleResetFilters}
                      >
                        Reset Filters
                      </button>
                    )}
                  </div>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
                  {directRoutes.length > 0 && (
                    <div>
                      <div className="recovery-group-bar direct">
                        <CheckCircle2 size={16} />
                        Direct Routes ({directRoutes.length})
                      </div>
                      <div className="route-results-grid">
                        {directRoutes.map(renderRouteCard)}
                      </div>
                    </div>
                  )}

                  {connectingAndMultiRoutes.length > 0 && (
                    <div>
                      <div className="recovery-group-bar connecting">
                        <TrainFront size={16} />
                        Connecting &amp; Multi-Modal Routes ({connectingAndMultiRoutes.length})
                      </div>
                      <div className="route-results-grid">
                        {connectingAndMultiRoutes.map(renderRouteCard)}
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          </div>
        </section>
      )}
    </div>
  );
}
