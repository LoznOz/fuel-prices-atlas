/* Transient presentation only. Never persist formatted values or use them in Core. */
const FpaDateTime = (() => {
  const unavailable = 'Time unavailable';
  // Stateless presentation machinery only: no prices, timestamps, users or locations.
  const locales=new Map(),zones=new Map(),instants=new Map(),dates=new Map(),numbers=new Map();
  const memo=(cache,key,make)=>{if(cache.has(key))return cache.get(key);const value=make();cache.set(key,value);if(cache.size>32)cache.delete(cache.keys().next().value);return value;};
  function locale(value) {
    if(typeof value!=='string'||!value)return undefined;
    return memo(locales,value,()=>{
      try {const tag=Intl.getCanonicalLocales(value.replaceAll('_','-'))[0];return Intl.DateTimeFormat.supportedLocalesOf([tag]).length?tag:undefined;}
      catch{return undefined;}
    });
  }
  function zone(value) {
    if(typeof value!=='string'||!value||/^[+-]/.test(value))return undefined;
    return memo(zones,value,()=>{
      try{return new Intl.DateTimeFormat('en',{timeZone:value}).resolvedOptions().timeZone;}
      catch{return undefined;}
    });
  }
  function context(hass, instance = {}) {
    const user = hass?.locale || {}, config = hass?.config || {};
    let language = locale(user.language) || locale(config.language) || locale(instance.locale) || 'en';
    // HA often supplies a bare language. Retain explicit regions; use HA's country only.
    const country = config.country || instance.country;
    if (!new Intl.Locale(language).region && typeof country === 'string' && /^[a-z]{2}$/i.test(country))
      language = locale(new Intl.Locale(language, {region: country.toUpperCase()}).toString()) || language;
    let preferredZone;
    if(user.time_zone==='local'){
      try{preferredZone=zone(new Intl.DateTimeFormat().resolvedOptions().timeZone);}catch{/* Use the HA instance fallback. */}
    }else if(user.time_zone!=='server')preferredZone=zone(user.time_zone);
    const time_zone = preferredZone || zone(config.time_zone) || zone(instance.time_zone);
    let hour12 = user.time_format === '12' ? true : user.time_format === '24' ? false : undefined;
    if (user.time_format === 'system')
      hour12 = new Intl.DateTimeFormat(undefined, {hour: 'numeric'}).resolvedOptions().hour12;
    return {locale: language, time_zone, hour12};
  }
  function parse(value) {
    if (typeof value !== 'string') return null;
    const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|([+-])(\d{2}):(\d{2}))$/.exec(value);
    if (!match) return null;
    const [year, month, day, hour, minute] = match.slice(1, 6).map(Number);
    const second = Number(match[6] || 0);
    const leap = year % 4 === 0 && (year % 100 !== 0 || year % 400 === 0);
    const days = [31, leap ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
    if (!year || month < 1 || month > 12 || day < 1 || day > days[month - 1] ||
        hour > 23 || minute > 59 || second > 59 || Number(match[9] || 0) > 23 || Number(match[10] || 0) > 59) return null;
    const date = new Date(value);
    return Number.isFinite(date.getTime()) ? date : null;
  }
  function instant(value, settings = {}) {
    const date = parse(value), timeZone = zone(settings.time_zone);
    if (!date || !timeZone) return unavailable;
    const language=locale(settings.locale)||'en';
    const hour12=typeof settings.hour12==='boolean'?settings.hour12:undefined;
    const formatter=memo(instants,JSON.stringify([timeZone,language,hour12]),()=>new Intl.DateTimeFormat(language,{
      timeZone,day:'numeric',month:'short',year:'numeric',hour:'numeric',minute:'2-digit',second:'2-digit',
      ...(hour12===undefined?{}:{hourCycle:hour12?'h12':'h23'})
    }));
    return formatter.format(date);
  }
  function calendarDate(value, settings = {}) {
    // Journal day buckets are calendar dates, not instants. Never shift their day.
    if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return unavailable;
    const date = parse(value + 'T12:00:00Z');
    return date ? memo(dates,locale(settings.locale)||'en',()=>new Intl.DateTimeFormat(locale(settings.locale)||'en',
      {timeZone:'UTC',day:'numeric',month:'short',year:'numeric'})).format(date) : unavailable;
  }
  function sourceWallClock(value, settings = {}) {
    // This provider text has no verified offset. UTC is only a neutral formatting
    // frame for its components; it does not assert or convert an actual instant.
    const match=typeof value==='string'&&/^(\d{2})\/(\d{2})\/(\d{4}) (\d{2}):(\d{2}):(\d{2})$/.exec(value);
    if(!match)return value;
    const [,day,month,year,hour,minute,second]=match;
    const neutral=`${year}-${month}-${day}T${hour}:${minute}:${second}Z`;
    return parse(neutral)?instant(neutral,{...settings,time_zone:'UTC'}):value;
  }
  function diagnostics(value, settings, key = '') {
    if (Array.isArray(value)) return value.map(item => diagnostics(item, settings, key));
    if (value && typeof value === 'object') return Object.fromEntries(Object.entries(value)
      .map(([name, item]) => [name, diagnostics(item, settings, name)]));
    if (key === 'acquisition_age_seconds' && value !== null) {
      if (typeof value !== 'number' || !Number.isFinite(value) || value < 0) return 'Unavailable';
      let seconds = Math.round(value);
      const parts = [];
      for (const [unit, size] of [['day',86400],['hour',3600],['minute',60],['second',1]]) {
        const count = Math.floor(seconds / size); seconds %= size;
        if (count) parts.push(`${count} ${unit}${count === 1 ? '' : 's'}`);
      }
      return parts.length ? parts.join(' ') : '0 seconds';
    }
    if (/(?:_at|_timestamp|_utc|_instant)$/.test(key) || ['as_of', 'effective_from', 'effective_until','next_permitted_attempt','last_successful_acquisition'].includes(key))
      return instant(value, settings);
    return value;
  }
  function presentation(hass, instance) {
    const settings = context(hass, instance);
    return {...settings, zone: settings.time_zone, instant: value => instant(value, settings),
      date: value => calendarDate(value, settings), wallClock: value => sourceWallClock(value, settings), diagnostics: value => diagnostics(value, settings),
      number: (value, digits = 3) => memo(numbers,JSON.stringify([settings.locale,typeof digits,String(digits)]),()=>new Intl.NumberFormat(settings.locale,
        {minimumFractionDigits:digits,maximumFractionDigits:digits})).format(value)};
  }
  return {context, instant, calendarDate, sourceWallClock, diagnostics, parse, presentation};
})();
