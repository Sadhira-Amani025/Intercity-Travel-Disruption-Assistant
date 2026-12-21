import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Eye,
  History,
  Info,
  Loader2,
  TrainFront,
  Trash2,
} from 'lucide-react';
import {
  deleteSearchHistory,
  fetchSearchHistoryDetail,
} from '../../services/searchHistoryService';
import { deleteRecoveryPlan, saveQuickRecoveryRoute } from '../../services/dashboardService';
import { formatSystemDateTime } from '../../utils/dateFormat';
import AlternativeRouteCard from './AlternativeRouteCard';

function formatDuration(minutes) {
  const hrs = Math.floor(minutes / 60);
  const mins = minutes % 60;
  return hrs > 0 ? `${hrs}h ${mins}m` : `${mins}m`;
}

export default function PreviousSearchesSection({
  searches,
  savedPlans = [],
  initialSearchId = null,
  resetToListKey = 0,
  onConsumeInitialSearch,
  onRefresh,
  onAskAi,
}) {
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState(null);
  const [deletingId, setDeletingId] = useState(null);
  const [savedRouteIds, setSavedRouteIds] = useState({});
  const [savingRouteId, setSavingRouteId] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const displayNumberById = React.useMemo(() => {
    const map = {};
    searches.forEach((item, idx) => {
      map[item.id] = idx + 1;
    });
    return map;
  }, [searches]);

  const selectedDisplayNum = selectedDetail
    ? displayNumberById[selectedDetail.id] ?? selectedDetail.id
    : null;

  const findSavedPlanId = useCallback(
    (route) => {
      const key = route.id ?? route.service_name;
      const localId = savedRouteIds[key];
      if (localId && localId !== true) return localId;
      const src = (route.source || selectedDetail?.source || '').trim().toLowerCase();
      const dst = (route.destination || selectedDetail?.destination || '').trim().toLowerCase();
      const op = (route.service_name || '').trim().slice(0, 160).toLowerCase();
      const comb = (route.transport_mode || '').trim().slice(0, 80).toLowerCase();
      const dep = (route.departure_time || '').trim().slice(0, 60).toLowerCase();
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
    [savedRouteIds, savedPlans, selectedDetail]
  );

  const handleSaveHistoricalRoute = async (route) => {
    if (!selectedDetail) return;
    const key = route.id ?? route.service_name;
    setError('');
    setSavingRouteId(key);
    try {
      const existingPlanId = findSavedPlanId(route);
      if (existingPlanId) {
        await deleteRecoveryPlan(existingPlanId);
        setSavedRouteIds((prev) => {
          const next = { ...prev };
          delete next[key];
          return next;
        });
        setNotice(`Removed "${route.service_name}" from My Recovery Plans.`);
      } else {
        const modeLower = (route.transport_mode || '').toLowerCase();
        const primaryMode = modeLower.includes('flight')
          ? 'Flight'
          : modeLower.includes('bus') && !modeLower.includes('train')
            ? 'Bus'
            : 'Train';
        const saved = await saveQuickRecoveryRoute({
          source: (route.source || selectedDetail.source).slice(0, 120),
          destination: (route.destination || selectedDetail.destination).slice(0, 120),
          journey_date: selectedDetail.journey_date,
          scheduled_departure: selectedDetail.scheduled_departure || '08:00',
          recommended_mode: primaryMode,
          transport_combination: (route.transport_mode || primaryMode).slice(0, 80),
          operator_name: (route.service_name || primaryMode).slice(0, 160),
          route_summary: `${route.source} -> ${route.destination}`.slice(0, 300),
          departure_time: (route.departure_time || 'Check Schedule').slice(0, 60),
          arrival_time: (route.arrival_time || 'Check Website').slice(0, 60),
          duration_minutes: Math.max(1, Number(route.journey_duration || 60)),
          estimated_cost: Number(route.estimated_fare || 0),
          transfer_locations: (route.transfer_details || 'Direct (No transfer)').slice(0, 240),
          ranking_category: (route.route_category || 'Saved Search').slice(0, 60),
          availability_status: (route.availability_status || 'Check Website').slice(0, 180),
          booking_links: route.booking_links || [],
          legs: route.segments || [],
          feasibility_score: 80,
          ai_rationale: (route.ai_explanation || 'Saved from My Previous Searches.').slice(0, 600),
          data_source_label: (route.transport_mode || 'Saved Search').slice(0, 160),
        });
        setSavedRouteIds((prev) => ({ ...prev, [key]: saved.id }));
        setNotice(`Saved "${route.service_name}" to My Recovery Plans.`);
      }
      if (onRefresh) {
        await onRefresh();
      }
    } catch (err) {
      setError(err.message || 'Unable to update saved route.');
    } finally {
      setSavingRouteId(null);
    }
  };

  const handleViewResults = useCallback(async (searchId) => {
    setError('');
    setNotice('');
    setLoadingDetail(true);
    try {
      const detail = await fetchSearchHistoryDetail(searchId);
      setSelectedDetail(detail);
    } catch (err) {
      setError(err.message || 'Unable to load saved search results.');
    } finally {
      setLoadingDetail(false);
    }
  }, []);

  useEffect(() => {
    if (resetToListKey > 0) {
      setSelectedDetail(null);
      setConfirmDeleteId(null);
      setError('');
      setNotice('');
    }
  }, [resetToListKey]);

  useEffect(() => {
    if (initialSearchId) {
      handleViewResults(initialSearchId);
      if (onConsumeInitialSearch) {
        onConsumeInitialSearch();
      }
    }
  }, [initialSearchId, onConsumeInitialSearch, handleViewResults]);

  const handleConfirmDelete = async (searchId, displayNum) => {
    setError('');
    setNotice('');
    setDeletingId(searchId);
    try {
      await deleteSearchHistory(searchId);
      if (selectedDetail?.id === searchId) {
        setSelectedDetail(null);
      }
      setConfirmDeleteId(null);
      setNotice(`Search #${displayNum ?? searchId} and its saved alternative routes were deleted.`);
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to delete search record.');
    } finally {
      setDeletingId(null);
    }
  };

  return (
    <section className="dash-panel" aria-label="My Previous Searches">
      <div className="dash-panel-header">
        <h2>
          <History size={20} color="#1d6feb" />
          My Previous Searches ({searches.length})
        </h2>
        {selectedDetail && (
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={() => setSelectedDetail(null)}
          >
            <ArrowLeft size={14} />
            Back to Search History
          </button>
        )}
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

      {loadingDetail && (
        <div className="alert alert-info" role="status">
          <Loader2 size={18} className="spin-icon" />
          <span>Loading previously saved results from SQLite...</span>
        </div>
      )}

      {/* Historical Detail View (Separated from Live Search Results) */}
      {selectedDetail ? (
        <div>
          <div className="alert alert-info" role="note" style={{ marginBottom: '16px' }}>
            <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: '2px', color: '#b45309' }} />
            <div>
              <strong>Historical Record (Search #{selectedDisplayNum})</strong>
              <div style={{ fontSize: '0.88rem', marginTop: '2px' }}>
                {selectedDetail.historical_notice ||
                  'These are previously saved results. Timings, fares and availability may have changed. Verify before booking.'}
              </div>
            </div>
          </div>

          <div className="disruption-summary-box">
            <div className="dash-item-top" style={{ marginBottom: '8px' }}>
              <div className="dash-item-title">
                <TrainFront size={18} color="#1d6feb" />
                <span>
                  {selectedDetail.train_number && selectedDetail.train_number !== 'Not Specified'
                    ? `Search #${selectedDisplayNum}: Train ${selectedDetail.train_number}${
                        selectedDetail.train_name ? ` (${selectedDetail.train_name})` : ''
                      }`
                    : `Search #${selectedDisplayNum}: ${selectedDetail.source} → ${selectedDetail.destination}`}
                </span>
              </div>
              <span
                className={`status-pill ${
                  selectedDetail.disruption_status === 'Cancelled' ? 'status-active' : 'status-medium'
                }`}
              >
                {selectedDetail.disruption_status}
                {selectedDetail.delay_minutes > 0
                  ? ` (+${selectedDetail.delay_minutes} mins)`
                  : ''}
              </span>
            </div>

            <div className="dash-item-meta" style={{ marginBottom: 0 }}>
              <span>
                Route: {selectedDetail.source} &rarr; {selectedDetail.destination}
              </span>
              <span>Journey Date: {selectedDetail.journey_date}</span>
              {selectedDetail.scheduled_departure && (
                <span>Scheduled Dep: {selectedDetail.scheduled_departure}</span>
              )}
              {selectedDetail.expected_departure && (
                <span>Expected Dep: {selectedDetail.expected_departure}</span>
              )}
              <span>
                Selected Modes: {selectedDetail.selected_transport_modes.join(', ')}
              </span>
              {selectedDetail.max_budget !== null && selectedDetail.max_budget !== undefined && (
                <span>Max Budget: ₹{Number(selectedDetail.max_budget).toFixed(0)}</span>
              )}
              {selectedDetail.preferred_departure_time && (
                <span>Preferred Dep: {selectedDetail.preferred_departure_time}</span>
              )}
              {selectedDetail.max_duration_minutes !== null &&
                selectedDetail.max_duration_minutes !== undefined && (
                  <span>
                    Max Duration: {formatDuration(selectedDetail.max_duration_minutes)}
                  </span>
                )}
              <span>Saved On: {formatSystemDateTime(selectedDetail.created_at)}</span>
            </div>
          </div>

          {selectedDetail.alternative_routes.length === 0 ? (
            <div className="empty-state">
              No alternative routes were found during Search #{selectedDisplayNum}.
            </div>
          ) : (
            <div className="route-results-grid">
              {selectedDetail.alternative_routes.map((route, idx) => {
                const routeKey = route.id ?? route.service_name;
                return (
                  <AlternativeRouteCard
                    key={route.id}
                    route={route}
                    index={idx}
                    checkedAt={selectedDetail.created_at}
                    isHistorical
                    onSaveRoute={handleSaveHistoricalRoute}
                    onAskAi={onAskAi}
                    isSaved={Boolean(findSavedPlanId(route))}
                    isSaving={savingRouteId === routeKey}
                  />
                );
              })}
            </div>
          )}
        </div>
      ) : searches.length === 0 ? (
        <div className="empty-state">
          <Info size={20} color="#1d6feb" style={{ marginBottom: '6px' }} />
          <p style={{ fontWeight: 700, color: '#0b1f3a', marginBottom: '4px' }}>
            No Previous Searches Found
          </p>
          <p>
            Run a search under <strong>Find Alternative Routes</strong> and it will be saved here
            automatically so you can review or delete it anytime.
          </p>
        </div>
      ) : (
        <div className="comparison-table-wrap" style={{ marginTop: 0 }}>
          <table className="comparison-table">
            <thead>
              <tr>
                <th>Search ID</th>
                <th>Train Number &amp; Name</th>
                <th>Route</th>
                <th>Journey Date</th>
                <th>Disruption Status</th>
                <th>Selected Modes</th>
                <th>Routes Found</th>
                <th>Search Date &amp; Time</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {searches.map((item, idx) => {
                const displayNum = idx + 1;
                const isConfirming = confirmDeleteId === item.id;
                const isDeleting = deletingId === item.id;

                return (
                  <React.Fragment key={item.id}>
                    <tr>
                      <td>
                        <strong>{displayNum}</strong>
                      </td>
                      <td>
                        <strong>{item.train_number}</strong>
                        {item.train_name ? (
                          <div style={{ fontSize: '0.78rem', color: '#42546d' }}>
                            {item.train_name}
                          </div>
                        ) : null}
                      </td>
                      <td>
                        {item.source} &rarr; {item.destination}
                      </td>
                      <td>{item.journey_date}</td>
                      <td>
                        <span
                          className={`status-pill ${
                            item.disruption_status === 'Cancelled'
                              ? 'status-active'
                              : 'status-medium'
                          }`}
                        >
                          {item.disruption_status}
                        </span>
                      </td>
                      <td>{item.selected_transport_modes.join(', ')}</td>
                      <td>
                        <span className="status-pill status-saved">{item.routes_count}</span>
                      </td>
                      <td style={{ fontSize: '0.82rem' }}>
                        {formatSystemDateTime(item.created_at)}
                      </td>
                      <td>
                        <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                          <button
                            type="button"
                            className="btn btn-primary btn-xs"
                            disabled={loadingDetail || isDeleting}
                            onClick={() => handleViewResults(item.id)}
                          >
                            <Eye size={13} />
                            View Results
                          </button>
                          <button
                            type="button"
                            className="btn btn-secondary btn-xs"
                            disabled={isDeleting}
                            onClick={() => {
                              setError('');
                              setNotice('');
                              setConfirmDeleteId(isConfirming ? null : item.id);
                            }}
                          >
                            <Trash2 size={13} />
                            Delete
                          </button>
                        </div>
                      </td>
                    </tr>

                    {isConfirming && (
                      <tr>
                        <td colSpan={9} style={{ backgroundColor: '#fef2f2' }}>
                          <div
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'space-between',
                              flexWrap: 'wrap',
                              gap: '10px',
                            }}
                          >
                            <span style={{ color: '#991b1b', fontWeight: 600 }}>
                              Are you sure you want to delete Search #{displayNum} ({item.source} &rarr;{' '}
                              {item.destination}) and all {item.routes_count} saved route(s)?
                            </span>
                            <div style={{ display: 'flex', gap: '8px' }}>
                              <button
                                type="button"
                                className="btn btn-primary btn-xs"
                                style={{ backgroundColor: '#b42318', borderColor: '#b42318' }}
                                disabled={isDeleting}
                                onClick={() => handleConfirmDelete(item.id, displayNum)}
                              >
                                {isDeleting ? 'Deleting...' : 'Confirm Delete'}
                              </button>
                              <button
                                type="button"
                                className="btn btn-secondary btn-xs"
                                disabled={isDeleting}
                                onClick={() => setConfirmDeleteId(null)}
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
