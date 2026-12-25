// ANY DEV only. Authenticated, private, append-only Muse approved-event intake.
// No GitHub credentials, publication, external fetches, or public read routes.
// Optional direct Queue notification after a durable approved-only write.
const HOST = 'anyjj-events-intake-dev.anynejiujitsu.workers.dev';
const SOURCE = 'instagram-via-muse';
const LIMIT = 1024 * 1024;
const MAX_EVENTS = 500;
const encoder = new TextEncoder();
const fields = {
  category: 128, event_name: 512, host_name: 512, instagram_handle: 128,
  city: 128, state: 128, event_date_text: 512, open_to_all: 128,
  notes: 8192, scraped_from: 512, caption: 32768,
  post_created_at: 64, media_type: 32, approved_at: 64
};
const owns = (obj, key) => Object.prototype.hasOwnProperty.call(obj, key);
const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
function response(status, data) {
  return new Response(JSON.stringify(data), {status, headers: {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'
  }});
}
class Invalid extends Error {
  constructor(code, status = 422) { super(code); this.status = status; }
}
function invalid(code, status) { throw new Invalid(code, status); }
function checkKeys(value, allowed, label) {
  if (!object(value) || Object.keys(value).some(k => !allowed.includes(k))) invalid(label);
}
function bounded(value, limit, label, nullable = false) {
  if (nullable && value == null) return null;
  if (typeof value !== 'string' || value.length > limit || (!nullable && !value.trim())) invalid(label);
  return value;
}
function validDate(s) {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const d = new Date(s + 'T00:00:00.000Z');
  return Number.isFinite(+d) && d.toISOString().slice(0,10) === s;
}
function validTimestamp(s) {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})$/.test(s)) return false;
  return validDate(s.slice(0,10)) && Number.isFinite(Date.parse(s)) &&
    Number(s.slice(11,13)) < 24 && Number(s.slice(14,16)) < 60 && Number(s.slice(17,19)) < 60;
}
function normalize(value) {
  checkKeys(value, ['schema_version','source','run_date','generated_at','counts','events'], 'invalid_envelope');
  if (value.schema_version !== '2.0') invalid('unsupported_schema');
  if (value.source !== SOURCE) invalid('invalid_source');
  if (!validDate(value.run_date)) invalid('invalid_run_date');
  if (!validTimestamp(value.generated_at)) invalid('invalid_generated_at');
  checkKeys(value.counts, ['approved'], 'invalid_counts');
  const {approved} = value.counts;
  if (!Number.isInteger(approved) || approved < 0 || approved > MAX_EVENTS) invalid('invalid_counts');
  if (!Array.isArray(value.events) || value.events.length > MAX_EVENTS) invalid('invalid_events');
  if (approved !== value.events.length) invalid('counts_do_not_match_events');
  const seen = new Set();
  const events = value.events.map(c => {
    checkKeys(c, ['candidate_id','approval_status','section','source_url',...Object.keys(fields)], 'invalid_event_fields');
    // Reject the entire delivery if any item is unapproved, missing its verdict, or malformed.
    // The authenticated Muse sender is the authority for user verdicts.
    if (c.approval_status !== 'approved') invalid('event_not_approved');
    const candidate_id = bounded(c.candidate_id, 2048, 'invalid_candidate_id');
    const source_url = bounded(c.source_url, 512, 'invalid_source_url');
    if (!/^https:\/\/www\.instagram\.com\/(?:p|reel|tv)\/[A-Za-z0-9_-]+\/$/.test(source_url)) invalid('invalid_source_url');
    if (candidate_id !== source_url && !(candidate_id.startsWith(source_url + '|') && candidate_id.slice(source_url.length + 1).trim())) invalid('invalid_candidate_id');
    if (seen.has(candidate_id)) invalid('duplicate_candidate_id');
    seen.add(candidate_id);
    const section = c.section ?? null;
    if (section !== null && section !== 'match' && section !== 'possible') invalid('invalid_section');
    const normalized = {candidate_id, approval_status:'approved', section, source_url};
    for (const [key, size] of Object.entries(fields)) {
      normalized[key] = bounded(owns(c,key) ? c[key] : null, size, 'invalid_' + key, true);
    }
    if (normalized.approved_at !== null && !validTimestamp(normalized.approved_at)) invalid('invalid_approved_at');
    if (normalized.post_created_at !== null && !validTimestamp(normalized.post_created_at)) invalid('invalid_post_created_at');
    if (normalized.media_type !== null && !['image','video','carousel','reel'].includes(normalized.media_type)) invalid('invalid_media_type');
    if (normalized.caption !== null && /^<full caption text captured at scan time/i.test(normalized.caption)) invalid('placeholder_caption');
    return normalized;
  });
  events.sort((a,b) => a.candidate_id < b.candidate_id ? -1 : a.candidate_id > b.candidate_id ? 1 : 0);
  return {schema_version:'2.0', source:SOURCE, run_date:value.run_date,
    generated_at:value.generated_at, counts:{approved}, events};
}
async function digest(value) {
  return await crypto.subtle.digest('SHA-256', encoder.encode(value));
}
async function authorized(request, token) {
  const auth = request.headers.get('Authorization') || '';
  if (auth.length !== 71 || !auth.startsWith('Bearer ')) return false;
  const [a,b] = await Promise.all([digest(auth.slice(7)), digest(token)]);
  return crypto.subtle.timingSafeEqual(a,b);
}
async function readBody(request) {
  const contentLength = request.headers.get('Content-Length');
  if (contentLength && (!/^\d+$/.test(contentLength) || Number(contentLength) > LIMIT)) invalid('payload_too_large',413);
  if (!request.body) invalid('invalid_json',400);
  const reader = request.body.getReader();
  const chunks = [];
  let total = 0;
  try {
    for (;;) {
      const {value,done} = await reader.read();
      if (done) break;
      total += value.byteLength;
      if (total > LIMIT) { await reader.cancel().catch(() => {}); invalid('payload_too_large',413); }
      chunks.push(value);
    }
  } finally { reader.releaseLock(); }
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk,offset); offset += chunk.byteLength; }
  try { return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)); }
  catch { invalid('invalid_json',400); }
}
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const test = url.pathname === '/v2/muse/approved/test';
    const ping = url.pathname === '/v2/ping';
    if (url.hostname !== HOST || !(test || ping || url.pathname === '/v2/muse/approved') || url.search) return response(404,{ok:false,error:'not_found'});
    if (request.method !== 'POST') return response(405,{ok:false,error:'method_not_allowed'});
    if (!/^[a-f0-9]{64}$/.test(env.MUSE_WEBHOOK_TOKEN || '') || !env.EVENTS_INBOX || typeof env.EVENTS_INBOX.put !== 'function') {
      return response(503,{ok:false,error:'not_configured'});
    }
    try {
      if (!await authorized(request, env.MUSE_WEBHOOK_TOKEN)) return response(401,{ok:false,error:'unauthorized'});
      if (ping) return response(200,{ok:true,environment:'dev',mode:'ping'});
      if (!/^application\/json(?:\s*;\s*charset\s*=\s*"?utf-8"?)?$/i.test((request.headers.get('Content-Type') || '').trim())) return response(415,{ok:false,error:'unsupported_media_type'});
      const payload = normalize(await readBody(request));
      // Ignore delivery timestamp when hashing. Never overwrite a previously accepted batch.
      const {generated_at,...identity} = payload;
      const hash = Array.from(new Uint8Array(await digest(JSON.stringify(identity))), b => b.toString(16).padStart(2,'0')).join('');
      const mode = test ? 'test' : 'approved';
      const key = (test ? 'test/approved/v2/' : 'approved/v2/') + hash + '.json';
      const record = {
        inbox_schema_version:2, environment:'dev', mode, delivery_id:hash,
        received_at:new Date().toISOString(), payload
      };
      const stored = await env.EVENTS_INBOX.put(key, JSON.stringify(record), {
        onlyIf:new Headers({'If-None-Match':'*'}),
        httpMetadata:{contentType:'application/json'}
      });
      const duplicate = stored === null;
      if (!test && env.EVENTS_AUTOMATION_ENABLED === 'true') {
        // Await the queue write rather than acknowledging before it succeeds.
        // Identical retries enqueue the same key again so a previously failed
        // queue write can recover. The consumer collapses duplicate keys and
        // ignores keys already archived; the Git ledger protects the CSV.
        // Any queue failure returns retryable 503, with the R2 object intact.
        if (!env.EVENTS_TRIGGER_QUEUE || typeof env.EVENTS_TRIGGER_QUEUE.send !== 'function') {
          throw new Error('Missing DEV events queue binding');
        }
        await env.EVENTS_TRIGGER_QUEUE.send({
          bucket:'anyjj-events-inbox-dev',
          action:'PutObject',
          object:{key}
        });
      }
      return response(duplicate ? 200 : 201,{ok:true,environment:'dev',mode,delivery_id:hash,approved:payload.events.length,stage:'received',duplicate});
    } catch(error) {
      if (error instanceof Invalid) return response(error.status,{ok:false,error:error.message});
      // Don't log raw submission, authentication headers, or exception fields.
      console.error('Muse intake failed');
      return response(503,{ok:false,error:'temporarily_unavailable'});
    }
  }
};
