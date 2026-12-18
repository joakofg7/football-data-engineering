// Lightweight JavaScript smoke test; tests state and filtering with a minimal DOM,
// not browser layout or actual download integration.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.resolve(__dirname,'..');
class Element {
  constructor(tag){this.tagName=tag;this.children=[];this.value='';this.textContent='';this.className='';this.style={};this.events={};this.attributes={};this.dataset={};}
  append(...nodes){this.children.push(...nodes)}
  replaceChildren(...nodes){this.children=nodes;if(this.tagName==='select')this.value=nodes[0]?.value??''}
  setAttribute(k,v){this.attributes[k]=v}
  addEventListener(k,v){this.events[k]=v}
  click(){this.events.click?.()}
  dispatch(k){this.events[k]?.()}
}
const keys=['season','team','round','query','lang','kpis','goalsChart','standings','checks','provenance','count','fixtures','export'];
const nodes=Object.fromEntries(keys.map(k=>[k,new Element(['season','team','round'].includes(k)?'select':'div')]));
const document={getElementById:k=>nodes[k],createElement:k=>new Element(k),querySelectorAll:()=>[],documentElement:{},querySelector:()=>new Element('main')};
let blob;
const ctx={window:{},document,location:{search:''},URLSearchParams,URL:{createObjectURL:v=>{blob=v;return 'blob:test'},revokeObjectURL:()=>{}},Blob,setTimeout:()=>{},console,Intl};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync(path.join(root,'output/data.js'),'utf8'),ctx);
const match=fs.readFileSync(path.join(root,'index.html'),'utf8').match(/<script>([\s\S]*?)<\/script>/);
vm.runInContext(match[1],ctx);
assert.equal(nodes.standings.children.length,18);
assert.equal(nodes.fixtures.children.length,306);
assert.equal(nodes.checks.children.length,7);
assert.equal(nodes.season.value,2024);
nodes.season.value='2023';nodes.season.dispatch('change');
assert.equal(nodes.kpis.children[2].children[0].textContent,'985');
nodes.round.value='1';nodes.round.dispatch('change');assert.equal(nodes.fixtures.children.length,9);
nodes.team.value='FC Bayern München';nodes.team.dispatch('change');assert.equal(nodes.fixtures.children.length,1);
nodes.export.click();assert(blob instanceof Blob);
nodes.query.value='nonexistent';nodes.query.dispatch('input');assert.equal(nodes.export.disabled,true);
nodes.query.value='';nodes.query.dispatch('input');nodes.lang.click();assert.equal(document.documentElement.lang,'es');
assert.equal(nodes.count.textContent,'1 registro');
(async()=>{const text=await blob.text();assert.equal(text.split('\r\n').length,2);console.log('JavaScript smoke test passed: season selection, table, filters, CSV payload, empty state and language. Browser layout not covered.')})().catch(err=>{console.error(err);process.exitCode=1});
