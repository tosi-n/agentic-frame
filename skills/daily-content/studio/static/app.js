'use strict';
const $ = (q, root = document) => root.querySelector(q);
const $$ = (q, root = document) => [...root.querySelectorAll(q)];
let state, token, shortlist = false, shelf = 'organic', view = 'library', selected = new Set(), detailId, adaptIds = [], toastTimer, briefDirty = false, planDirty = false, adPlanDirty = false;
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = n => n == null ? '—' : new Intl.NumberFormat('en', {notation:'compact', maximumFractionDigits:1}).format(n);
const money = micro => '$' + ((micro || 0) / 1e6).toFixed(3);
const date = value => value ? new Date(value).toLocaleDateString(undefined, {month:'short', day:'numeric'}) : 'Date unknown';
const safeHTTPS = value => {try {const u = new URL(value); return u.protocol === 'https:' && !u.username && !u.password ? u.href : '';} catch {return '';}};
const allReferences = () => [...state.posts, ...(state.ads || [])];
const isAd = p => p.platform === 'meta';
const canonical = value => JSON.stringify(value, (k,v) => v && typeof v==='object' && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort(([a],[b])=>a.localeCompare(b))) : v);
const tags = values => values.filter(Boolean).map(v => `<span class="tag">${escapeHTML(v)}</span>`).join('');
function toast(message) {$('#toast').textContent = message; $('#toast').hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => $('#toast').hidden = true, 6500);}
async function api(action, body) {
  const response = await fetch('/api/' + action, {method:body === undefined ? 'GET' : 'POST', headers:{'X-Studio-Token':token, ...(body === undefined ? {} : {'Content-Type':'application/json'})}, ...(body === undefined ? {} : {body:JSON.stringify(body)})});
  const result = await response.json(); if (!response.ok) throw new Error(result.error || 'Request failed'); return result;
}
async function action(name, body = {}, message = 'Saved') {try {const result = await api(name, body); await refresh(); toast(message); return result;} catch (e) {toast(e.message); return null;}}
function switchView(name) {view = name; $$('.view').forEach(el => el.hidden = el.id !== name + '-view'); $$('nav button').forEach(el => el.classList.toggle('active', el.dataset.view === name)); if (name === 'brief' && !briefDirty) renderBrief(); if (name === 'search') {if(!planDirty)renderPlan();if(!adPlanDirty)renderAdPlan();} if (name === 'production') renderJobs(); window.scrollTo({top:0, behavior:'instant'});}
function briefValue(key) {const v = state.brief[key]; return typeof v === 'object' && v !== null && !Array.isArray(v) ? v.value || '' : v || '';}
function renderBrief() {
  const form = $('#brief-form');
  ['name','identity','audience','goal','positioning','constraints'].forEach(key => form.elements[key].value = briefValue(key) || (key === 'identity' ? 'unknown' : ''));
  const sources = state.brief.sources || []; form.elements.sources.value = sources.map(s => typeof s === 'string' ? s : s.url).join('\n');
  const evidence = state.brief.evidence || [];
  $('#brief-evidence').innerHTML = evidence.length ? '<div class="eyebrow">OBSERVED, INFERRED & STILL UNKNOWN</div>' + evidence.map(e => `<div class="evidence-row"><b>${escapeHTML(e.field)} · ${escapeHTML(e.kind)}${e.confidence ? ' · ' + escapeHTML(e.confidence) + ' confidence' : ''}</b>${escapeHTML(e.text)}<br>${(e.sources || []).map(s => safeHTTPS(s) ? `<a href="${escapeHTML(safeHTTPS(s))}" target="_blank" rel="noopener noreferrer">Source ↗</a>` : '').join('')}</div>`).join('') : '';
}
function readBrief() {
  const values = Object.fromEntries(new FormData($('#brief-form')));
  values.sources = values.sources.split('\n').map(v => v.trim()).filter(Boolean);
  for (const url of values.sources) if (!safeHTTPS(url)) throw new Error('Use complete HTTPS website and social URLs');
  const evidence = (state.brief.evidence || []).filter(e => values[e.field] === briefValue(e.field));
  return {...values, evidence};
}
function renderPlan() {
  const plan = state.plan; $('#plan-empty').hidden = !!plan; $('#plan-form').hidden = !plan;
  if (!plan) return;
  const form = $('#plan-form');
  ['audience','goal','date_range','max_posts'].forEach(k => form.elements[k].value = plan[k]);
  ['categories','industries','segments','keywords','platforms'].forEach(k => form.elements[k].value = plan[k].join(', '));
  form.elements.budget.value = plan.budget_micro_usd / 1e6;
  $('#request-summary').textContent = `${plan.requests.length} explicit requests · up to ${plan.max_posts} posts · ${money(plan.requests.reduce((n,r) => n + r.max_cost_micro_usd, 0))} maximum planned calls · ${money(plan.budget_micro_usd)} total ceiling`;
  $('#request-details').textContent = JSON.stringify(plan.requests, null, 2);
  const approved = state.approval && !state.approval.used;
  $('#approve-plan').disabled = !plan.requests.length || approved;
  $('#run-search').disabled = !approved || !state.connections.treg || state.jobs.some(j => ['queued','running'].includes(j.status));
  $('#approval-status').textContent = approved ? 'Approved for one run' : state.approval?.used ? 'Previous approval used. Review before another run.' : 'Awaiting your approval';
  $('#run-history').innerHTML = state.runs.slice().reverse().map(r => `<div class="notice">${escapeHTML(r.status)} · ${(r.posts || r.ads || []).length} ${r.kind==='ads'?'ads':'posts'}${r.kind==='ads'?'':' · reported cost '+money(r.cost_micro_usd)}<br>${escapeHTML(r.gaps.join('; '))}</div>`).join('');
}
function readPlan() {
  const values = Object.fromEntries(new FormData($('#plan-form')));
  ['categories','industries','segments','keywords','platforms'].forEach(k => values[k] = values[k].split(',').map(s => s.trim()).filter(Boolean));
  values.max_posts = Number(values.max_posts); values.budget_micro_usd = Math.round(Number(values.budget) * 1e6); delete values.budget;
  return {...state.plan, ...values};
}
function syncFilters() {
  for (const [key, label] of [['category','categories'],['industry','industries'],['segment','segments'],['format','formats'],['advertiser','advertisers'],['country','countries']]) {
    const element = $('#' + key), value = element.value;
    element.innerHTML = `<option value="">All ${label}</option>` + [...new Set(allReferences().map(p => key==='advertiser' ? isAd(p) ? p.creator : '' : p[key]).filter(Boolean))].sort().map(v => `<option value="${escapeHTML(v)}">${escapeHTML(v)}</option>`).join('');
    if ([...element.options].some(o => o.value === value)) element.value = value;
  }
}
function filteredPosts() {
  const query = $('#query').value.toLowerCase();
  const posts = allReferences().filter(p => (shortlist ? p.saved : shelf==='ads' ? isAd(p) : !isAd(p)&&p.distribution!=='paid') &&
    ['platform','category','industry','segment','format','publisher','distribution'].every(k => !$('#'+k).value || p[k] === $('#'+k).value) &&
    (!$('#advertiser').value || p.creator === $('#advertiser').value) && (!$('#country').value || p.country === $('#country').value) &&
    (!$('#ad-status').value || isAd(p) && ($('#ad-status').value==='unknown' ? p.active==null : p.active===($('#ad-status').value==='active'))) &&
    [p.title,p.creator,p.fit,p.pattern,p.category,p.segment,p.industry].join(' ').toLowerCase().includes(query));
  const sort = $('#sort').value;
  const metric = p => sort === 'newest' ? (isAd(p) ? p.performance.observed_at ? Date.parse(p.performance.observed_at) : null : p.published_at ? Date.parse(p.published_at) : null) : p.performance[sort];
  posts.sort((a,b) => {const av=metric(a),bv=metric(b); return av == null ? bv == null ? a.id.localeCompare(b.id) : 1 : bv == null ? -1 : bv-av;});
  return posts;
}
function renderCards() {
  const posts = filteredPosts(), adsView=shelf==='ads'&&!shortlist;
  $('#post-count').textContent = allReferences().length; $('#nav-count').textContent = allReferences().length;
  $('#breakout-count').textContent = adsView ? state.ads.filter(p=>p.active===true).length : state.posts.filter(p=>p.distribution!=='paid'&&p.performance.multiple>1).length;
  $('#metric-label').textContent = adsView ? 'ads observed active' : 'organic posts above baseline';
  $('#saved-count').textContent = allReferences().filter(p=>p.saved).length;
  $('#result-count').textContent = `${posts.length} references · ${shortlist?'saved organic + ads':adsView?'Meta ads · AdRadar evidence':'organic + distribution-unverified posts'}`;
  $('#empty').hidden = allReferences().length>0;
  $('#all-posts').classList.toggle('selected',!shortlist&&shelf==='organic'); $('#ad-posts').classList.toggle('selected',adsView); $('#saved-posts').classList.toggle('selected',shortlist);
  ['advertiser','country','ad-status'].forEach(id=>$('#'+id).hidden=!adsView&&!shortlist);
  $('#distribution').hidden=adsView; $('#publisher').hidden=adsView;
  for(const option of $('#sort').options) option.disabled=adsView?['views','multiple','views_per_hour'].includes(option.value):!shortlist&&option.value==='days_since_start';
  $('#cards').innerHTML = posts.map(p => {
    const m=p.performance, thumb=safeHTTPS(p.thumbnail), ad=isAd(p);
    const metricHTML=ad?`<div>${fmt(m.days_since_start)}<small>DAYS SINCE START</small></div><div>${p.active==null?'Unknown':p.active?'Active':'Inactive'}<small>AT COLLECTION</small></div>`:`<div>${fmt(m.views)}<small>VIEWS</small></div><div>${fmt(m.views_per_hour)}<small>VIEWS / HOUR</small></div>`;
    return `<article class="card"><div class="cover">${thumb ? `<img src="${escapeHTML(thumb)}" alt="${escapeHTML(p.title || 'Reference thumbnail')}" loading="lazy" referrerpolicy="no-referrer">` : `<div class="fallback">${escapeHTML(p.title || 'A new perspective.')}</div>`}<button class="open-cover" data-open="${escapeHTML(p.id)}" aria-label="Preview ${escapeHTML(p.title)}"><span class="play-icon">▶</span></button>${ad?'<span class="badge">META AD</span>':m.multiple!=null?`<span class="badge">${m.multiple.toFixed(1)}× usual views</span>`:''}<button class="save ${p.saved ? 'saved' : ''}" data-save="${escapeHTML(p.id)}" aria-label="${p.saved ? 'Unsave' : 'Save'} ${escapeHTML(p.title)}" aria-pressed="${!!p.saved}">${p.saved ? '★' : '☆'}</button></div><div class="card-body"><div class="card-top"><span>${ad?'META AD':escapeHTML(p.platform)}</span><span>${escapeHTML(p.format || 'Format unknown')}</span></div><h3><button data-open="${escapeHTML(p.id)}">${escapeHTML(p.title || 'Untitled reference')}</button></h3><div class="creator">${escapeHTML(p.creator || 'Creator unknown')} · ${ad?'Collected '+date(m.observed_at):date(p.published_at)}</div><div class="metrics">${metricHTML}</div><div class="card-bottom"><span>${ad?'Paid · '+escapeHTML(p.country||'country unknown'):p.distribution==='organic'?'Organic':'Distribution unverified'}</span><label><input type="checkbox" data-select="${escapeHTML(p.id)}" ${selected.has(p.id) ? 'checked' : ''}> Select</label></div></div></article>`;
  }).join('');
  if (!posts.length && $('#empty').hidden) $('#cards').innerHTML = `<div class="empty-filter">${adsView?'No Meta ads yet. Import an AdRadar export or approve an ad search.':'No references match these filters.'}</div>`;
  $$('.cover img').forEach(img => img.addEventListener('error', () => {const fallback=document.createElement('div'); fallback.className='fallback'; fallback.textContent='Preview unavailable'; img.replaceWith(fallback);}, {once:true}));
  renderSelection();
}
function renderSelection() {$('#selection-bar').hidden = !selected.size; $('#selection-count').textContent = `${selected.size} reference${selected.size === 1 ? '' : 's'} selected`;}
function openDetail(id) {
  const p=allReferences().find(p=>p.id===id); if(!p) return; detailId=id;
  const m=p.performance;
  if(isAd(p))return openAdDetail(p);
  $('#detail-content').innerHTML = `<div class="detail-grid"><div><div class="embed-container" id="embed"><button class="primary" id="load-embed">Load platform preview ▶</button><span class="small">Loads content from ${escapeHTML(p.platform)}.</span></div><a class="source-link" href="${escapeHTML(p.url)}" target="_blank" rel="noopener noreferrer">Open original post ↗</a><p class="small">If embedding is unavailable, use the original post. Platform restrictions and removed posts can prevent playback.</p></div><div class="detail-copy"><div class="eyebrow">${escapeHTML(p.platform)} / ${escapeHTML(p.creator)}</div><h2>${escapeHTML(p.title)}</h2><p class="meta">${date(p.published_at)} · ${p.distribution === 'organic' ? 'Organic' : 'Distribution unverified'}</p>${tags([p.category,p.industry,p.segment,p.format])}<div class="detail-metrics"><div><strong>${fmt(m.views)}</strong><small>views</small></div><div><strong>${m.multiple == null ? '—' : m.multiple.toFixed(1)+'×'}</strong><small>creator baseline</small></div><div><strong>${fmt(m.views_per_hour)}</strong><small>views / hour</small></div></div><p class="small">${escapeHTML(m.caveat || 'Growth measured across ' + m.interval.join(' → '))}</p><h4>Why it fits</h4><p>${escapeHTML(p.fit || 'Not analyzed yet. Run Analyze fit against your brief.')}</p><h4>The transferable pattern</h4><p>${escapeHTML(p.pattern || 'Not analyzed yet.')}</p><button class="primary" id="adapt-one">Adapt for me ↗</button><details><summary>Evidence & observations</summary><pre>${escapeHTML(JSON.stringify({evidence:p.evidence,baseline:p.baseline,snapshots:p.snapshots},null,2))}</pre></details></div></div>`;
  $('#load-embed').onclick=()=>loadEmbed(p);
  $('#adapt-one').onclick=()=>{$('#detail-dialog').close(); openAdapt([p.id]);};
  $('#detail-dialog').showModal();
}
function loadEmbed(p) {
  const container=$('#embed'); container.replaceChildren();
  if(p.platform==='tiktok') {
    const id=p.id.split(':')[1]; if(!/^\d+$/.test(id)) return;
    const iframe=document.createElement('iframe'); iframe.src=`https://www.tiktok.com/player/v1/${id}?autoplay=0&controls=1`; iframe.title='TikTok original post'; iframe.allow='fullscreen'; iframe.referrerPolicy='no-referrer'; container.append(iframe);
  } else {
    const quote=document.createElement('blockquote'); quote.className='instagram-media'; quote.dataset.instgrmPermalink=p.url; quote.dataset.instgrmVersion='14';
    const link=document.createElement('a'); link.href=p.url; link.textContent='View original on Instagram'; link.target='_blank'; link.rel='noopener noreferrer'; quote.append(link); container.append(quote);
    if(window.instgrm) window.instgrm.Embeds.process();
    else if(!$('#instagram-script')) {const script=document.createElement('script'); script.id='instagram-script'; script.src='https://www.instagram.com/embed.js'; script.async=true; document.body.append(script);}
  }
}
function openAdapt(ids, instructions='') {
  adaptIds=ids; $('#adapt-context').textContent=`${ids.length} reference${ids.length===1?'':'s'} · ${briefValue('name') || 'your saved brief'}`;
  const routes=['video-edit','hyperframes','tesseract-motion','post-to-video','static-ads','ugc-video','dreamina-canvas-cli'].filter(r=>state.connections.skills[r]).map(r=>[r,true]);
  $('#production-route').innerHTML=routes.map(([r])=>`<option value="${r}">${r}</option>`).join('');
  $('#production-instructions').value=instructions; $('#adapt-dialog').showModal();
}
function renderJobs() {
  $('#job-count').textContent=state.jobs.filter(j=>['running','queued'].includes(j.status)).length;
  $('#jobs').innerHTML=state.jobs.length ? state.jobs.slice().reverse().map(j=>`<article class="job"><div class="job-head"><span>${escapeHTML(j.kind)}</span><span class="status ${escapeHTML(j.status)}">${escapeHTML(j.status.replaceAll('_',' '))}</span><span>${date(j.created_at)}</span></div><p>${escapeHTML(j.summary || 'Waiting to start')}</p>${j.artifacts.map(a=>`<div class="artifact">${/\.(mp4|webm)$/i.test(a.path)?`<video src="${escapeHTML(a.url)}" controls preload="metadata"></video>`:/\.(png|jpg|jpeg|webp)$/i.test(a.path)?`<img src="${escapeHTML(a.url)}" alt="${escapeHTML(a.label)}">`:/\.(mp3|wav)$/i.test(a.path)?`<audio src="${escapeHTML(a.url)}" controls></audio>`:''}<a href="${escapeHTML(a.url)}" download>${escapeHTML(a.label)} ↓</a></div>`).join('')}${j.kind==='produce'&&!['queued','running'].includes(j.status)?`<button class="secondary" data-revise="${escapeHTML(j.id)}">Request a revision ↗</button>`:''}<details><summary>Job reference</summary><p>${escapeHTML(j.id)}</p></details></article>`).join('') : '<div class="notice">Your production queue is clear. Select a reference in the library and choose “Adapt for me.” Research jobs also appear here.</div>';
}
async function refresh() {
  const next=await api('state');
  if(state && JSON.stringify(next)===JSON.stringify(state)) return;
  state=next;
  $('#workspace-name').textContent=briefValue('name')||'Your next chapter';
  $('#treg-status').textContent=state.connections.treg?'Treg · configured':'Treg · connection needed'; $('#treg-dot').classList.toggle('connected',state.connections.treg);
  $('#agent-status').textContent=state.connections.agent?'Agent · enabled':'Agent · not enabled'; $('#agent-dot').classList.toggle('connected',state.connections.agent);
  syncFilters(); renderCards(); renderJobs();
  $('#run-history').innerHTML = state.runs.slice().reverse().map(r=>`<div class="notice">${escapeHTML(r.status)} · ${(r.posts||r.ads||[]).length} ${r.kind==='ads'?'ads':'posts'}<br>${escapeHTML(r.gaps.join('; '))}</div>`).join('');
  if(view==='search'){if(!planDirty)renderPlan();if(!adPlanDirty)renderAdPlan();}
  if(view==='brief' && !briefDirty) renderBrief();
}
document.addEventListener('click',async e=>{
  const nav=e.target.closest('[data-view]'); if(nav) switchView(nav.dataset.view);
  const close=e.target.closest('[data-close]'); if(close) $('#'+close.dataset.close).close();
  const open=e.target.closest('[data-open]'); if(open) openDetail(open.dataset.open);
  const save=e.target.closest('[data-save]'); if(save) {const p=allReferences().find(p=>p.id===save.dataset.save); await action('save',{id:p.id,saved:!p.saved},p.saved?'Removed from shortlist':'Saved to shortlist');}
  const revise=e.target.closest('[data-revise]'); if(revise) {const job=state.jobs.find(j=>j.id===revise.dataset.revise); openAdapt(job.payload.posts.map(p=>p.id),`Revise the previous draft in jobs/${job.id}.\nOriginal direction: ${job.payload.instructions}\nRequested changes: `);}
});
document.addEventListener('change',e=>{if(e.target.dataset.select){e.target.checked?selected.add(e.target.dataset.select):selected.delete(e.target.dataset.select);renderSelection();}});
$('#brief-form').addEventListener('input',()=>briefDirty=true);
$('#plan-form').addEventListener('input',()=>planDirty=true);
$('#brief-form').onsubmit=async e=>{e.preventDefault();try{if(await action('brief',{brief:readBrief()},'Brief saved. Previous search approval cleared.'))briefDirty=false;}catch(e){toast(e.message);}};
$('#research-identity').onclick=async()=>{try{const brief=readBrief();if(!brief.sources.length)throw new Error('Add a website or social profile first');if(await action('brief',{brief},'Brief saved')){briefDirty=false;if(await action('research',{},'Identity research started'))switchView('production');}}catch(e){toast(e.message);}};
$('#prepare-plan').onclick=async()=>{if(!briefValue('name')&&!state.brief.sources?.length){toast('Add your identity and links first');switchView('brief');return;}if(await action('prepare',{},'Search planning started'))switchView('production');};
$('#plan-form').onsubmit=async e=>{e.preventDefault();if(await action('plan',{plan:readPlan()},'Plan saved. Review and approve this revision.')){planDirty=false;renderPlan();}};
$('#approve-plan').onclick=async()=>{const current=readPlan();if(JSON.stringify(current)!==JSON.stringify(state.plan)){if(!await action('plan',{plan:current},'Plan saved'))return;}planDirty=false;await action('approve',{},'Search approved for one run');};
$('#run-search').onclick=async()=>{if(JSON.stringify(readPlan())!==JSON.stringify(state.plan)){toast('Unsaved plan changes. Save and approve them before running.');return;}if(await action('search',{},'Approved collection started'))switchView('production');};
$('#import-plan').onclick=async()=>{try{if(await action('plan',{plan:JSON.parse($('#plan-json').value)},'Plan loaded for review')){planDirty=false;renderPlan();}}catch(e){toast(e.message);}};
$('#import-file').onchange=async e=>{try{const file=e.target.files[0];if(!file)return;if(file.size>5e6)throw new Error('Import must be under 5 MB');const data=JSON.parse(await file.text());await action('import',Array.isArray(data)?{posts:data}:data.provenance?.provider==='adradar'?{adradar:data}:{posts:data.posts||[],ads:data.ads||[]},'Research imported');}catch(e){toast(e.message);}finally{e.target.value='';}};
$('#analyze').onclick=async()=>{if(!allReferences().length)return toast('Collect or import references first');if(await action('analyze',{},'Fit analysis started'))switchView('production');};
$('#all-posts').onclick=()=>setShelf('organic'); $('#ad-posts').onclick=()=>setShelf('ads'); $('#saved-posts').onclick=()=>setShelf('saved');
$$('.filters input,.filters select').forEach(el=>el.addEventListener('input',renderCards));
$('#clear-filters').onclick=()=>{$$('.filters input,.filters select').forEach(el=>el.value=el.id==='sort'?'newest':'');shortlist=false;renderCards();};
$('#clear-selection').onclick=()=>{selected.clear();renderCards();}; $('#adapt-selected').onclick=()=>openAdapt([...selected]);
$('#adapt-form').onsubmit=async e=>{e.preventDefault();const result=await action('produce',{ids:adaptIds,route:$('#production-route').value,instructions:$('#production-instructions').value},'Production job started');if(result){$('#adapt-dialog').close();switchView('production');}};
$('#export').onclick=()=>{const blob=new Blob([JSON.stringify({schema_version:1,brief:state.brief,plan:state.plan,posts:state.posts.map(({performance,...p})=>p),ads:state.ads.map(({performance,...a})=>a),ad_plan:state.ad_plan,runs:state.runs},null,2)],{type:'application/json'});const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download='organic-research.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);};
$('#connection-help').onclick=()=>{$('#connections-content').innerHTML=`<p><b>Treg:</b> ${state.connections.treg?'A server token is configured. Live access is verified when a catalog request succeeds.':'Start the server with TREG_TOKEN supplied in its environment. Credentials stay off the browser. Existing normalized research can be imported without Treg.'}</p><p><b>AdRadar:</b> ${state.connections.ads_package?'Normalizer ready. Live collection requires an adradar_collect tool granted to the executing agent; imports are available.':'Install the updated competitor-ad-research package.'}</p><p><b>Agent:</b> ${state.connections.agent?'Local Codex runner enabled. Each button starts a bounded job; authentication and tool availability are checked by the job.':'Start with --enable-agent and a working, authenticated Codex CLI to research and create content from the UI.'}</p><p><b>Installed production skills:</b> ${escapeHTML(Object.entries(state.connections.skills).filter(([,v])=>v).map(([k])=>k).join(', '))}</p><p><b>Project data:</b> ${escapeHTML(state.workspace)}</p><p>Nothing publishes automatically. Search approval does not authorize media-generation spending.</p>`;$('#connections-dialog').showModal();};
$('#detail-dialog').addEventListener('close',()=>$('#detail-content').replaceChildren());
(async()=>{try{token=(await(await fetch('/api/session')).json()).token;await refresh();setInterval(async()=>{try{await refresh();}catch(e){toast(e.message);}},2500);}catch(e){toast('Could not connect to the local studio: '+e.message);}})();

function setShelf(value){shortlist=value==='saved';shelf=value==='saved'?shelf:value;$$('.filters input,.filters select').forEach(el=>el.value=el.id==='sort'?'newest':'');renderCards();}
function openAdDetail(p){
  const m=p.performance;
  $('#detail-content').innerHTML=`<div class="detail-grid"><div><div class="embed-container" id="embed"><button class="primary" id="load-ad-media">Load returned media ▶</button><span class="small">Uses the media URL returned by AdRadar.</span></div><div id="ad-media-choices"></div><a class="source-link" href="${escapeHTML(p.url)}" target="_blank" rel="noopener noreferrer">${p.source_kind==='collection'?'Open collected advertiser library':'Open original Meta ad'} ↗</a><p class="small">Media may expire or be unavailable. The original library link remains available.</p></div><div class="detail-copy"><div class="eyebrow">META AD / ${escapeHTML(p.creator)}</div><h2>${escapeHTML(p.title)}</h2>${tags([p.country,p.category,p.industry,p.segment,p.format])}<div class="detail-metrics"><div><strong>${fmt(m.days_since_start)}</strong><small>days since start</small></div><div><strong>${p.active==null?'—':p.active?'Active':'Inactive'}</strong><small>at collection</small></div></div><p class="small">${escapeHTML(m.caveat)}</p><p class="meta">Collected ${escapeHTML(m.observed_at||'time unknown')} · Ad ${escapeHTML(p.ad_id)}</p><h4>Collected creative</h4><p>${escapeHTML(p.text||'Text unavailable')}</p><h4>Why it fits</h4><p>${escapeHTML(p.fit||'Run Analyze fit against your brief.')}</p><h4>Transferable pattern</h4><p>${escapeHTML(p.pattern||'Not analyzed yet.')}</p><button class="primary" id="adapt-one">Adapt for me ↗</button><details><summary>Evidence & observations</summary><pre>${escapeHTML(JSON.stringify({evidence:p.evidence,observations:p.observations,media_status:p.media_status},null,2))}</pre></details></div></div>`;
  const load=index=>{const box=$('#embed');box.replaceChildren();const media=p.media[index];if(!media||!safeHTTPS(media.url)){box.textContent='No playable media returned. Open the original library link.';return;}let el;if(media.type==='video'){el=document.createElement('video');el.controls=true;el.preload='metadata';}else if(media.type==='image'){el=document.createElement('img');el.alt='Collected ad creative';}else{box.textContent='Unsupported media type. Open the original library link.';return;}el.src=safeHTTPS(media.url);el.referrerPolicy='no-referrer';el.addEventListener('error',()=>{box.textContent='Media unavailable. Open the original library link.';});box.append(el);};
  $('#load-ad-media').onclick=()=>load(0);$('#ad-media-choices').innerHTML=p.media.map((_,i)=>`<button class="quiet" data-media-index="${i}">Media ${i+1}</button>`).join('');$$('[data-media-index]').forEach(b=>b.onclick=()=>load(Number(b.dataset.mediaIndex)));
  $('#adapt-one').onclick=()=>{$('#detail-dialog').close();openAdapt([p.id]);};$('#detail-dialog').showModal();
}
function renderAdPlan(){const p=state.ad_plan,f=$('#ad-plan-form');if(p)for(const k of ['advertiser','page_id','page_id_source','country','max_scrolls','goal'])f.elements[k].value=p[k];const approved=state.ad_approval&&!state.ad_approval.used;$('#approve-ad-plan').disabled=!p||approved;$('#run-ad-search').disabled=!approved;$('#ad-approval-status').textContent=approved?'Approved for one collection':state.ad_approval?.used?'Previous approval used':'Save and approve the advertiser scope';}
function readAdPlan(){const p=Object.fromEntries(new FormData($('#ad-plan-form')));p.max_scrolls=Number(p.max_scrolls);return p;}
function searchPanel(ads){$('#organic-search-panel').hidden=ads;$('#ad-search-panel').hidden=!ads;$('#organic-search-tab').classList.toggle('selected',!ads);$('#ad-search-tab').classList.toggle('selected',ads);if(ads&&!adPlanDirty)renderAdPlan();}
$('#organic-search-tab').onclick=()=>searchPanel(false);$('#ad-search-tab').onclick=()=>searchPanel(true);
$('#ad-plan-form').addEventListener('input',()=>adPlanDirty=true);
$('#ad-plan-form').onsubmit=async e=>{e.preventDefault();if(await action('ad_plan',{plan:readAdPlan()},'Ad scope saved; approval cleared')){adPlanDirty=false;renderAdPlan();}};
$('#approve-ad-plan').onclick=async()=>{if(canonical(readAdPlan())!==canonical(state.ad_plan)){toast('Save ad plan changes before approval');return;}adPlanDirty=false;await action('approve_ads',{},'Ad search approved for one collection');};
$('#run-ad-search').onclick=async()=>{if(canonical(readAdPlan())!==canonical(state.ad_plan)){toast('Save and approve changes before collection');return;}if(await action('collect_ads',{},'AdRadar collection job started'))switchView('production');};
$('#prepare-ad-plan').onclick=async()=>{if(await action('prepare_ads',{},'Advertiser scope research started'))switchView('production');};
