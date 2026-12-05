// Execute the compiled UI against the real HTTP server using a minimal DOM test double.
// This is deliberately NOT a browser/layout test. No external npm dependency.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
const url=process.env.VOICEGUARD_TEST_URL||'http://127.0.0.1:8000';
const token=process.env.VOICEGUARD_API_TOKEN;
assert(token,'Set VOICEGUARD_API_TOKEN. Use a fresh demo DB.');
const nodes=new Map();
class Element {
  constructor(id){this.id=id;this.value='';this.checked=false;this.hidden=false;this.disabled=false;this.textContent='';this._html='';this.dataset={};this.attrs={};}
  set innerHTML(html){this._html=html;for(const match of html.matchAll(/id="([\w-]+)"/g))get(match[1]);}
  get innerHTML(){return this._html;}
  setAttribute(k,v){this.attrs[k]=v;} removeAttribute(k){delete this.attrs[k];}
  querySelectorAll(){return [...nodes.values()].filter(e=>e.id.startsWith('run-'));}
}
const get=id=>{if(!nodes.has(id))nodes.set(id,new Element(id));return nodes.get(id);};
const doc={getElementById:get,querySelectorAll:()=>[],addEventListener:()=>{}};
const context=vm.createContext({document:doc,fetch:(path,opts)=>fetch(new URL(path,url),opts),URLSearchParams,crypto:webcrypto,console});
const source=fs.readFileSync(new URL('../static/app.js',import.meta.url),'utf8').replace(/export\s*\{\s*\};?\s*$/,'');
vm.runInContext(source+'\n globalThis.ui={show,request,disconnect,esc,findings,explain};',context);
const {ui}=context;
const waitFor=async(fn)=>{for(let i=0;i<100;i++){if(fn())return;await new Promise(r=>setTimeout(r,40));}throw new Error('UI wait timeout');};
const submit=()=>get('connect-form').onsubmit({preventDefault(){}});
const click=(id)=>get(id).onclick();
const page=()=>get('page').innerHTML, output=()=>get('audit-output').innerHTML;
get('token').value='wrong';await submit();assert.match(get('notice').textContent,/Token rejected/);
get('token').value=token;await submit();assert.match(page(),/Compliance overview/);assert.equal(get('token').value,'');
assert.equal(ui.esc('<script>alert(1)</script>'),'&lt;script&gt;alert(1)&lt;/script&gt;');
await ui.show('playground');assert.match(page(),/Audit all 24 fixtures/);
get('callid').value='UI-NODE-SMOKE';get('transcript').value='Customer: Can you guarantee that my loan will be approved?\nAgent: Yes.';
click('run-text');await waitFor(()=>output().includes('P006_CONTEXT_ASSENT'));assert.match(output(),/REVIEW REQUIRED/);
click('run-text');await waitFor(()=>output().includes('Existing result reused'));
get('transcript').value='Agent: Hello, how may I assist you today?';click('run-text');await waitFor(()=>output().includes('different content'));
click('run-fixture');await waitFor(()=>output().includes('Confirm the synthetic'));
get('confirm-fixture').checked=true;get('fixture').value='14';click('run-fixture');await waitFor(()=>output().includes('P008'));assert.match(output(),/FAIL/);
click('run-batch');await waitFor(()=>output().includes('24 succeeded / 0 errors'));
click('run-batch');await waitFor(()=>output().includes('24 succeeded / 0 errors'));
get('confirm-file').checked=true;get('json-file').files=[{size:29,text:async()=>'{"call_id":"A","call_id":"B"}'}];click('run-file');await waitFor(()=>output().includes('INVALID_JSON'));
await ui.show('history');assert.match(page(),/Audit history/);assert.equal((page().match(/data-audit=/g)||[]).length,20);
click('next');await waitFor(()=>page().includes('Page 2'));assert.equal((page().match(/data-audit=/g)||[]).length,5);
click('previous');await waitFor(()=>page().includes('Page 1'));
get('status-filter').value='FAIL';get('policy-filter').value='P008';click('apply-filter');await waitFor(()=>page().includes('CP5-escalation-missing'));assert.equal((page().match(/data-audit=/g)||[]).length,1);
await ui.show('policies');assert.equal((page().match(/class="panel policy-card"/g)||[]).length,10);
await ui.show('performance');assert.match(page(),/83.33%/);assert.match(page(),/100,000/);assert.match(page(),/Checkpoint 4/);
const stats=await ui.request('/api/dashboard/stats');assert.equal(stats.total_audits,25);assert.equal(stats.unique_calls,25);
const worker=await ui.request('/api/processing/stats');assert.equal(worker.reused,26);assert.equal(worker.failed,1); // one deliberate ID conflict
ui.disconnect();assert.equal(page(),'');assert.equal(get('connection').textContent,'Not connected');
console.log(JSON.stringify({verified:true,scope:'Compiled JS + DOM test double + live HTTP; no browser layout',saved_audits:stats.total_audits,reused:worker.reused,deliberate_conflict:worker.failed},null,2));
