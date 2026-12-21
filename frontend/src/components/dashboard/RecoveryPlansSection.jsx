import React, { useState } from 'react';
import { AlertCircle, Sparkles } from 'lucide-react';
import { deleteRecoveryPlan, updateRecoveryPlanStatus } from '../../services/dashboardService';
import AlternativeRouteCard from './AlternativeRouteCard';

function planToRouteCardData(plan, idx) {
  const combo = plan.transport_combination || plan.recommended_mode || 'Train';
  const modesUsed = ['Train', 'Bus', 'Flight'].filter((m) =>
    combo.toLowerCase().includes(m.toLowerCase())
  );
  const transfersRaw = (plan.transfer_locations || '').toLowerCase();
  const inferredTransfers =
    plan.legs?.length > 1
      ? plan.legs.length - 1
      : transfersRaw.includes('direct')
        ? 0
        : 1;

  return {
    route_id: `plan-${plan.id}`,
    plan_id: plan.id,
    route_number: idx + 1,
    rank_position: idx + 1,
    route_category:
      combo.includes('+') && modesUsed.length > 1
        ? 'Multi-Modal'
        : combo.toLowerCase().includes('connecting')
          ? 'Connecting'
          : inferredTransfers > 0
            ? 'Connecting'
            : 'Direct',
    transport_mode: combo,
    transport_modes_used: modesUsed.length > 0 ? modesUsed : [plan.recommended_mode || 'Train'],
    service_number: '',
    service_name_or_number: plan.operator_name,
    departure_location: plan.source,
    destination_location: plan.destination,
    departure_datetime: plan.departure_time,
    arrival_datetime: plan.arrival_time,
    total_duration_minutes: plan.duration_minutes,
    estimated_fare: plan.estimated_cost,
    transfers_count: inferredTransfers,
    transfer_details: plan.transfer_locations || 'Direct (No transfer)',
    availability_status: plan.availability_status,
    data_source: plan.data_source_label,
    booking_links: plan.booking_links || [],
    booking_url: plan.booking_links?.[0]?.url || '',
    ranking_badges: plan.ranking_category ? [plan.ranking_category] : [],
    segments: (plan.legs || []).map((leg) => ({
      mode: leg.mode || plan.recommended_mode || 'Train',
      service_number: leg.service_number || '',
      service_name: leg.service_name || leg.operator_name || plan.operator_name,
      departure_location: leg.departure_location || leg.origin_city || plan.source,
      destination_location: leg.destination_location || leg.destination_city || plan.destination,
      departure_datetime: leg.departure_datetime || leg.departure_time || plan.departure_time,
      arrival_datetime: leg.arrival_datetime || leg.arrival_time || plan.arrival_time,
      duration_minutes: Number(leg.duration_minutes ?? leg.journey_duration ?? 0),
      estimated_fare: Number(leg.estimated_fare ?? leg.fare_per_passenger ?? 0),
      intermediate_stops: leg.intermediate_stops || leg.stops || null,
      service_status: leg.service_status || 'Check on Provider Website',
      booking_url: leg.booking_url || plan.booking_links?.[0]?.url || 'https://www.irctc.co.in',
    })),
  };
}

export default function RecoveryPlansSection({ plans, onRefresh, onAskAi }) {
  const [error, setError] = useState('');
  const [updatingId, setUpdatingId] = useState(null);

  const savedOnlyCards = plans.filter((p) => p.status === 'Saved' || p.status === 'Applied');
  const recoveredPlans = savedOnlyCards.filter((p) => p.status === 'Applied');
  const otherSavedPlans = savedOnlyCards.filter((p) => p.status === 'Saved');

  const handleToggleRecovered = async (plan) => {
    const nextStatus = plan.status === 'Applied' ? 'Saved' : 'Applied';
    setError('');
    setUpdatingId(plan.id);
    try {
      await updateRecoveryPlanStatus(plan.id, nextStatus);
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to update recovery plan status.');
    } finally {
      setUpdatingId(null);
    }
  };

  const handleDelete = async (planId) => {
    setError('');
    setUpdatingId(planId);
    try {
      await deleteRecoveryPlan(planId);
      await onRefresh();
    } catch (err) {
      setError(err.message || 'Unable to delete recovery plan.');
    } finally {
      setUpdatingId(null);
    }
  };

  const renderSavedCard = (plan, idx) => (
    <AlternativeRouteCard
      key={plan.id}
      route={planToRouteCardData(plan, idx)}
      index={idx}
      checkedAt={plan.created_at}
      onToggleRecovered={() => handleToggleRecovered(plan)}
      isRecovered={plan.status === 'Applied'}
      isUpdatingRecovered={updatingId === plan.id}
      onRemoveRoute={() => handleDelete(plan.id)}
      onAskAi={onAskAi}
    />
  );

  return (
    <section className="dash-panel" aria-label="My Recovery Plans">
      {error && (
        <div className="alert alert-error" role="alert">
          <AlertCircle size={18} />
          <span>{error}</span>
        </div>
      )}

      {savedOnlyCards.length === 0 ? (
        <div className="empty-state">
          No saved cards yet. Click <strong>Save</strong> on any alternative route card to manage and
          mark your <strong>Recovered</strong> options here.
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '18px' }}>
          {/* Selected / Recovered plans pinned above */}
          {recoveredPlans.length > 0 && (
            <div className="highlighted-plans-box">
              <div className="highlighted-plans-heading">
                <Sparkles size={16} color="#15803d" />
                <span>Recovery Plans ({recoveredPlans.length})</span>
              </div>
              <div className="route-results-grid">
                {recoveredPlans.map((plan, idx) => renderSavedCard(plan, idx))}
              </div>
            </div>
          )}

          {/* Remaining Saved Cards */}
          {otherSavedPlans.length > 0 && (
            <div className="route-results-grid">
              {otherSavedPlans.map((plan, idx) => renderSavedCard(plan, idx))}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
