// Coverage policy candidate. Data presence never means a certified complete
// day. Bangkok civil dates, no Turso read fallback, no automatic archive/delete.
const DAY=86400000;
function date(s){
  if(typeof s!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(s))return NaN;
  const n=Date.parse(s+"T00:00:00+07:00");
  return Number.isFinite(n)&&new Date(n+7*3600000).toISOString().slice(0,10)===s?n:NaN;
}
const format=n=>new Date(n+7*3600000).toISOString().slice(0,10);
export function seedDates(moveDay){
  const n=date(moveDay);if(!Number.isFinite(n))throw Error("INVALID_BANGKOK_DAY");
  return [-DAY,0,DAY].map(v=>format(n+v));
}
export function historyCoverage({moveDay,today,requestedDay,certifiedD1Days=[],certifiedR2Days=[]}){
  const m=date(moveDay),n=date(today),q=date(requestedDay);
  if(![m,n,q].every(Number.isFinite)||n<m||!Array.isArray(certifiedD1Days)||!Array.isArray(certifiedR2Days))
    return "INVALID_SCOPE";
  // Previous day's seed is available only if explicitly certified. Older
  // dependency rows don't make pre-cutover history queryable as complete.
  if(q<m-DAY)return "NOT_MIGRATED";
  if(q>n)return q===n+DAY?"PLANNED_NOT_HISTORY":"OUT_OF_SCOPE";
  // Retain 7 completed calendar dates and the current day separately.
  // D1 authoritative only when completeness attested for the requested day.
  if(q>=n-7*DAY&&certifiedD1Days.includes(requestedDay))return "D1_CERTIFIED";
  if(q<m)return "SEED_NOT_CERTIFIED_OR_EXPIRED";
  if(q<n-7*DAY&&certifiedR2Days.includes(requestedDay))return "R2_CERTIFIED";
  return "COVERAGE_UNVERIFIED";
}
