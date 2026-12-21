import React, { useState } from 'react';
import { formatSystemTime } from '../../utils/dateFormat';
import trainRouteImg from '../../assets/train-route.jpg';
import busRouteImg from '../../assets/bus-route.jpg';
import flightRouteImg from '../../assets/flight-route.jpg';
import multimodalRouteImg from '../../assets/multimodal-route.jpg';
import {
  Bookmark,
  Bus,
  Check,
  Clock,
  ExternalLink,
  Eye,
  Info,
  Loader2,
  Plane,
  Sparkles,
  TrainFront,
  Trash2,
} from 'lucide-react';

function formatDuration(minutes) {
  if (!minutes || minutes <= 0) return 'Check on Provider Website';
  const hrs = Math.floor(minutes / 60);
  const mins = minutes % 60;
  return hrs > 0 ? `${hrs}h ${mins}m` : `${mins}m`;
}

function formatEndpointTime(raw, fallbackLabel) {
  const val = (raw || '').trim();
  if (!val) return fallbackLabel;

  const dtMatch = val.match(/^\d{4}-\d{2}-\d{2}\s+(\d{2}):(\d{2})$/);
  if (dtMatch) {
    const h24 = Number(dtMatch[1]);
    const mins = dtMatch[2];
    const period = h24 >= 12 ? 'PM' : 'AM';
    const h12 = h24 % 12 || 12;
    return `${String(h12).padStart(2, '0')}:${mins} ${period}`;
  }

  const minMatch = val.match(/^~(\d+)m$/i);
  if (minMatch) {
    return `Est. ${formatDuration(Number(minMatch[1]))}`;
  }

  if (val.toLowerCase().includes('multiple departure')) {
    return 'Multiple departure times available';
  }

  return val;
}

function formatCheckedTime(isoString) {
  return formatSystemTime(isoString) || null;
}

function TransportIllustration({ mode }) {
  if (mode === 'MultiModal') {
    return (
      <img
        src={multimodalRouteImg}
        alt="Multi-modal train, bus, and flight route"
        className="arc-thumb-img arc-thumb-img--multimodal"
      />
    );
  }

  if (mode === 'Flight') {
    return (
      <img
        src={flightRouteImg}
        alt="Flight route"
        className="arc-thumb-img"
      />
    );
  }

  if (mode === 'Bus') {
    return (
      <img
        src={busRouteImg}
        alt="Bus route"
        className="arc-thumb-img"
      />
    );
  }

  return (
    <img
      src={trainRouteImg}
      alt="Train route"
      className="arc-thumb-img"
    />
  );
}

function badgeClassName(badgeText) {
  const b = (badgeText || '').toLowerCase();
  if (b.includes('best') || b.includes('direct')) return 'arc-pill-green';
  if (b.includes('fastest') || b.includes('shortest') || b.includes('cheapest') || b.includes('lowest')) {
    return 'arc-pill-orange';
  }
  return 'arc-pill-blue';
}

export default function AlternativeRouteCard({
  route,
  index = 0,
  checkedAt = null,
  isHistorical = false,
  compareEnabled = false,
  isCompared = false,
  onToggleCompare,
  onSaveRoute,
  isSaved = false,
  isSaving = false,
  onToggleRecovered,
  isRecovered = false,
  isUpdatingRecovered = false,
  onRemoveRoute,
  onAskAi,
  onExplainRoute,
}) {
  const aiHandler = onAskAi || onExplainRoute;
  const [expanded, setExpanded] = useState(false);

  const serviceName = route.service_name_or_number || route.service_name || 'Transport Service';
  const sourceStation = route.departure_location || route.source || 'Not Available';
  const destStation = route.destination_location || route.destination || 'Not Available';
  const rawDep = route.departure_datetime || route.departure_time || '';
  const rawArr = route.arrival_datetime || route.arrival_time || '';
  const durationMins = Number(route.total_duration_minutes ?? route.journey_duration ?? 0);
  const fareAmount = Number(route.estimated_fare || 0);
  const transfers = Number(route.transfers_count ?? route.number_of_transfers ?? 0);
  const transferText =
    transfers === 0
      ? '0 Transfers'
      : `${transfers} Transfer${transfers > 1 ? 's' : ''}`;

  const modeStr = (route.transport_mode || '').toLowerCase();
  const inferredModes =
    route.transport_modes_used?.length > 0
      ? route.transport_modes_used
      : ['Train', 'Bus', 'Flight'].filter((m) => modeStr.includes(m.toLowerCase()));
  const isMultiModal = inferredModes.length > 1 || modeStr.includes('+');

  const modeRaw = (inferredModes[0] || route.transport_mode || 'Train').toString();
  const modeLower = modeRaw.toLowerCase();
  const primaryMode = modeLower.includes('flight')
    ? 'Flight'
    : modeLower.includes('bus') && !modeLower.includes('train')
      ? 'Bus'
      : 'Train';

  const illustrationMode = isMultiModal ? 'MultiModal' : primaryMode;
  const ModeIcon = primaryMode === 'Flight' ? Plane : primaryMode === 'Bus' ? Bus : TrainFront;
  const badgeModeLabel =
    inferredModes.length > 1 ? inferredModes.join(' + ') : primaryMode;

  const isRecommended =
    route.ranking_badges?.includes('Best Match') || route.ranking_badges?.includes('Best Overall');

  const combinedBadges = [];
  (route.ranking_badges || []).forEach((b) => {
    const label = b === 'Lowest Mentioned Fare' ? 'Cheapest' : b === 'Shortest Duration' ? 'Fastest' : b;
    if (label && !combinedBadges.includes(label)) combinedBadges.push(label);
  });
  if (route.route_category && !combinedBadges.includes(route.route_category)) {
    combinedBadges.push(route.route_category);
  }

  const bookingLinks = route.booking_links?.length
    ? route.booking_links
    : [
        {
          provider: serviceName,
          mode: primaryMode,
          url: route.booking_url,
        },
      ];
  const primaryLink = bookingLinks[0];
  const secondaryLinks = bookingLinks.slice(1);

  const sourceLabel = route.data_source
    ? route.data_source
    : primaryLink?.provider
      ? `${primaryLink.provider}`
      : route.transport_mode;
  const lastChecked = formatCheckedTime(checkedAt);

  const isMultipleDepartures = rawDep.toLowerCase().includes('multiple departure');
  const displayDep = isMultipleDepartures
    ? 'Multiple departure times available'
    : formatEndpointTime(rawDep, 'Check Schedule');
  const displayArr =
    isMultipleDepartures && primaryMode === 'Bus'
      ? 'Depends on selected bus'
      : isMultipleDepartures
        ? 'Depends on selected service'
        : formatEndpointTime(
            rawArr,
            durationMins > 0 ? formatDuration(durationMins) : 'Check Website'
          );

  const serviceIdLabel = route.service_number
    ? primaryMode === 'Train'
      ? `Train No. ${route.service_number}`
      : primaryMode === 'Flight'
        ? `Flight / Air Route: ${route.service_number}`
        : `Bus Service: ${route.service_number}`
    : route.transport_mode;

  return (
    <article
      className={`arc-card ${isRecommended || isRecovered ? 'recommended' : ''} ${
        aiHandler ? 'has-ai-btn' : ''
      }`}
    >
      {aiHandler && (
        <button
          type="button"
          className="arc-ai-corner-btn"
          onClick={() => aiHandler(route)}
          title="Ask AI Recovery Assistant to explain this option"
          aria-label="Ask AI Recovery Assistant about this route option"
        >
          <Sparkles size={15} />
        </button>
      )}
      {/* Left Thumbnail & Mode Badge */}
      <div className="arc-thumb">
        <TransportIllustration mode={illustrationMode} />
        <span className="arc-mode-tag">
          <ModeIcon size={13} />
          {badgeModeLabel}
        </span>
      </div>

      {/* Middle Journey Information */}
      <div className="arc-main">
        <div className="arc-head">
          <div style={{ minWidth: 0 }}>
            <div className="arc-title">{serviceName}</div>
            <div className="arc-subtitle">
              {serviceIdLabel} &bull; Option #{route.route_number || route.rank_position || index + 1}
            </div>
          </div>

          <div className="arc-badges">
            {onToggleRecovered && (
              <button
                type="button"
                className={`plan-bubble-btn ${isRecovered ? 'active' : ''}`}
                disabled={isUpdatingRecovered}
                onClick={() => onToggleRecovered(route)}
                title={
                  isRecovered
                    ? 'Click to unmark recovered'
                    : 'Click to mark as Recovered and pin above'
                }
              >
                <span className="plan-bubble-dot" aria-hidden="true">
                  {isRecovered && <Check size={11} strokeWidth={3} />}
                </span>
                <span>Recovered</span>
              </button>
            )}
            {compareEnabled && onToggleCompare && (
              <label className="arc-compare-check">
                <input
                  type="checkbox"
                  checked={isCompared}
                  onChange={() => onToggleCompare(route)}
                />
                <span>Compare</span>
              </label>
            )}
            {combinedBadges.map((badge) => (
              <span key={badge} className={badgeClassName(badge)}>
                {badge}
              </span>
            ))}
          </div>
        </div>

        <div className="arc-timeline">
          <div className="arc-stop">
            <div style={{ fontSize: '0.68rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>
              Departure
            </div>
            <strong>{displayDep}</strong>
            <span>{sourceStation}</span>
          </div>

          <div className="arc-arrow" aria-hidden="true">
            <span className="arc-arrow-line" />
            <span style={{ fontSize: '0.78rem', lineHeight: 1 }}>&#9654;</span>
          </div>

          <div className="arc-stop">
            <div style={{ fontSize: '0.68rem', color: '#64748b', textTransform: 'uppercase', fontWeight: 600 }}>
              Arrival
            </div>
            <strong>{displayArr}</strong>
            <span>{destStation}</span>
          </div>
        </div>

        <div className="arc-meta">
          <span className="arc-meta-item">
            <Clock size={14} color="#64748b" />
            {durationMins > 0
              ? `Est. ${formatDuration(durationMins)}`
              : 'Duration on Provider Site'}
          </span>
          <span style={{ color: '#cbd5e1' }}>|</span>
          <span className="arc-meta-item">
            <ModeIcon size={14} color="#64748b" />
            {transferText}
            {route.transfer_details && transfers > 0 ? ` • ${route.transfer_details}` : ''}
          </span>
        </div>
      </div>

      {/* Right Pricing & Availability */}
      <div className="arc-aside">
        <div>
          <div className="arc-price">
            {fareAmount > 0 ? `₹${fareAmount.toFixed(0)}` : 'Check Fare'}
          </div>
          <div className="arc-fare-sub">
            {fareAmount > 0 ? 'Estimated / Mentioned Fare' : 'Check on Provider Website'}
          </div>
          <div className="arc-availability">
            <Info size={13} style={{ flexShrink: 0, marginTop: '2px' }} />
            <span>Check Availability on Website</span>
          </div>
          <div className="arc-source">Source: {sourceLabel}</div>
          {lastChecked && <div className="arc-source">Last Checked: {lastChecked}</div>}
        </div>
      </div>

      {/* Bottom Action Bar */}
      <div className="arc-footer">
        <div className="arc-footer-left">
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={() => setExpanded((prev) => !prev)}
          >
            <Eye size={13} />
            {expanded ? 'Hide Details' : 'View Details'}
          </button>

          {secondaryLinks.map((link) => (
            <a
              key={`${link.provider}-${link.url}`}
              href={link.url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-secondary btn-xs"
            >
              <ExternalLink size={12} />
              {link.provider.replace(' (Sample)', '').replace(' (Demo)', '')}
            </a>
          ))}
        </div>

        <div className="arc-footer-right">
          {primaryMode === 'Bus' && primaryLink && (
            <a
              href={primaryLink.url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-primary btn-xs"
            >
              <ExternalLink size={13} />
              View Bus Timings
            </a>
          )}

          {primaryMode !== 'Bus' && primaryLink && (
            <a
              href={primaryLink.url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-primary btn-xs"
            >
              <ExternalLink size={13} />
              Book on {primaryLink.provider.replace(' (Sample)', '').replace(' (Demo)', '')}
            </a>
          )}

          {primaryMode === 'Bus' && primaryLink && (
            <a
              href={primaryLink.url}
              target="_blank"
              rel="noopener noreferrer"
              className="btn btn-secondary btn-xs"
            >
              <ExternalLink size={12} />
              {primaryLink.provider.replace(' (Sample)', '').replace(' (Demo)', '')}
            </a>
          )}

          {onSaveRoute && (
            <button
              type="button"
              className={`btn btn-xs ${isSaved ? 'btn-saved-done' : 'btn-secondary'}`}
              disabled={isSaving}
              title={isSaved ? 'Click to unsave route' : 'Save route to My Recovery Plans'}
              onClick={() => onSaveRoute(route)}
            >
              {isSaving ? (
                <>
                  <Loader2 size={13} className="spin-icon" />
                  {isSaved ? 'Unsaving...' : 'Saving...'}
                </>
              ) : isSaved ? (
                <>
                  <Check size={13} />
                  Saved
                </>
              ) : (
                <>
                  <Bookmark size={13} />
                  Save
                </>
              )}
            </button>
          )}

          {onRemoveRoute && (
            <button
              type="button"
              className="btn btn-secondary btn-xs"
              disabled={isUpdatingRecovered}
              onClick={() => onRemoveRoute(route)}
            >
              <Trash2 size={13} />
              Remove
            </button>
          )}
        </div>
      </div>

      {/* Expanded Transport-Specific Details Drawer */}
      {expanded && (
        <div className="arc-details-drawer">
          <div className="arc-spec-grid">
            {primaryMode === 'Train' && (
              <>
                <div>
                  <span>Train Name &amp; Number</span>
                  <strong>{serviceName}</strong>
                </div>
                <div>
                  <span>Boarding Station</span>
                  <strong>{sourceStation}</strong>
                </div>
                <div>
                  <span>Destination Station</span>
                  <strong>{destStation}</strong>
                </div>
                <div>
                  <span>Departure &amp; Arrival</span>
                  <strong>
                    {rawDep || 'Check IRCTC'} &rarr; {rawArr || 'Check IRCTC'}
                  </strong>
                </div>
                <div>
                  <span>Journey Duration</span>
                  <strong>{formatDuration(durationMins)}</strong>
                </div>
                <div>
                  <span>Fare &amp; Booking</span>
                  <strong>
                    {fareAmount > 0 ? `₹${fareAmount.toFixed(0)}` : 'Check on IRCTC / ConfirmTkt'}
                  </strong>
                </div>
              </>
            )}

            {primaryMode === 'Bus' && (
              <>
                <div>
                  <span>Bus Operator &amp; Service</span>
                  <strong>{serviceName}</strong>
                </div>
                <div>
                  <span>Boarding Point</span>
                  <strong>{sourceStation}</strong>
                </div>
                <div>
                  <span>Dropping Point</span>
                  <strong>{destStation}</strong>
                </div>
                <div>
                  <span>Departure &amp; Arrival</span>
                  <strong>
                    {displayDep} &rarr; {displayArr}
                  </strong>
                </div>
                <div>
                  <span>Estimated Duration</span>
                  <strong>
                    {durationMins > 0 ? formatDuration(durationMins) : 'Check on RedBus / AbhiBus'}
                  </strong>
                </div>
                <div>
                  <span>Estimated Fare</span>
                  <strong>
                    {fareAmount > 0 ? `₹${fareAmount.toFixed(0)}` : 'Check on RedBus / AbhiBus'}
                  </strong>
                </div>
              </>
            )}

            {primaryMode === 'Flight' && (
              <>
                <div>
                  <span>Airline &amp; Flight Route</span>
                  <strong>{serviceName}</strong>
                </div>
                <div>
                  <span>Departure Location / Airport</span>
                  <strong>{sourceStation}</strong>
                </div>
                <div>
                  <span>Arrival Location / Airport</span>
                  <strong>{destStation}</strong>
                </div>
                <div>
                  <span>Departure &amp; Arrival</span>
                  <strong>
                    {rawDep || 'Check Airline'} &rarr; {rawArr || 'Check Airline'}
                  </strong>
                </div>
                <div>
                  <span>Flight Duration</span>
                  <strong>{formatDuration(durationMins)}</strong>
                </div>
                <div>
                  <span>Connecting Hub / Airport Info</span>
                  <strong>
                    {route.transfer_details || (transfers > 0 ? '1 Stop Connection' : 'Direct / Nearest Hub')}
                  </strong>
                </div>
              </>
            )}
          </div>

          {route.intermediate_stops && (
            <div>
              <strong>
                {primaryMode === 'Train'
                  ? 'Intermediate Stations / Route Info:'
                  : primaryMode === 'Bus'
                    ? 'Intermediate Stops / Route Info:'
                    : 'Flight / Airport Details:'}
              </strong>{' '}
              {route.intermediate_stops}
            </div>
          )}

          {route.availability_status && (
            <div>
              <strong>Availability Verification:</strong> {route.availability_status}
            </div>
          )}

          {route.segments?.length > 1 && (
            <div className="route-segments-box">
              {route.segments.map((seg, segIdx) => (
                <div key={`${seg.service_number}-${segIdx}`} style={{ marginBottom: '3px' }}>
                  <strong>
                    Leg {segIdx + 1} ({seg.mode} {seg.service_number}):
                  </strong>{' '}
                  {seg.departure_location || seg.origin_city} (
                  {seg.departure_datetime || seg.departure_time}) &rarr;{' '}
                  {seg.destination_location || seg.destination_city} (
                  {seg.arrival_datetime || seg.arrival_time})
                  {Number(seg.estimated_fare ?? seg.fare_per_passenger ?? 0) > 0
                    ? ` • ₹${Number(seg.estimated_fare ?? seg.fare_per_passenger).toFixed(0)}`
                    : ''}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </article>
  );
}
