// Run with Node 18+: verify token refresh cannot reroute a write to another brand.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const source = fs.readFileSync(require('node:path').join(__dirname, '../static/app.js'), 'utf8');
const api = source.slice(source.indexOf('async function api('), source.indexOf('function setOffline('));
(async () => {
  const requests = [];
  const context = vm.createContext({activeBrand:'source',token:'old',setOffline(){},
    async session(){context.activeBrand='target';context.token='new';},
    async fetch(url,options){requests.push(options);return {status:requests.length===1?403:200,ok:requests.length>1,async json(){return {ok:true};}};}});
  vm.runInContext(api,context);
  await context.api('brief',{brief:{name:'source only'}});
  assert.equal(requests.length,2);
  assert.equal(requests[0].headers['X-Studio-Brand'],'source');
  assert.equal(requests[1].headers['X-Studio-Brand'],'source');
  assert.equal(requests[1].headers['X-Studio-Token'],'new');
  console.log('Token retry preserves the original brand destination.');
})().catch(e=>{console.error(e);process.exitCode=1;});
