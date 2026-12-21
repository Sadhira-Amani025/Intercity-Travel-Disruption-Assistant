/**
 * Parse naive SQLite/FastAPI UTC timestamps as UTC and convert cleanly to browser/system local time.
 */
export function parseServerTimestamp(value) {
  if (!value) return null;
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value;
  const raw = String(value).trim();
  if (!raw) return null;
  const normalized = raw.includes(' ') && !raw.includes('T') ? raw.replace(' ', 'T') : raw;
  const hasTz = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(normalized);
  const parsed = new Date(hasTz ? normalized : `${normalized}Z`);
  return Number.isNaN(parsed.getTime()) ? null : parsed;
}

export function formatSystemTime(value) {
  const d = parseServerTimestamp(value);
  if (!d) return '';
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

export function formatSystemDateTime(value) {
  const d = parseServerTimestamp(value);
  if (!d) return '';
  return d.toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
}
