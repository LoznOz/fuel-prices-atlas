/* Shared transient presentation. Original evidence stays intact. */
function resolvePresentationContext(hass, instance = {}) { return FpaDateTime.context(hass, instance); }
function formatTimestamp(value, context = {}) { return FpaDateTime.instant(value, context); }
function localizeDiagnosticTimes(value, context) { return FpaDateTime.diagnostics(value, context); }

function availabilityNotice() {
  return 'Live pump price & availability are not confirmed. FPA does not independently verify real-time station prices or stock.';
}

function cacheLabel(state, mode) {
  const labels = {fresh: 'Fresh', stale: 'Stale', expired: 'Expired', unavailable: 'Unavailable',
    future_acquisition: 'Acquisition after as-of'};
  const label = labels[state] || 'Unknown cache state';
  return mode === 'historical' && ['fresh', 'stale', 'expired'].includes(state)
    ? label + ' at historical as-of' : label;
}

function formatRadius(value, context = {}) {
  if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0) return 'Unknown radius';
  return new Intl.NumberFormat(context.locale || 'en',
    {style:'unit',unit:'kilometer',unitDisplay:'short',maximumFractionDigits:3}).format(value);
}

function makePresentation(data, context) {
  const stamp = value => formatTimestamp(value, context);
  const row = item => ({source_changed_at: stamp(item.source_changed_at),
    acquired_at: stamp(item.acquired_at), acquisition_started_at: stamp(item.acquisition_started_at),
    cache_label: cacheLabel(item.cache_state, data.diagnostics.mode)});
  return {time_zone: context.time_zone, locale: context.locale,
    as_of: stamp(data.diagnostics.as_of), acquired_at: stamp(data.diagnostics.acquired_at),
    wall_clock_utc: stamp(data.diagnostics.wall_clock_utc),
    nearest: data.nearest.map(row), cheapest: data.cheapest.map(row)};
}
