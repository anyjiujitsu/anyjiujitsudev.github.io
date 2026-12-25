import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {timingSafeEqual} from 'node:crypto';
import {test} from 'node:test';

Object.defineProperty(crypto.subtle,'timingSafeEqual',{
  configurable:true,
  value:(a,b)=>timingSafeEqual(Buffer.from(a),Buffer.from(b))
});
const workerSource = readFileSync(new URL('../cloudflare/events-intake/worker.js', import.meta.url),'utf8');
const {default:worker} = await import('data:text/javascript;base64,' + Buffer.from(workerSource).toString('base64'));
const TOKEN = 'a'.repeat(64);
const HOST = 'https://anyjj-events-intake-dev.anynejiujitsu.workers.dev';
function fixture() {
  const url='https://www.instagram.com/p/Test123/';
  return {schema_version:'2.0',source:'instagram-via-muse',run_date:'2026-12-23',
    generated_at:'2026-12-23T22:17:00-05:00',counts:{approved:2},
    events:[
      {candidate_id:url,source_url:url,approval_status:'approved',approved_at:'2026-12-23T21:00:00-05:00',section:'match',category:'Open Mat',event_name:'Example event',city:null,state:null,caption:'Example caption'},
      {candidate_id:url+'|Example afternoon|2026-12-24',source_url:url,approval_status:'approved',section:'possible',event_date_text:'Tomorrow afternoon',media_type:null}
    ]};
}
function setup() {
  const data=new Map();
  return {data,env:{MUSE_WEBHOOK_TOKEN:TOKEN,EVENTS_INBOX:{
    async put(key,body,options) {
      assert.equal(options.onlyIf.get('If-None-Match'),'*');
      assert.equal(options.httpMetadata.contentType,'application/json');
      if(data.has(key)) return null;
      data.set(key,JSON.parse(body));
      return {key};
    }
  }}};
}
async function send(env,body=fixture(), options={}) {
  const {path='/v2/muse/approved',method='POST',token=TOKEN,contentType='application/json',origin=HOST,raw=false,headers={}}=options;
  const response=await worker.fetch(new Request(origin+path,{
    method,headers:{...(token===null?{}:{Authorization:'Bearer '+token}),'Content-Type':contentType,...headers},
    body:method==='POST'?(raw?body:JSON.stringify(body)):undefined
  }),env);
  return {status:response.status,body:await response.json(),headers:response.headers};
}
test('approved batch stores private evidence, including incomplete approved events',async()=>{
  const {env,data}=setup();
  const r=await send(env);
  assert.equal(r.status,201); assert.equal(r.body.duplicate,false); assert.equal(r.body.approved,2);
  const [key,record]=[...data][0];
  assert.match(key,/^approved\/v2\/[a-f0-9]{64}\.json$/);
  assert.equal(record.mode,'approved'); assert.equal(record.inbox_schema_version,2); assert.equal(r.body.stage,'received'); assert.equal(record.payload.events[0].state,null);
  assert.equal(record.payload.events[1].caption,null); assert.equal(record.payload.events[1].approved_at,null); assert.equal(record.payload.events[0].approval_status,'approved');
  assert.equal(r.headers.get('Cache-Control'),'no-store');
  assert.equal(r.body.payload,undefined);
});
test('reordered retry and changed generation time produce same immutable object',async()=>{
  const {env,data}=setup();
  const payload=fixture(); const first=await send(env,payload);
  const original=[...data.values()][0];
  payload.events.reverse(); payload.generated_at='2026-12-24T00:00:00-05:00';
  const retry=await send(env,payload);
  assert.equal(retry.status,200); assert.equal(retry.body.duplicate,true);
  assert.equal(retry.body.delivery_id,first.body.delivery_id); assert.equal(data.size,1);
  assert.deepEqual([...data.values()][0],original);
});
test('concurrent identical requests commit once',async()=>{
  const {env,data}=setup();
  const results=await Promise.all(Array.from({length:8},()=>send(env)));
  assert.equal(results.filter(r=>r.status===201).length,1);
  assert.equal(results.filter(r=>r.status===200).length,7); assert.equal(data.size,1);
});
test('changed data creates new batch while preserving candidate identity',async()=>{
  const {env,data}=setup();
  const payload=fixture();
  await send(env,payload); payload.events[0].city='Example City';
  await send(env,payload); assert.equal(data.size,2);
  assert.equal([...data.values()][0].payload.events[0].candidate_id,[...data.values()][1].payload.events[0].candidate_id);
});
test('test batch is isolated; previous candidate-export route and schema cannot write',async()=>{
  const {env,data}=setup(); const p=fixture(); p.schema_version='1.0';
  assert.equal((await send(env,p)).status,422);
  assert.equal((await send(env,p,{path:'/v2/muse/approved/test'})).status,422);
  assert.equal((await send(env,fixture(),{path:'/v1/muse'})).status,404);
  assert.equal(data.size,0);
  p.schema_version='2.0';
  const testResult=await send(env,p,{path:'/v2/muse/approved/test'});
  assert.equal(testResult.status,201); assert.equal(testResult.body.mode,'test');
  const realResult=await send(env,p);
  assert.equal(realResult.status,201); assert.equal(realResult.body.mode,'approved');
  assert.equal(data.size,2);
  assert.ok([...data.keys()].some(k=>k.startsWith('test/approved/v2/')));
  assert.ok([...data.keys()].some(k=>k.startsWith('approved/v2/')));
  assert.equal(testResult.body.delivery_id,realResult.body.delivery_id);
});
test('pending, declined, missing verdict, or mixed deliveries cannot write anything',async()=>{
  const {env,data}=setup();
  for(const verdict of ['declined','pending','possible','match','APPROVED',null,undefined]) {
    const p=fixture(); p.events[1].approval_status=verdict;
    for(const path of ['/v2/muse/approved','/v2/muse/approved/test']){
      const r=await send(env,p,{path});
      assert.equal(r.status,422); assert.equal(r.body.error,'event_not_approved');
    }
  }
  assert.equal(data.size,0);
});
test('legacy pre-approval envelope is never accepted, including on test endpoint',async()=>{
  const {env,data}=setup();
  const p={schema_version:'1.0-draft',source:'instagram-via-muse',run_date:'2026-12-23',generated_at:'2026-12-23T22:17:00-05:00',counts:{matched:1,possible:1},
    candidates:fixture().events.map(({approval_status,approved_at,...event})=>event)};
  for(const path of ['/v2/muse/approved','/v2/muse/approved/test']) assert.equal((await send(env,p,{path})).status,422);
  assert.equal(data.size,0);
});
test('authentication failures cannot write',async()=>{
  const {env,data}=setup();
  for (const token of [null,'b'.repeat(64),'a','a'.repeat(65)]) assert.equal((await send(env,fixture(),{token})).status,401);
  assert.equal(data.size,0);
});
test('fails closed without binding or valid token',async()=>{
  assert.equal((await send({})).status,503);
  const {env}=setup();
  assert.equal((await send({...env,MUSE_WEBHOOK_TOKEN:'bad'})).status,503);
  assert.equal((await send({...env,EVENTS_INBOX:undefined})).status,503);
});
test('no public reads, cross-environment host, or query strings',async()=>{
  const {env,data}=setup();
  assert.equal((await send(env,fixture(),{method:'GET'})).status,405);
  assert.equal((await send(env,fixture(),{path:'/approved/v2/x.json'})).status,404);
  assert.equal((await send(env,fixture(),{origin:'https://anyjj-events-intake-prod.anynejiujitsu.workers.dev'})).status,404);
  assert.equal((await send(env,fixture(),{path:'/v2/muse/approved?x=1'})).status,404);
  assert.equal(data.size,0);
});
test('authenticated ping is non-mutating',async()=>{
  const {env,data}=setup();
  assert.equal((await send(env,{}, {path:'/v2/ping'})).status,200);
  assert.equal((await send(env,{}, {path:'/v2/ping',token:null})).status,401);
  assert.equal(data.size,0);
});
test('strict JSON, content type, limits',async()=>{
  const {env,data}=setup();
  assert.equal((await send(env,fixture(),{contentType:'text/plain'})).status,415);
  assert.equal((await send(env,'{',{raw:true})).status,400);
  assert.equal((await send(env,'x'.repeat(1024*1024+1),{raw:true})).status,413);
  assert.equal((await send(env,fixture(),{headers:{'Content-Length':String(1024*1024+1)}})).status,413);
  assert.equal(data.size,0);
});
test('invalid source, counts, dates, IDs, fields and duplicates',async()=>{
  const {env,data}=setup();
  const mutations=[
    p=>p.source='other', p=>p.counts.approved=26, p=>p.run_date='2026-02-30',
    p=>p.generated_at='2026-12-23',p=>p.events[0].source_url='https://example.com/p/Test123/',
    p=>p.events[0].candidate_id='unstable-id',p=>p.events[1].candidate_id=p.events[0].candidate_id,
    p=>p.events[0].section='approved',p=>p.events[0].approved_at='not a date',p=>p.events[0].caption='<full caption text captured at scan time>',
    p=>p.events[0].post_created_at='<ISO timestamp captured at scan time>',
    p=>p.events[0].media_type='placeholder',p=>p.events[0].unknown='anything',
    p=>p.events[0].notes=42,p=>p.events[0].event_name='x'.repeat(513)
  ];
  for(const mutate of mutations){ const p=fixture();mutate(p);assert.equal((await send(env,p)).status,422); }
  assert.equal(data.size,0);
});
test('empty batch accepted as a receipt for a run with no approved events',async()=>{
  const {env,data}=setup(); const p=fixture();
  p.events=[]; p.counts={approved:0};
  const r=await send(env,p);assert.equal(r.status,201);assert.equal(r.body.approved,0);assert.equal(data.size,1);
});
test('storage failure returns retryable 503 rather than acknowledgement',async()=>{
  const {env}=setup();env.EVENTS_INBOX.put=async()=>{throw Error('storage failure')};
  const r=await send(env);assert.equal(r.status,503);assert.equal(r.body.ok,false);
});

test('queue opt-in emits only after durable approved R2 write',async()=>{
  const {env,data}=setup();const messages=[];
  env.EVENTS_AUTOMATION_ENABLED='true';
  env.EVENTS_TRIGGER_QUEUE={async send(message){
    assert.ok(data.has(message.object.key));
    messages.push(message);
  }};
  const r=await send(env);
  assert.equal(r.status,201);assert.equal(messages.length,1);
  assert.deepEqual(messages[0],{bucket:'anyjj-events-inbox-dev',action:'PutObject',object:{key:[...data.keys()][0]}});
  assert.equal((await send(env,fixture(),{path:'/v2/muse/approved/test'})).status,201);
  assert.equal((await send(env,{}, {path:'/v2/ping'})).status,200);
  assert.equal((await send(env,fixture(),{token:null})).status,401);
  assert.equal(messages.length,1);
});
test('queue failure retains immutable object and retry re-enqueues identical key',async()=>{
  const {env,data}=setup();const messages=[];
  env.EVENTS_AUTOMATION_ENABLED='true';
  env.EVENTS_TRIGGER_QUEUE={async send(){throw new Error('queue unavailable')}};
  const first=await send(env);
  assert.equal(first.status,503);assert.equal(data.size,1);
  const original=[...data.values()][0];
  env.EVENTS_TRIGGER_QUEUE={async send(m){messages.push(m)}};
  const retry=await send(env);
  assert.equal(retry.status,200);assert.equal(retry.body.duplicate,true);
  assert.equal(messages.length,1);assert.equal(data.size,1);
  assert.deepEqual([...data.values()][0],original);
});
test('missing queue binding fails retryably only on approved path when enabled',async()=>{
  const {env,data}=setup();env.EVENTS_AUTOMATION_ENABLED='true';
  assert.equal((await send(env)).status,503);assert.equal(data.size,1);
  assert.equal((await send(env,fixture(),{path:'/v2/muse/approved/test'})).status,201);
});
test('storage failure cannot enqueue and disabled producer never enqueues',async()=>{
  const {env}=setup();let requests=0;
  env.EVENTS_TRIGGER_QUEUE={async send(){requests++}};
  env.EVENTS_AUTOMATION_ENABLED='false';
  assert.equal((await send(env)).status,201);
  env.EVENTS_AUTOMATION_ENABLED='true';env.EVENTS_INBOX.put=async()=>{throw Error('write failed')};
  assert.equal((await send(env)).status,503);
  assert.equal(requests,0);
});
