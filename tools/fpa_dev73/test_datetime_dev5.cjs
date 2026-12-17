/* User-facing timestamp format and Australian timezone boundaries. */
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const file=path.join(__dirname,'../../custom_components/fuel_prices_atlas/frontend_datetime.js');
const f=vm.runInNewContext(fs.readFileSync(file,'utf8')+';FpaDateTime');
const s={time_zone:'Australia/Sydney'},p={time_zone:'Australia/Perth'};
assert.equal(f.instant('2026-12-16T12:23:05Z',s),'16 Dec 2026, 11:23:05 PM');
assert.equal(f.instant('2026-12-15T13:00:00Z',s),'16 Dec 2026, 12:00:00 AM');
assert.equal(f.instant('2026-12-16T01:00:00Z',s),'16 Dec 2026, 12:00:00 PM');
assert.equal(f.instant('2026-10-03T15:59:59Z',s),'4 Oct 2026, 1:59:59 AM');
assert.equal(f.instant('2026-10-03T16:00:00Z',s),'4 Oct 2026, 3:00:00 AM');
assert.equal(f.instant('2026-12-16T12:23:05Z',p),'16 Dec 2026, 8:23:05 PM');
assert.equal(f.instant('invalid',s),'Time unavailable');
assert.equal(f.instant('2026-12-16T12:23:05Z',{}),'Time unavailable');
const raw={next_permitted_attempt:'2026-12-16T12:23:05Z'};
assert.equal(f.diagnostics(raw,s).next_permitted_attempt,'16 Dec 2026, 11:23:05 PM');
assert.equal(raw.next_permitted_attempt,'2026-12-16T12:23:05Z');
console.log('Timestamp presentation checks passed');
