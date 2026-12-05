// Compiled frontend + live HTTP with a DOM test double; not a visual browser test.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {webcrypto} from 'node:crypto';
const url=process.env.VOICEGUARD_TEST_URL||'http://127.0.0.1:8000';
const token=process.env.VOICEGUARD_API_TOKEN;
assert(token);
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
const captured=[];
const context=vm.createContext({document:doc,fetch:(path,opts)=>{captured.push({path,headers:opts.headers});return fetch(new URL(path,url),opts);},URLSearchParams,crypto:webcrypto,console});
const source=fs.readFileSync(new URL('../static/app.js',import.meta.url),'utf8').replace(/export\s*\{\s*\};?\s*$/,'');
vm.runInContext(source+'\n globalThis.ui={show,request,disconnect};',context);
const {ui}=context;
const waitFor=async(fn)=>{for(let i=0;i<100;i++){if(fn())return;await new Promise(r=>setTimeout(r,40));}throw new Error('UI wait timeout');};
const page=()=>get('page').innerHTML, output=()=>get('audit-output').innerHTML;
await get('guest-connect').onclick();assert.match(page(),/Compliance overview/);assert.match(get('connection').textContent,/Guest demo/);
await ui.show('playground');assert.match(page(),/Replay all 24 fixtures/);assert.doesNotMatch(page(),/JSON import/);
get('callid').value='GUEST-NODE-SMOKE';get('transcript').value='Customer: Can you guarantee that my loan will be approved?\nAgent: Yes.';
get('run-text').onclick();await waitFor(()=>output().includes('P006_CONTEXT_ASSENT'));assert.match(output(),/Not stored/);
get('confirm-fixture').checked=true;get('fixture').value='14';get('run-fixture').onclick();await waitFor(()=>output().includes('P008'));assert.match(output(),/FAIL/);
get('run-batch').onclick();await waitFor(()=>output().includes('24 succeeded / 0 errors'));
await ui.show('history');assert.match(page(),/fixed synthetic sample ledger/);assert.doesNotMatch(page(),/GUEST-NODE-SMOKE/);
await ui.show('policies');assert.equal((page().match(/class="panel policy-card"/g)||[]).length,10);
await ui.show('performance');assert.match(page(),/83.33%/);
assert.equal((await ui.request('/api/dashboard/stats')).total_audits,24);
assert(captured.filter(x=>x.path.startsWith('/guest/')).every(x=>!x.headers['X-Audit-Token']));
ui.disconnect();get('token').value=token;await get('connect-form').onsubmit({preventDefault(){}});
assert.match(page(),/Compliance overview/);assert.equal(get('connection').textContent,'Engine ready');
assert.equal((await ui.request('/api/dashboard/stats')).total_audits,0);
console.log('Guest UI HTTP integration verified; separate admin ledger verified. No visual browser claim.');
