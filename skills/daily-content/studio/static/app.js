'use strict';
/* Content Studio — dependency-free client. Sections: utilities · API · navigation · library · detail ·
   analysis/adapt · brief · search plans · production · import/export · boot. All untrusted text is escaped. */

// ── Utilities ────────────────────────────────────────────────────────────────
const $ = (q, root = document) => root.querySelector(q);
const $$ = (q, root = document) => [...root.querySelectorAll(q)];
let state, token, shortlist = false, shelf = 'organic', view = 'library', selected = new Set(), detailId, detailTab = 'overview',
  adaptIds = [], analysisIds = [], toastTimer, lastJobsKey = '', briefDirty = false, planDirty = false, adPlanDirty = false, jobFilter = 'all', lastStateJSON = '', offline = false;
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt = n => n == null ? '—' : new Intl.NumberFormat('en', {notation:'compact', maximumFractionDigits:1}).format(n);
const money = micro => '$' + ((micro || 0) / 1e6).toFixed(3);
const date = value => value ? new Date(value).toLocaleDateString(undefined, {month:'short', day:'numeric', year:'numeric'}) : 'Date unknown';
const dateTime = value => value ? new Date(value).toLocaleString(undefined, {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'}) : 'time unknown';
const seconds = s => s == null ? '—' : (Math.floor(s / 60) + ':' + String(Math.floor(s % 60)).padStart(2, '0') + (s % 1 ? '.' + String(Math.round((s % 1) * 10)) : ''));
const safeHTTPS = value => {try {const u = new URL(value); return u.protocol === 'https:' && !u.username && !u.password ? u.href : '';} catch {return '';}};
const allReferences = () => [...(state?.posts || []), ...(state?.ads || [])];
const findRef = id => allReferences().find(p => p.id === id);
const isAd = p => p.platform === 'meta';
const canonical = value => JSON.stringify(value, (k,v) => v && typeof v==='object' && !Array.isArray(v) ? Object.fromEntries(Object.entries(v).sort(([a],[b])=>a.localeCompare(b))) : v);
const tags = values => values.filter(Boolean).map(v => `<span class="tag">${escapeHTML(v)}</span>`).join('');
const platformName = p => ({meta:'Meta ad', tiktok:'TikTok', instagram:'Instagram', x:'X', linkedin:'LinkedIn', youtube:'YouTube', github:'GitHub', media:'Direct media', web:p.source_label || 'Web'})[p.platform] || p.source_label || p.platform || 'Source unknown';
const evidenceOnly = p => ['code','web','media'].includes(p.source_kind);
const sourceLink = p => safeHTTPS(p.original_url || p.url);
const previewAvailable = p => ['tiktok','instagram','youtube'].includes(p.platform) || !!p.media?.length;
const previewNote = p => p.media?.length ? `Loads supplied media from ${new URL(p.media[0].url).hostname} on request. Availability, rights and playback are not guaranteed; HLS requires native browser support.` : ['tiktok','instagram','youtube'].includes(p.platform) ? `Loads the official ${platformName(p)} player on request. The platform may restrict embedding.` : p.platform === 'github' ? 'Code/repository evidence, not an observed video. Open the original source; attach evidenced media for playback.' : `No supported inline player or supplied media for this ${platformName(p)} reference. Open the original source; inaccessible media remains an evidence gap.`;
const tone = id => [...String(id)].reduce((n, c) => (n * 31 + c.charCodeAt(0)) >>> 0, 7) % 6;
const initial = name => (String(name || '?').replace(/^@/, '')[0] || '?').toUpperCase();
const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;
let activeBrand = localStorage.getItem('content-studio-brand') || '', brandEpoch=0;
let savedListId = '', savingReferenceId;
const savedLists = () => state?.saved_lists || [];
const matchesSaved = p => p.saved && (!savedListId || savedLists().some(l => l.id === savedListId && l.reference_ids.includes(p.id)));
const brokenThumbs = new Set(); // failed thumbnail URLs render the fallback on later re-renders instead of refetching
const ACTIVE = ['queued', 'running'], ATTENTION = ['blocked', 'needs_input', 'interrupted', 'partial'], DONE = ['complete', 'no_data'];
const anyDirty = () => window.workflowDirty || analyticsPlanDirty || analyticsImportDirty || briefDirty || planDirty || adPlanDirty || growthVoiceDirty || growthDraftEdits.size > 0 || growthOutcomeDirty || contentDirty || policyDirty || draftContextDirty;
function toast(message, kind = '') {const t = $('#toast'); t.textContent = message; t.className = kind; t.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => t.hidden = true, 6000);}
function analysisFor(p) {return state.analyses?.[p.id];}
function isWatched(p) {return (state.watchlist || []).some(w => w.platform === p.platform && w.creator === p.creator);}
function briefValue(key) {const v = state.brief[key]; return typeof v === 'object' && v !== null && !Array.isArray(v) ? v.value || '' : v || '';}

// ── API (session token, offline banner, one retry after a server restart) ──
async function session() {const s=await (await fetch('/api/session')).json();token=s.token;if(!(s.brand_ids||['default']).includes(activeBrand)){activeBrand=s.brand_ids?.[0]||'default';brandEpoch++;}}
async function api(name, body, retried = false, requestBrand = activeBrand) {
  let response;
  try {
    response = await fetch('/api/' + name, {method:body === undefined ? 'GET' : 'POST', headers:{'X-Studio-Token':token, ...(requestBrand ? {'X-Studio-Brand':requestBrand} : {}), ...(body === undefined ? {} : {'Content-Type':'application/json'})}, ...(body === undefined ? {} : {body:JSON.stringify(body)})});
  } catch {setOffline('The local studio server is not responding. Your unsaved form text is kept; reconnecting…'); throw new Error('Studio server unreachable');}
  if (response.status === 403 && !retried) {try {await session(); return api(name, body, true, requestBrand);} catch {/* fall through */}}
  const result = await response.json().catch(() => ({}));
  setOffline('');
  if (!response.ok) throw new Error(result.error || 'Request failed');
  return result;
}
function setOffline(message) {offline = !!message; $('#offline-banner').textContent = message; $('#offline-banner').hidden = !message;}
async function action(name, body = {}, message = 'Saved') {try {const result = await api(name, body); await refresh(); if (message) toast(message); return result;} catch (e) {toast(e.message, 'error'); return null;}}

// ── Navigation & dirty-form guard ────────────────────────────────────────────
function switchView(name) {
  view = name;
  if(state) renderBrands();
  $$('.view').forEach(el => el.hidden = el.id !== name + '-view');
  $$('nav button').forEach(el => {const on = el.dataset.view === name; el.classList.toggle('active', on); on ? el.setAttribute('aria-current', 'page') : el.removeAttribute('aria-current');});
  if (name === 'brief' && !briefDirty) renderBrief();
  if (name === 'search') renderSearch();
  if (name === 'production') {renderJobs();renderGrowth();}
  if (name === 'growth') renderGrowth();
  if(typeof renderWorkflow==='function')renderWorkflow();
  window.scrollTo({top:0, behavior:'instant'});
  $('#main').focus({preventScroll:true});
}
function renderDirty() {
  $('#brief-dirty').hidden = !briefDirty; $('#plan-dirty').hidden = !(planDirty || adPlanDirty);
  $('#brief-status').textContent = briefDirty ? 'Unsaved changes' : '';
  $('#brief-status').classList.toggle('warn', briefDirty);
}
window.addEventListener('beforeunload', e => {if (anyDirty()) {e.preventDefault(); e.returnValue = '';}});

// ── Library: filters ─────────────────────────────────────────────────────────
const FILTER_LABELS = {platform:'Platform', category:'Category', industry:'Industry', segment:'Segment', format:'Format', publisher:'Publisher', distribution:'Distribution', 'account-size':'Account size', advertiser:'Advertiser', country:'Country', 'ad-status':'Ad status', freshness:'Show'};
const filterControls = () => $$('.filters input,.filters select');
function syncFilters() {
  for (const [key, label] of [['category','categories'],['industry','industries'],['segment','segments'],['format','formats'],['advertiser','advertisers'],['country','countries']]) {
    const element = $('#' + key), value = element.value;
    element.innerHTML = `<option value="">All ${label}</option>` + [...new Set(allReferences().map(p => key==='advertiser' ? isAd(p) ? p.creator : '' : p[key]).filter(Boolean))].sort().map(v => `<option value="${escapeHTML(v)}">${escapeHTML(v)}</option>`).join('');
    if ([...element.options].some(o => o.value === value)) element.value = value;
  }
}
function activityMatches(p) {
  const activity = $('#freshness').value, meta = state.library_meta?.[p.id] || {}, followers = p.creator_followers;
  if (activity === 'unseen' && meta.seen_at) return false;
  if (activity === 'today' && meta.added_at?.slice(0,10) !== new Date().toISOString().slice(0,10)) return false;
  if (activity === 'watching' && !isWatched(p)) return false;
  const size = $('#account-size').value;
  return !size || (size === 'unknown' ? followers == null : size === 'small' ? followers != null && followers < 50000 : followers != null && followers >= 50000);
}
function filteredPosts() {
  const query = $('#query').value.trim().toLowerCase();
  const posts = allReferences().filter(p => activityMatches(p) && (shortlist ? matchesSaved(p) : shelf==='ads' ? isAd(p) : !isAd(p)&&p.distribution!=='paid') &&
    ['platform','category','industry','segment','format','publisher','distribution'].every(k => !$('#'+k).value || p[k] === $('#'+k).value) &&
    (!$('#advertiser').value || p.creator === $('#advertiser').value) && (!$('#country').value || p.country === $('#country').value) &&
    (!$('#ad-status').value || isAd(p) && ($('#ad-status').value==='unknown' ? p.active==null : p.active===($('#ad-status').value==='active'))) &&
    [p.title,p.creator,p.fit,p.pattern,p.category,p.segment,p.industry,p.text,p.source_label,p.original_url,analysisFor(p)?.hook?.text,analysisFor(p)?.pattern_key].join(' ').toLowerCase().includes(query));
  const sort = $('#sort').value;
  const metric = p => sort === 'newest' ? (isAd(p) ? p.performance.observed_at ? Date.parse(p.performance.observed_at) : null : p.published_at ? Date.parse(p.published_at) : null) : p.performance[sort];
  posts.sort((a,b) => {const av=metric(a),bv=metric(b); return av == null ? bv == null ? a.id.localeCompare(b.id) : 1 : bv == null ? -1 : bv-av;});
  return posts;
}
function activeFilters() {return filterControls().filter(el => el.id !== 'sort' && el.value.trim() && !el.closest('label[hidden]'));}
function resetFilters() {filterControls().forEach(el => el.value = el.id === 'sort' ? 'newest' : '');}
function renderFilterState(adsView) {
  $$('[data-ads-only]').forEach(el => el.hidden = !adsView && !shortlist);
  $$('[data-organic-only]').forEach(el => el.hidden = adsView);
  for (const option of $('#sort').options) option.disabled = adsView ? ['views','multiple','views_per_hour'].includes(option.value) : !shortlist && option.value === 'days_since_start';
  if ($('#sort').selectedOptions[0]?.disabled) $('#sort').value = 'newest';
  const active = activeFilters(), panelCount = active.filter(el => el.closest('#filter-panel')).length;
  filterControls().forEach(el => el.closest('label')?.classList.toggle('is-active', el.id !== 'sort' && !!el.value.trim()));
  $('#filter-count').hidden = !panelCount; $('#filter-count').textContent = panelCount;
  $('#filters-toggle').classList.toggle('has-active', !!panelCount);
  $('#active-filters').innerHTML = active.map(el => {
    const text = el.tagName === 'SELECT' ? el.selectedOptions[0]?.textContent : `“${el.value}”`;
    return `<button class="chip removable" data-clear-filter="${escapeHTML(el.id)}" aria-label="Remove filter ${escapeHTML(FILTER_LABELS[el.id] || 'Search')}: ${escapeHTML(text)}"><span>${escapeHTML(FILTER_LABELS[el.id] || 'Search')}:</span> ${escapeHTML(text)} <i aria-hidden="true">×</i></button>`;
  }).join('');
  $('#clear-filters').hidden = !active.length && $('#sort').value === 'newest';
}

// ── Library: cards ───────────────────────────────────────────────────────────
function coverHTML(p) {
  const local=p.preview?.url;
  const thumb = /^\/previews\/[a-f0-9]{64}\.(jpg|png|webp|gif)\?brand=[a-zA-Z0-9_-]+$/.test(local||'') ? local : safeHTTPS(p.thumbnail);
  const fallback = `<div class="fallback tone-${tone(p.id)}"><span class="fallback-platform">${escapeHTML(platformName(p))}</span><span class="fallback-title">${escapeHTML(p.title || 'Untitled reference')}</span><span class="fallback-note">${escapeHTML(p.preview?.last_error || (thumb ? "Preview unavailable — refresh through Treg" : "No preview supplied"))}</span></div>`;
  return thumb && !brokenThumbs.has(thumb) ? `<img src="${escapeHTML(thumb)}" alt="" loading="lazy" referrerpolicy="no-referrer" data-fallback-tone="${tone(p.id)}">` : fallback;
}
function metricCells(p) {
  const m = p.performance || {};
  if (evidenceOnly(p)) return `<div><dt>Source type</dt><dd>${escapeHTML(p.source_kind)}</dd></div><div><dt>Media links</dt><dd>${p.media?.length || 0}</dd></div><div><dt>Published</dt><dd>${p.published_at ? escapeHTML(date(p.published_at)) : '<span class="unknown">unknown</span>'}</dd></div>`;
  if (isAd(p)) return `<div><dt>Since start</dt><dd>${m.days_since_start == null ? '<span class="unknown">unknown</span>' : fmt(m.days_since_start) + 'd'}</dd></div><div><dt>Collected</dt><dd>${m.observed_at ? escapeHTML(date(m.observed_at)) : '<span class="unknown">unknown</span>'}</dd></div><div><dt>Country</dt><dd>${p.country ? escapeHTML(p.country) : '<span class="unknown">unknown</span>'}</dd></div>`;
  return `<div><dt>Views</dt><dd>${m.views == null ? '<span class="unknown">not observed</span>' : fmt(m.views)}</dd></div><div><dt>Growth / h</dt><dd>${m.views_per_hour == null ? `<span class="unknown" title="${escapeHTML(m.caveat || 'Two comparable fresh observations required')}">unknown</span>` : '+' + fmt(m.views_per_hour)}</dd></div><div><dt>Published</dt><dd>${p.published_at ? escapeHTML(date(p.published_at)) : '<span class="unknown">unknown</span>'}</dd></div>`;
}
function cardHTML(p) {
  const m = p.performance || {}, ad = isAd(p), id = escapeHTML(p.id), title = escapeHTML(p.title || 'Untitled reference');
  const meta = state.library_meta?.[p.id] || {}, analysed = analysisFor(p), rank = state.cohort_rankings?.[p.id];
  const badge = ad ? `<span class="badge ${p.active ? 'live' : ''}">${p.active == null ? 'Status unknown' : p.active ? 'Active at collection' : 'Inactive at collection'}</span>`
    : m.multiple != null ? `<span class="badge accent" title="Latest views divided by the creator's median for comparable posts">${m.multiple.toFixed(1)}× creator baseline</span>`
    : rank ? `<span class="badge" title="${escapeHTML(rank.scope)}">#${rank.rank} of ${rank.sample_size} in sample</span>` : '';
  const followers = p.creator_followers != null ? `${fmt(p.creator_followers)} followers` : ad ? 'Advertiser' : 'followers unknown';
  const distribution = ad ? 'Paid · Meta' : evidenceOnly(p) ? 'Source evidence · ' + p.source_kind : p.distribution === 'organic' ? 'Verified organic' : 'Distribution unverified';
  return `<article class="card${selected.has(p.id) ? ' is-selected' : ''}${ad ? ' is-ad' : ''}" data-card="${id}">
  <div class="cover">${coverHTML(p)}
    <button class="cover-hit" data-open="${id}" tabindex="-1" aria-hidden="true"><span class="play" aria-hidden="true">▶</span></button>
    <span class="platform-chip ${ad ? 'ad' : escapeHTML(p.platform)}">${escapeHTML(platformName(p))}</span>
    <div class="cover-flags">${!meta.seen_at ? '<span class="flag new" title="Not opened in this studio yet">Unseen</span>' : ''}${analysed ? `<span class="flag" title="Content breakdown available">Breakdown</span>` : ''}</div>
    ${badge}
    <button class="save${p.saved ? ' saved' : ''}" data-save="${id}" aria-label="${p.saved ? 'Edit saved lists' : 'Save'}: ${title}" aria-pressed="${!!p.saved}"><span aria-hidden="true">${p.saved ? '★' : '☆'}</span></button>
    <label class="pick"><input type="checkbox" data-select="${id}" ${selected.has(p.id) ? 'checked' : ''}><span class="sr-only">Select ${title}</span><span class="pick-box" aria-hidden="true"></span></label>
  </div>
  <div class="card-body">
    <h3><button data-open="${id}">${title}</button></h3>
    <div class="who"><span class="avatar tone-${tone(p.creator || p.id)}" aria-hidden="true">${escapeHTML(initial(p.creator))}</span><span class="handle">${escapeHTML(p.creator || 'Creator unknown')}</span>${isWatched(p) ? '<span class="watching" title="Watched creator">◉ watching</span>' : ''}<span class="followers">${escapeHTML(followers)}</span></div>
    <p class="small muted">${p.preview?.status==='cached'?'Preview cached locally':p.preview?.status==='unavailable'?'Preview unavailable · refresh available':'Preview not cached yet'}</p><dl class="metrics">${metricCells(p)}</dl>
    <div class="card-foot"><span>${escapeHTML(distribution)}</span><span>${escapeHTML(p.format || 'format unknown')}</span></div>
  </div>
</article>`;
}
function rememberFocus(container) {
  const el = document.activeElement;
  if (!el || !container.contains(el)) return null;
  const attr = ['data-open','data-save','data-select','data-clear-filter'].find(a => el.hasAttribute(a));
  return attr ? `[${attr}="${CSS.escape(el.getAttribute(attr))}"]` : null;
}
function renderCards() {
  if (!state) return;
  const adsView = shelf === 'ads' && !shortlist;
  renderSavedListFilter();
  renderFilterState(adsView);
  const posts = filteredPosts(), all = allReferences();
  const organic = state.posts.filter(p => p.distribution !== 'paid');
  $('#post-count').textContent = all.length; $('#nav-count').textContent = all.length;
  $('#breakout-count').textContent = adsView ? state.ads.filter(p => p.active === true).length : organic.filter(p => p.performance.multiple > 1).length;
  $('#metric-label').textContent = adsView ? 'Ads active at collection' : 'Above creator baseline';
  $('#saved-count').textContent = all.filter(p => p.saved).length;
  $('#watch-count').textContent = (state.watchlist || []).length;
  $('#count-organic').textContent = organic.length; $('#count-ads').textContent = state.ads.length; $('#count-saved').textContent = all.filter(p => p.saved).length;
  [['#all-posts', !shortlist && shelf === 'organic'], ['#ad-posts', adsView], ['#saved-posts', shortlist]].forEach(([q, on]) => {$(q).classList.toggle('selected', on); $(q).setAttribute('aria-pressed', on);});
  $('#shelf-note').textContent = shortlist ? 'Saved references and ads. Their source types and measures stay separate.' : adsView ? 'AdRadar records. Activity and start dates are observations, not spend or performance.' : 'Social, video, code and web references. Paid posts are excluded; source types and metrics remain distinct.';
  const scope = shortlist ? 'saved' : adsView ? 'Meta ads' : 'discovery';
  const shelfTotal = shortlist ? all.filter(matchesSaved).length : adsView ? state.ads.length : organic.length;
  $('#result-count').textContent = posts.length === shelfTotal ? `${plural(posts.length, 'reference')} · ${scope}` : `${posts.length} of ${shelfTotal} ${scope} references`;
  $('#empty').hidden = all.length > 0;
  $('#library-view .filters').hidden = !all.length;
  $('#library-view .shelf').hidden = !all.length;
  const focus = rememberFocus($('#cards'));
  let html = posts.map(cardHTML).join('');
  if (!posts.length && all.length) {
    const filtered = activeFilters().length;
    html = `<div class="empty-filter"><h3>${filtered ? 'No references match these filters.' : shortlist ? 'Nothing saved yet.' : adsView ? 'No Meta ads yet.' : 'No organic references yet.'}</h3><p>${filtered ? 'Remove a filter or reset them all.' : shortlist ? 'Use ☆ on any card to keep it here.' : adsView ? 'Import an AdRadar result or approve a Meta ad search.' : 'Approve an organic search or import a normalized library.'}</p>${filtered ? '<button class="btn ghost small" data-reset-filters>Reset filters</button>' : adsView ? '<button class="btn ghost small" data-view="search" data-search-tab="ads">Plan a Meta ad search</button>' : ''}</div>`;
  }
  $('#cards').innerHTML = html;
  $$('#cards img[data-fallback-tone]').forEach(img => img.addEventListener('error', () => {
    brokenThumbs.add(img.getAttribute('src'));
    const fallback = document.createElement('div'); fallback.className = 'fallback tone-' + img.dataset.fallbackTone;
    const a = document.createElement('span'); a.className = 'fallback-title'; a.textContent = img.closest('.card').querySelector('h3 button').textContent;
    const b = document.createElement('span'); b.className = 'fallback-note'; b.textContent = 'Thumbnail unavailable — open the original';
    fallback.append(a, b); img.replaceWith(fallback);
  }, {once:true}));
  if (focus) $(focus)?.focus({preventScroll:true});
  renderSelection(); renderIntelligence(posts);
}
function renderSelection() {
  $('#selection-bar').hidden = !selected.size;
  $('#selection-count').textContent = `${plural(selected.size, 'reference')} selected`;
  $('#analyze-selected').disabled = selected.size > 10; $('#analyze-selected').title = selected.size > 10 ? 'Content analysis takes 1–10 references' : '';
  $$('#cards .card').forEach(card => card.classList.toggle('is-selected', selected.has(card.dataset.card)));
}
function renderIntelligence(posts) {
  const ids = new Set(posts.map(p => p.id));
  const groups = (state.format_groups || []).filter(g => g.post_ids.some(id => ids.has(id)));
  $('#intelligence').hidden = !allReferences().length;
  $('#intelligence-note').textContent = groups.length ? `${plural(groups.length, 'group')} in this view · inferred from breakdowns, full-library counts` : 'Analyze content to group references by shared hooks and formats';
  $('#pattern-list').innerHTML = groups.length ? groups.map(g => `<article class="pattern-card ${g.distribution === 'paid' ? 'is-ad' : ''}">
    <h3>${escapeHTML(g.key)}</h3>
    <div class="pattern-top"><span class="chip ${g.distribution === 'paid' ? 'ad' : ''}">${escapeHTML(g.distribution)}</span><span class="chip ${g.creator_count >= 2 ? 'accent' : ''}">${escapeHTML(g.label)}</span></div>
    <p>${plural(g.creator_count, g.distribution === 'source evidence' ? 'source identity' : 'distinct account')} · ${plural(g.post_ids.length, 'reference')} · <span class="muted">${g.measured_count ? `${g.above_baseline_count} of ${g.measured_count} measured above creator baseline` : 'no comparable baseline measured'}</span></p>
    <div class="pattern-refs">${g.post_ids.map(id => {const r = findRef(id); return `<button class="ref-pill" data-open="${escapeHTML(id)}"><span class="avatar tone-${tone(r?.creator || id)}" aria-hidden="true">${escapeHTML(initial(r?.creator))}</span>${escapeHTML(r?.creator || 'Reference')}</button>`;}).join('')}</div>
  </article>`).join('') : '<p class="muted small pattern-empty">No format groups yet. Open a reference and choose <b>Analyze content</b>. Groups describe collected evidence, never market-wide trends.</p>';
}

// ── Detail dialog ────────────────────────────────────────────────────────────
function openDetail(id) {
  const p = findRef(id); if (!p) return;
  detailId = id; detailTab = 'overview';
  api('seen', {id}).then(refresh).catch(() => {});
  renderDetail(p);
  if (!$('#detail-dialog').open) $('#detail-dialog').showModal();
}
function claimHTML(key, label, claim) {
  return `<section class="claim${claim ? '' : ' is-unknown'}"><h4>${label}</h4><p>${claim ? escapeHTML(claim.text) : 'Unknown — evidence not available'}</p>${claim ? `<div class="claim-meta"><span class="kind ${escapeHTML(claim.kind)}">${escapeHTML(claim.kind)}</span>${claim.evidence_ids.map(e => `<button class="ev-ref" data-evidence="${escapeHTML(e)}">${escapeHTML(e)}</button>`).join('')}</div>` : ''}</section>`;
}
function renderDetail(p) {
  const m = p.performance || {}, ad = isAd(p), a = analysisFor(p), rank = state.cohort_rankings?.[p.id];
  const job = a && state.jobs.find(j => j.id === a.job_id), artifacts = job?.artifacts || [], playable = artifacts.find(f => /\.(mp4|webm)$/i.test(f.path));
  const stale = a && a.brief_hash !== state.brief_hash;
  const metricStrip = ad
    ? `<div><dt>Days since start</dt><dd>${m.days_since_start == null ? '—' : fmt(m.days_since_start)}</dd></div><div><dt>Status at collection</dt><dd>${p.active == null ? 'Unknown' : p.active ? 'Active' : 'Inactive'}</dd></div><div><dt>Collected</dt><dd>${escapeHTML(dateTime(m.observed_at))}</dd></div><div><dt>Country</dt><dd>${escapeHTML(p.country || 'Unknown')}</dd></div>`
    : evidenceOnly(p) ? `<div><dt>Source type</dt><dd>${escapeHTML(p.source_kind)}</dd></div><div><dt>Media links</dt><dd>${p.media?.length || 0}</dd></div><div><dt>Published</dt><dd>${escapeHTML(date(p.published_at))}</dd></div><div><dt>Source</dt><dd>${escapeHTML(platformName(p))}</dd></div>`
    : `<div><dt>Views (latest)</dt><dd>${fmt(m.views)}</dd></div><div><dt>vs creator baseline</dt><dd>${m.multiple == null ? '—' : m.multiple.toFixed(1) + '×'}</dd></div><div><dt>Measured growth</dt><dd>${m.views_per_hour == null ? '—' : '+' + fmt(m.views_per_hour) + '/h'}</dd></div><div><dt>Followers</dt><dd>${p.creator_followers == null ? '—' : fmt(p.creator_followers)}</dd></div>`;
  const caveat = ad ? m.caveat : evidenceOnly(p) ? 'Source evidence, not a social-view performance ranking. See Evidence for dated observations.' : m.views_per_hour == null ? (m.caveat || 'Two comparable fresh observations required') : `Growth measured ${dateTime(m.interval?.[0])} → ${dateTime(m.interval?.[1])} (observation times).`;
  const labels = {hook:'Hook', spoken_opening:'Spoken first line', opening_visual:'Opening visuals', caption:'Caption', format:'Format', cta:'Call to action', pattern:'Transferable move', performance_hypothesis:'Why it may have performed · hypothesis'};
  const tabs = [['overview','Overview'], ['breakdown', a ? 'Breakdown' : 'Breakdown · none'], ['transcript', `Transcript${a?.transcript?.length ? ' · ' + a.transcript.length : ''}`], ['evidence','Evidence']];
  const latestSnap = (p.snapshots || []).slice().sort((x, y) => Date.parse(y.retrieved_at) - Date.parse(x.retrieved_at))[0];
  $('#detail-content').innerHTML = `<div class="detail">
  <div class="detail-media">
    <div class="embed-container" id="embed">${ad ? `<button class="btn primary" id="load-ad-media" ${p.media?.length ? '' : 'disabled'}>Load returned media ▶</button><span class="small muted">${p.media?.length ? 'Uses the media URL returned by AdRadar. It may have expired.' : p.media_status === 'none_returned' ? 'AdRadar returned no media for this ad.' : 'Media availability unknown.'}</span>` : `<button class="btn primary" id="load-embed" ${previewAvailable(p) ? '' : 'disabled'}>${previewAvailable(p) ? 'Load ' + escapeHTML(platformName(p)) + ' preview ▶' : 'Inline preview unavailable'}</button><span class="small muted">${escapeHTML(previewNote(p))}</span>`}</div>
    ${p.media?.length > 1 ? `<div id="ad-media-choices" class="media-choices">${p.media.map((x, i) => `<button class="btn ghost small" data-media-index="${i}">${escapeHTML(x.type)} ${i + 1}</button>`).join('')}</div>` : ''}
    <a class="source-link" href="${escapeHTML(sourceLink(p))}" target="_blank" rel="noopener noreferrer">${ad ? p.source_kind === 'collection' ? 'Open collected advertiser library' : 'Open original Meta ad' : 'Open original source'} ↗</a>
    <p class="small muted">${playable ? 'Showing the local analysis preview — beats and transcript lines seek it.' : 'If embedding is unavailable, use the original link. Platform restrictions and removed posts can prevent playback.'}</p>
  </div>
  <div class="detail-main">
    <header class="detail-head">
      <div class="detail-eyebrow"><span class="platform-chip ${ad ? 'ad' : escapeHTML(p.platform)}">${escapeHTML(platformName(p))}</span><span class="avatar tone-${tone(p.creator || p.id)}" aria-hidden="true">${escapeHTML(initial(p.creator))}</span><b>${escapeHTML(p.creator || 'Creator unknown')}</b>${isWatched(p) ? '<span class="watching">◉ watching</span>' : ''}</div>
      <h2 id="detail-title">${escapeHTML(p.title || 'Untitled reference')}</h2>
      <p class="meta">${ad ? `Collected ${escapeHTML(dateTime(m.observed_at))} · Ad ${escapeHTML(p.ad_id || '')} · Paid` : `Published ${escapeHTML(date(p.published_at))}${latestSnap ? ` · last observed ${escapeHTML(dateTime(latestSnap.observed_at || latestSnap.retrieved_at))}${latestSnap.observed_at ? '' : ' (receipt time; observation time unknown)'}` : ' · no metric observations'} · ${p.distribution === 'organic' ? 'Verified organic' : 'Distribution unverified'} · ${escapeHTML(p.source_kind || 'social_post')}`}</p>
      <div class="tags">${tags([p.category, p.industry, p.segment, p.format])}</div>
    </header>
    <div class="detail-actions">
      <button class="btn primary" id="adapt-one">Adapt for me</button>
      <button class="btn ghost" id="analyze-reference">${a ? 'Re-analyze content' : 'Analyze content'}</button>
      <button class="btn ghost" id="watch-reference" ${p.creator ? '' : 'disabled title="Creator identity unknown"'} aria-pressed="${isWatched(p)}">${isWatched(p) ? 'Unwatch creator' : 'Watch creator'}</button>
      <button class="btn ghost" id="copy-reference">Copy agent brief</button>
      <button class="btn ghost icon${p.saved ? ' saved' : ''}" data-save="${escapeHTML(p.id)}" aria-pressed="${!!p.saved}" aria-label="${p.saved ? 'Edit saved lists' : 'Save reference'}">${p.saved ? '★ Saved' : '☆ Save'}</button>
    </div>
    <dl class="metric-strip">${metricStrip}</dl>
    <p class="caveat">${escapeHTML(caveat || '')}${rank ? ` <span class="rank">Rank ${rank.rank} of ${rank.sample_size} collected ${escapeHTML(rank.category)} references — ${escapeHTML(rank.scope)}.</span>` : ''}</p>
    ${stale ? '<p class="notice warn">This breakdown was made for a different or unknown brief. Re-analyze before relying on its adaptation script; it will not prefill Adapt.</p>' : ''}
    <div class="tabs" role="tablist" aria-label="Reference sections">${tabs.map(([k, l]) => `<button role="tab" id="tab-${k}" aria-controls="panel-${k}" aria-selected="${k === detailTab}" tabindex="${k === detailTab ? 0 : -1}" data-detail-tab="${k}">${escapeHTML(l)}</button>`).join('')}</div>
    <section class="tab-panel" role="tabpanel" id="panel-overview" aria-labelledby="tab-overview">
      ${ad ? `<h4>Collected creative</h4><p class="prose">${escapeHTML(p.text || 'Text unavailable')}</p>` : ''}
      ${!ad ? `<h4>Source evidence</h4><p class="small muted">${escapeHTML(previewNote(p))}</p>${(p.gaps || []).map(g => `<p class="notice warn">${escapeHTML(g)}</p>`).join('')}${(p.provenance || []).map(e => `<p class="prose"><a href="${escapeHTML(safeHTTPS(e.url))}" target="_blank" rel="noopener noreferrer">${escapeHTML(e.url)}</a><br>${escapeHTML(e.note)} <span class="small muted">Checked ${escapeHTML(dateTime(e.checked_at))}</span></p>`).join('')}${(p.media || []).map(m => `<p class="small muted">${escapeHTML(m.type)} · ${escapeHTML(m.verification || 'unverified')} · checked ${escapeHTML(dateTime(m.checked_at))} · ${escapeHTML(m.note || '')}</p>`).join('')}` : ''}
      <h4>Why it fits your brief</h4><p class="prose">${escapeHTML(p.fit || 'Not analyzed yet. Use Analyze fit in the library to classify against your brief.')}</p>
      <h4>Transferable pattern</h4><p class="prose">${escapeHTML(a?.pattern?.text || p.pattern || 'Not analyzed yet.')}</p>
      ${a ? `<div class="mini-grid">${['hook','spoken_opening','opening_visual','cta'].map(k => claimHTML(k, labels[k], a[k])).join('')}</div><button class="text-button" data-detail-tab="breakdown">Full breakdown →</button>` : `<div class="notice">No content breakdown yet. <b>Analyze content</b> reads accessible media/captions to reveal the hook, opening, transcript and timed beats.</div>`}
    </section>
    <section class="tab-panel" role="tabpanel" id="panel-breakdown" aria-labelledby="tab-breakdown" hidden>${a ? `
      <p class="status-line"><span class="status ${escapeHTML(a.status)}">${escapeHTML(a.status.replaceAll('_', ' '))}</span> Analyzed ${escapeHTML(dateTime(a.analyzed_at))}${a.duration_seconds != null ? ` · ${seconds(a.duration_seconds)} runtime` : ''}${a.pattern_key ? ` · group <b>${escapeHTML(a.pattern_key)}</b> (inferred)` : ''}</p>
      <div class="claim-grid">${Object.entries(labels).map(([k, l]) => claimHTML(k, l, a[k])).join('')}</div>
      <h4>Timed beats</h4>
      ${(a.beats || []).length ? `<ol class="beats">${a.beats.map(b => `<li><button class="beat-time" data-seek="${escapeHTML(b.start)}" ${playable ? '' : 'disabled'} aria-label="Seek to ${seconds(b.start)}">${seconds(b.start)}–${seconds(b.end)}</button><div><p>${escapeHTML(b.text)}</p><span class="kind ${escapeHTML(b.kind)}">${escapeHTML(b.kind)}</span>${b.evidence_ids.map(e => `<button class="ev-ref" data-evidence="${escapeHTML(e)}">${escapeHTML(e)}</button>`).join('')}</div></li>`).join('')}</ol>` : '<p class="muted">Verified beat timings unavailable.</p>'}
      ${!playable && (a.beats || []).length ? '<p class="small muted">Seeking needs a returned local video preview. Use the platform player otherwise.</p>' : ''}
      <section class="adaptation"><h4>Your original adaptation</h4>${a.adaptation_script ? `<pre class="script">${escapeHTML(a.adaptation_script.text)}</pre><div class="claim-meta"><span class="kind original">original</span>${stale ? '<span class="kind warn">different brief</span>' : ''}</div><button class="btn accent small" id="use-script">Adapt with this script</button>` : '<p class="muted">No original adaptation script in this breakdown.</p>'}</section>`
      : '<div class="notice">No breakdown yet. Choose <b>Analyze content</b> above. Missing evidence stays unknown — nothing is filled in.</div>'}
    </section>
    <section class="tab-panel" role="tabpanel" id="panel-transcript" aria-labelledby="tab-transcript" hidden>${a?.transcript?.length ? `
      <label class="search-field"><span class="sr-only">Search transcript</span><input id="transcript-query" type="search" placeholder="Find words in the transcript…"></label>
      <p class="small muted" id="transcript-count" aria-live="polite">${plural(a.transcript.length, 'line')}${a.transcript.some(t => t.start == null) ? ' · some timings unavailable (never estimated)' : ''}</p>
      <div id="transcript-lines">${a.transcript.map(t => `<div class="line" data-transcript-text="${escapeHTML(t.text.toLowerCase())}">${t.start == null ? '<span class="beat-time" aria-label="Timing unavailable">––:––</span>' : `<button class="beat-time" data-seek="${escapeHTML(t.start)}" ${playable ? '' : 'disabled'} aria-label="Seek to ${seconds(t.start)}">${seconds(t.start)}</button>`}<p>${escapeHTML(t.text)}</p></div>`).join('')}</div>`
      : `<div class="notice">${a ? 'Transcript unavailable for this breakdown.' : 'No transcript yet. Analyze content with accessible captions or a local clip.'}</div>`}
    </section>
    <section class="tab-panel" role="tabpanel" id="panel-evidence" aria-labelledby="tab-evidence" hidden>
      ${a ? `<h4>Gaps</h4>${(a.gaps || []).length ? `<ul class="gaps">${a.gaps.map(g => `<li>${escapeHTML(g)}</li>`).join('')}</ul>` : '<p class="muted">No gaps recorded.</p>'}
      <h4>Breakdown evidence</h4><div class="table-wrap"><table class="evidence-table"><thead><tr><th>ID</th><th>Kind</th><th>Source</th><th>At</th><th>Note</th></tr></thead><tbody>${(a.evidence || []).map(e => `<tr id="ev-${escapeHTML(e.id)}"><td><code>${escapeHTML(e.id)}</code></td><td>${escapeHTML(e.kind)}</td><td class="wrap">${escapeHTML(e.source)}</td><td>${e.at == null ? '—' : seconds(e.at)}</td><td>${escapeHTML(e.text || '')}</td></tr>`).join('')}</tbody></table></div>
      ${artifacts.length ? `<h4>Analysis artifacts</h4><div class="artifact-links">${artifacts.map(f => `<a class="btn ghost small" href="${escapeHTML(f.url)}" target="_blank" rel="noopener">${escapeHTML(f.label)} ↗</a>`).join('')}</div>` : a.job_id ? '' : '<p class="small muted">Imported breakdown: its original job artifacts are not in this studio.</p>'}` : ''}
      <h4>${ad ? 'Collection evidence' : 'Metric observations'}</h4>
      ${!ad ? `<p class="small muted">Metrics below retain their observed meaning. Stars/forks are repository attention, not video views or sales.</p>${(p.snapshots || []).map(snap => `<p>${escapeHTML(dateTime(snap.observed_at))} · ${escapeHTML(snap.provider)} · ${escapeHTML(snap.definition || 'definition unknown')}<br>${Object.entries(snap.metrics || {}).filter(([,v]) => v != null).map(([k,v]) => escapeHTML(k) + ': ' + fmt(v)).join(' · ') || 'No metrics observed'}</p>`).join('')}` : ''}
      ${ad ? '' : `<p class="small muted">Observation time is when the provider measured; receipt time is when this studio collected it. Neither is the publication time.</p>${(p.snapshots || []).length ? `<div class="table-wrap"><table class="evidence-table"><thead><tr><th>Observed</th><th>Received</th><th>Provider</th><th>Views</th><th>Definition</th></tr></thead><tbody>${p.snapshots.map(s => `<tr><td>${s.observed_at ? escapeHTML(dateTime(s.observed_at)) : 'unknown'}</td><td>${escapeHTML(dateTime(s.retrieved_at))}</td><td>${escapeHTML(s.provider)}</td><td>${fmt(s.metrics?.views)}</td><td>${escapeHTML(s.definition || 'unknown')}</td></tr>`).join('')}</tbody></table></div>` : '<p class="muted">No observations collected.</p>'}`}
      <details class="disclosure"><summary>Raw evidence JSON</summary><pre>${escapeHTML(JSON.stringify(ad ? {evidence:p.evidence, observations:p.observations, media_status:p.media_status} : {source_kind:p.source_kind, original_url:p.original_url, provenance:p.provenance, media:p.media, gaps:p.gaps, evidence:p.evidence, baseline:p.baseline, creator_followers:p.creator_followers, creator_evidence:p.creator_evidence, creator_observed_at:p.creator_observed_at, snapshots:p.snapshots}, null, 2))}</pre></details>
    </section>
  </div></div>`;
  wireDetail(p, a, playable);
}
function selectDetailTab(name, focus = false) {
  detailTab = name;
  $$('[role="tab"][data-detail-tab]').forEach(t => {const on = t.dataset.detailTab === name; t.setAttribute('aria-selected', on); t.tabIndex = on ? 0 : -1; if (on && focus) t.focus();});
  $$('#detail-content .tab-panel').forEach(panel => panel.hidden = panel.id !== 'panel-' + name);
}
function wireDetail(p, a, playable) {
  const box = $('#detail-content');
  $$('[data-detail-tab]', box).forEach(b => b.onclick = () => selectDetailTab(b.dataset.detailTab, b.getAttribute('role') !== 'tab'));
  $('.tabs', box).addEventListener('keydown', e => {
    const keys = ['ArrowRight','ArrowLeft','Home','End']; if (!keys.includes(e.key)) return; e.preventDefault();
    const list = $$('[role="tab"]', e.currentTarget), i = list.findIndex(t => t.getAttribute('aria-selected') === 'true');
    const next = e.key === 'Home' ? 0 : e.key === 'End' ? list.length - 1 : (i + (e.key === 'ArrowRight' ? 1 : -1) + list.length) % list.length;
    selectDetailTab(list[next].dataset.detailTab, true);
  });
  $$('.ev-ref', box).forEach(b => b.onclick = () => {selectDetailTab('evidence'); const row = $('#ev-' + CSS.escape(b.dataset.evidence)); if (row) {row.classList.add('flash'); row.scrollIntoView({block:'center'}); setTimeout(() => row.classList.remove('flash'), 1600);}});
  if (isAd(p)) {
    const load = index => {const target = $('#embed'); target.replaceChildren(); const media = p.media[index];
      const say = text => {const s = document.createElement('p'); s.className = 'muted'; s.textContent = text; target.append(s);};
      if (!media || !safeHTTPS(media.url)) return say('No playable media returned. Open the original library link.');
      let el; if (media.type === 'video') {el = document.createElement('video'); el.controls = true; el.preload = 'metadata';} else if (media.type === 'image') {el = document.createElement('img'); el.alt = 'Collected ad creative';} else return say('Unsupported media type. Open the original library link.');
      el.src = safeHTTPS(media.url); el.referrerPolicy = 'no-referrer'; el.addEventListener('error', () => {target.replaceChildren(); say('Media unavailable — the returned URL may have expired. Open the original library link.');}); target.append(el);};
    $('#load-ad-media')?.addEventListener('click', () => load(0));
    $$('[data-media-index]', box).forEach(b => b.onclick = () => load(Number(b.dataset.mediaIndex)));
  } else {
    $('#load-embed')?.addEventListener('click', () => loadEmbed(p));
    $$('[data-media-index]', box).forEach(b => b.onclick = () => loadReferenceMedia(p, Number(b.dataset.mediaIndex)));
  }
  if (playable) {const video = document.createElement('video'); video.controls = true; video.preload = 'metadata'; video.src = playable.url; video.id = 'analysis-preview'; $('#embed').replaceChildren(video);}
  $('#adapt-one').onclick = () => {closeDetail(); openAdapt([p.id]);};
  $('#analyze-reference').onclick = () => {closeDetail(); openAnalysis([p.id]);};
  $('#watch-reference').onclick = async () => {if (await action('watch', {id:p.id, watching:!isWatched(p)}, isWatched(p) ? 'Creator removed from watchlist' : 'Creator watched. The next search plan includes them; nothing runs automatically.')) renderDetail(findRef(p.id));};
  $('#copy-reference').onclick = async () => {
    const text = ['$daily-content', 'Use this reference to create an original adaptation for the current approved brief.', 'Source: ' + (p.original_url || p.url), 'Source evidence: ' + JSON.stringify({source_kind:p.source_kind, provenance:p.provenance, media:p.media, gaps:p.gaps}), 'Reference ID: ' + p.id,
      'Breakdown: ' + JSON.stringify(a || {status:'not_analyzed'}), 'Do not copy source footage or unverified claims. Use the Content Studio bridge for production.'].join('\n');
    try {await navigator.clipboard.writeText(text); toast('Agent brief copied');} catch {toast('Clipboard unavailable; export research to share the breakdown', 'error');}
  };
  $('#use-script')?.addEventListener('click', () => {closeDetail(); openAdapt([p.id], a.brief_hash === state.brief_hash ? a.adaptation_script.text : '');});
  const q = $('#transcript-query');
  if (q) q.oninput = e => {const term = e.target.value.trim().toLowerCase(); let n = 0;
    $$('[data-transcript-text]', box).forEach(row => {const hit = row.dataset.transcriptText.includes(term); row.hidden = !hit; if (hit) n++; row.classList.toggle('hit', !!term && hit);});
    $('#transcript-count').textContent = term ? `${n} of ${a.transcript.length} lines match` : plural(a.transcript.length, 'line');};
  $$('[data-seek]', box).forEach(b => b.onclick = () => {const video = $('#analysis-preview'); if (video) {video.currentTime = Number(b.dataset.seek); video.play().catch(() => {}); video.focus();}});
  selectDetailTab(detailTab);
}
function loadReferenceMedia(p, index = 0) {
  const container = $('#embed'), media = p.media?.[index]; container.replaceChildren();
  const say = text => {const message = document.createElement('p'); message.className = 'notice'; message.textContent = text; container.append(message);};
  if (!media || !safeHTTPS(media.url)) return say('No valid supplied media. Open the original source.');
  const link = document.createElement('a'); link.href = media.url; link.textContent = 'Open supplied media ↗'; link.target = '_blank'; link.rel = 'noopener noreferrer'; container.append(link);
  const el = document.createElement(media.type === 'image' ? 'img' : 'video');
  if (media.type === 'image') el.alt = 'Supplied reference image';
  else {
    el.controls = true; el.preload = 'metadata';
    if (media.type === 'hls' && !el.canPlayType('application/vnd.apple.mpegurl') && !el.canPlayType('application/x-mpegURL')) {
      return say('This browser cannot play HLS natively. Open the supplied stream in an HLS-capable browser/player, or provide an authorized MP4/local clip. Manifest availability does not verify playback or transcript.');
    }
  }
  el.addEventListener('error', () => {el.remove(); say('Media failed to load or decode. It may be expired, inaccessible, or unsupported. Open the original source or supply an authorized local clip; no transcript or timing was inferred.');});
  el.src = media.url; el.referrerPolicy = 'no-referrer'; container.append(el);
}
function loadEmbed(p) {
  if (p.media?.length) return loadReferenceMedia(p);

  const container = $('#embed'); container.replaceChildren();
  if (p.platform === 'tiktok') {
    const id = p.id.split(':')[1]; if (!/^\d+$/.test(id)) {container.textContent = 'Preview unavailable. Open the original post.'; return;}
    const iframe = document.createElement('iframe'); iframe.src = `https://www.tiktok.com/player/v1/${id}?autoplay=0&controls=1`; iframe.title = 'TikTok original post'; iframe.allow = 'fullscreen'; iframe.referrerPolicy = 'no-referrer'; container.append(iframe);
  } else if (p.platform === 'youtube') {
    const id = p.id.split(':')[1];
    if (!/^[\w-]{11}$/.test(id)) {container.textContent = 'Invalid YouTube reference. Open the original source.'; return;}
    container.classList.add('landscape-player');
    const iframe = document.createElement('iframe'); iframe.src = `https://www.youtube.com/embed/${id}?autoplay=0`; iframe.title = 'YouTube original video'; iframe.allow = 'fullscreen'; iframe.referrerPolicy = 'strict-origin-when-cross-origin'; container.append(iframe);
  } else if (p.platform === 'instagram') {
    const quote = document.createElement('blockquote'); quote.className = 'instagram-media'; quote.dataset.instgrmPermalink = p.url; quote.dataset.instgrmVersion = '14';
    const link = document.createElement('a'); link.href = p.url; link.textContent = 'View original on Instagram'; link.target = '_blank'; link.rel = 'noopener noreferrer'; quote.append(link); container.append(quote);
    if (window.instgrm) window.instgrm.Embeds.process();
    else if (!$('#instagram-script')) {const script = document.createElement('script'); script.id = 'instagram-script'; script.src = 'https://www.instagram.com/embed.js'; script.async = true; document.body.append(script);}
  } else container.textContent = previewNote(p);
}
function closeDetail() {$('#detail-dialog').close();}

// ── Analysis & adaptation dialogs ────────────────────────────────────────────
function handoffText(job, kind) {
  if(kind.startsWith('growth_')) return `$daily-content\nComplete ${kind} handoff ${job.id}. Read ${job.directory}/input.json and prompt.txt. Complete through bridge.py --runtime ${job.directory.split('/jobs/')[0]}/.runtime.json send complete. Preserve brand context; no publishing or new paid collection.`;
  return kind === 'produce'
    ? `$daily-content\nComplete the Content Studio produce handoff ${job.id} with the selected installed production skill. Read ${job.directory}/input.json and prompt.txt. Use the running studio bridge at ${state.workspace}/.runtime.json to complete the job with checked artifacts inside the job folder. Missing capture or paid generation is needs_input with exact requirements; do not leave the job running. No paid generation or publishing is approved by this handoff.`
    : `$daily-content\n$video-audio-analysis\nComplete the Content Studio analyze_content handoff ${job.id}. Read ${job.directory}/input.json and prompt.txt. Use the running studio bridge at ${state.workspace}/.runtime.json to complete the job with evidence-backed analyses. Do not leave the job running if access is missing; return needs_input with exact requirements. No paid inference is approved by this handoff.`;
}
function runnerOptions(select) {
  const worker = select.querySelector('option[value="worker"]');
  worker.disabled = !state.connections.agent; worker.textContent = state.connections.agent ? 'Local Codex worker' : 'Local Codex worker — not enabled (--enable-agent)';
  select.value = state.connections.agent ? 'worker' : 'chat';
}
function openAnalysis(ids) {
  analysisIds = ids; $('#analysis-form').hidden = false; $('#analysis-handoff').hidden = true; $('#copy-analysis-handoff').hidden = true;
  $('#analysis-context').textContent = ids.length === 1 ? findRef(ids[0])?.title || '1 reference' : `${ids.length} selected references`;
  runnerOptions($('#analysis-runner')); $('#analysis-instructions').value = ''; $('#analysis-dialog').showModal();
}
function openAdapt(ids, instructions = '') {
  adaptIds = ids;
  $('#adapt-context').textContent = `${plural(ids.length, 'reference')} · for ${briefValue('name') || 'your saved brief'}`;
  const routes = ['video-edit','hyperframes','tesseract-motion','post-to-video','static-ads','ugc-video','dreamina-canvas-cli'].filter(r => state.connections.skills[r]);
  $('#production-route').innerHTML = routes.length ? routes.map(r => `<option value="${r}">${r}</option>`).join('') : '<option value="">No production skill installed</option>';
  $('#adapt-submit').disabled = !routes.length;
  const analyses = ids.map(id => state.analyses?.[id]).filter(Boolean), staleOnes = analyses.filter(x => x.brief_hash !== state.brief_hash);
  if (!instructions && ids.length === 1 && analyses[0]?.brief_hash === state.brief_hash) instructions = analyses[0]?.adaptation_script?.text || '';
  $('#adapt-stale').hidden = !staleOnes.length && !!routes.length;
  $('#adapt-stale').textContent = !routes.length ? 'Install a production skill (for example video-edit or hyperframes) to create drafts.' : `${plural(staleOnes.length, 'breakdown')} came from a different or unknown brief, so ${staleOnes.length === 1 ? 'its' : 'their'} adaptation script was not prefilled.`;
  runnerOptions($('#adapt-runner'));
  $('#adapt-form').hidden = false; $('#adapt-handoff-box').hidden = true;
  $('#production-instructions').value = instructions; $('#adapt-dialog').showModal();
}

const JOB_LABEL = {analytics_prepare:'Analytics plan',growth_visual:'Visual content package',refresh_previews:'Preview refresh',growth_content_job:'Practical content briefs', growth_profile_job:'Profile conversion review', growth_analyze:'Conversation opportunities', growth_draft:'Growth drafts', growth_voice_job:'Voice proposal', research:'identity research', prepare:'organic search planning', prepare_ads:'advertiser scope research', analyze:'fit analysis'};
async function startJob(kind, message, body = {}) {
  if (activeJob()) {toast('Another job is active. Wait for it to finish before starting another.', 'error'); return false;}
  if (state.connections.agent) {if (await action(kind, body, message)) {switchView('production'); return true;} return false;}
  const job = await action('handoff', {...body,kind}, `Handoff created for ${JOB_LABEL[kind]}`);
  if (!job) return false;
  $('#handoff-context').textContent = `The local Codex worker is not enabled, so this ${JOB_LABEL[kind]} job was assigned to the current Codex chat. Paste the prompt there; the studio shows the result when the chat completes it.`;
  $('#handoff-text').textContent = `$daily-content\nComplete the Content Studio ${kind} handoff ${job.id}. Read ${job.directory}/input.json and prompt.txt and follow the job contract. Complete it through the running studio bridge at ${state.workspace}/.runtime.json (bridge.py send complete). Missing access is blocked or needs_input with exact requirements; do not leave the job running. No paid calls, publishing or account changes are approved by this handoff.`;
  $('#handoff-dialog').showModal(); return true;
}
$('#copy-handoff').onclick = async () => {try {await navigator.clipboard.writeText($('#handoff-text').textContent); toast('Handoff prompt copied');} catch {toast('Select and copy the visible prompt', 'error');}};

// ── Brief ────────────────────────────────────────────────────────────────────
function renderBrief() {
  const form = $('#brief-form');
  ['name','identity','audience','goal','positioning','constraints'].forEach(key => form.elements[key].value = briefValue(key) || (key === 'identity' ? 'unknown' : ''));
  const sources = state.brief.sources || []; form.elements.sources.value = sources.map(s => typeof s === 'string' ? s : s.url).join('\n');
  const evidence = state.brief.evidence || [];
  $('#brief-evidence').innerHTML = evidence.length ? evidence.map(e => `<div class="evidence-row"><div class="evidence-head"><b>${escapeHTML(e.field)}</b><span class="kind ${escapeHTML(e.kind)}">${escapeHTML(e.kind)}</span>${e.confidence ? `<span class="conf">${escapeHTML(e.confidence)} confidence</span>` : ''}</div><p>${escapeHTML(e.text)}</p>${(e.sources || []).map(s => safeHTTPS(s) ? `<a href="${escapeHTML(safeHTTPS(s))}" target="_blank" rel="noopener noreferrer">${escapeHTML(new URL(safeHTTPS(s)).hostname)} ↗</a>` : '').join(' ')}</div>`).join('') : '<p class="muted">No evidence yet. <b>Research from my links</b> proposes a sourced brief; your own entries are kept.</p>';
  renderDirty();
}
function readBrief() {
  const values = Object.fromEntries(new FormData($('#brief-form')));
  values.sources = values.sources.split('\n').map(v => v.trim()).filter(Boolean);
  for (const url of values.sources) if (!safeHTTPS(url)) throw new Error('Use complete HTTPS website and social URLs');
  const evidence = (state.brief.evidence || []).filter(e => values[e.field] === briefValue(e.field));
  return {...values, evidence};
}

// ── Search plans ─────────────────────────────────────────────────────────────
const activeJob = () => state.jobs.some(j => ACTIVE.includes(j.status));
function stepper(el, steps) {el.innerHTML = steps.map(([label, s], i) => `<li class="${s}"><span>${i + 1}</span>${escapeHTML(label)}</li>`).join('');}
function renderPlanFields() {
  const plan = state.plan; if (!plan) return;
  const form = $('#plan-form');
  ['audience','goal','date_range','max_posts'].forEach(k => form.elements[k].value = plan[k]);
  ['categories','industries','segments','keywords','platforms'].forEach(k => form.elements[k].value = plan[k].join(', '));
  form.elements.budget.value = plan.budget_micro_usd / 1e6;
}
function renderPlanStatus() {
  const plan = state.plan; $('#plan-empty').hidden = !!plan; $('#plan-form').hidden = !plan;
  const approved = !!(state.approval && !state.approval.used);
  stepper($('#organic-steps'), [['Prepare plan', plan ? 'done' : 'current'], ['Review & save', !plan ? '' : planDirty ? 'current' : 'done'], ['Approve exact scope', approved ? 'done' : plan && !planDirty ? 'current' : ''], ['Run once', approved ? 'current' : '']]);
  if (!plan) return;
  $('#request-summary').textContent = `${plural(plan.requests.length, 'explicit request')} · up to ${plan.max_posts} posts · ${money(plan.requests.reduce((n,r) => n + r.max_cost_micro_usd, 0))} summed request ceilings · ${money(plan.budget_micro_usd)} total ceiling`;
  $('#request-details').textContent = JSON.stringify(plan.requests, null, 2);
  $('#approve-plan').disabled = !plan.requests.length || approved;
  const reasons = [!approved && (state.approval?.used ? 'The previous approval was used. Review and approve again for another run.' : 'Approve this exact plan first.'), !state.connections.treg && 'Treg is not configured on this server (TREG_TOKEN). Import research instead, or restart the server with access.', activeJob() && 'Another job is active. Wait for it to finish.'].filter(Boolean);
  $('#run-search').disabled = !!reasons.length;
  $('#run-search-hint').hidden = !reasons.length || (reasons.length === 1 && !approved && !state.approval?.used);
  $('#run-search-hint').textContent = reasons.join(' ');
  $('#approval-status').textContent = planDirty ? 'Unsaved changes — saving clears approval' : approved ? 'Approved for one run' : state.approval?.used ? 'Previous approval used' : 'Awaiting your approval';
  $('#approval-status').className = 'form-status ' + (planDirty ? 'warn' : approved ? 'ok' : '');
}
function renderPlan() {renderPlanFields(); renderPlanStatus();}
function readPlan() {
  const values = Object.fromEntries(new FormData($('#plan-form')));
  ['categories','industries','segments','keywords','platforms'].forEach(k => values[k] = values[k].split(',').map(s => s.trim()).filter(Boolean));
  values.max_posts = Number(values.max_posts); values.budget_micro_usd = Math.round(Number(values.budget) * 1e6); delete values.budget;
  return {...state.plan, ...values};
}
function renderAdPlanFields() {const p = state.ad_plan, f = $('#ad-plan-form'); if (p) for (const k of ['advertiser','page_id','page_id_source','country','max_scrolls','goal']) f.elements[k].value = p[k];}
function renderAdPlanStatus() {
  const p = state.ad_plan, approved = !!(state.ad_approval && !state.ad_approval.used);
  stepper($('#ad-steps'), [['Verify advertiser', p ? 'done' : 'current'], ['Review & save', !p ? '' : adPlanDirty ? 'current' : 'done'], ['Approve exact scope', approved ? 'done' : p && !adPlanDirty ? 'current' : ''], ['Collect once', approved ? 'current' : '']]);
  $('#approve-ad-plan').disabled = !p || approved || !state.connections.ads_package; $('#run-ad-search').disabled = !approved;
  $('#ad-approval-status').textContent = adPlanDirty ? 'Unsaved changes — saving clears approval' : approved ? 'Approved for one collection' : state.ad_approval?.used ? 'Previous approval used' : p ? 'Awaiting your approval' : 'Save the verified advertiser scope';
  $('#ad-approval-status').className = 'form-status ' + (adPlanDirty ? 'warn' : approved ? 'ok' : '');
  const hint = !state.connections.ads_package ? 'The updated competitor-ad-research package is not installed for this server.' : approved ? 'Collection runs through a granted adradar_collect tool. Without it the job reports the missing grant.' : '';
  $('#ad-run-hint').hidden = !hint; $('#ad-run-hint').textContent = hint;
}
function readAdPlan() {const p = Object.fromEntries(new FormData($('#ad-plan-form'))); p.max_scrolls = Number(p.max_scrolls); return p;}
function renderRunHistory() {
  $('#run-history').innerHTML = state.runs.length ? state.runs.slice().reverse().map(r => `<div class="run"><span class="status ${escapeHTML(r.status)}">${escapeHTML(String(r.status).replaceAll('_',' '))}</span><span>${r.kind === 'ads' ? 'Meta ads' : 'Organic'} · ${plural((r.posts || r.ads || []).length, r.kind === 'ads' ? 'ad' : 'post')}${r.kind === 'ads' ? '' : ' · ' + (r.collection_evidence || []).length + ' raw evidence batches · reported cost ' + money(r.cost_micro_usd)}</span><span class="muted">${escapeHTML(dateTime(r.at))}</span>${(r.gaps || []).length ? `<p class="small muted">${escapeHTML(r.gaps.join('; '))}</p>` : ''}</div>`).join('') : '<p class="muted small">No collections yet. Imported AdRadar results also appear here.</p>';
}
function renderSearch() {if (!planDirty) renderPlanFields(); renderPlanStatus(); if (!adPlanDirty) renderAdPlanFields(); renderAdPlanStatus(); renderRunHistory();}
function searchPanel(ads) {
  $('#organic-search-panel').hidden = ads; $('#ad-search-panel').hidden = !ads;
  [['#organic-search-tab', !ads], ['#ad-search-tab', ads]].forEach(([q, on]) => {$(q).classList.toggle('selected', on); $(q).setAttribute('aria-pressed', on);});
  renderSearch();
}

// ── Production ───────────────────────────────────────────────────────────────
const KIND = {analytics_collect:'Analytics collection',analytics_prepare:'Analytics plan',growth_visual:'Visual content',refresh_previews:'Preview refresh',produce:'Production draft', analyze_content:'Content analysis', analyze:'Fit analysis', research:'Identity research', prepare:'Organic search plan', prepare_ads:'Advertiser scope', collect_ads:'Meta ad collection', search:'Organic collection'};
const HINT = {needs_input:'Provide what the summary asks for, then request a revision or start a new job.', blocked:'The job stopped. Inspect saved receipts and artifacts before retrying.', interrupted:'The server restarted during this job. Review its local artifacts before retrying.', partial:'Some output is usable; gaps are listed in the summary.', no_data:'The run completed and found nothing in scope.', running:'Working… this page updates automatically.', queued:'Waiting to start.'};
function jobMatches(j) {return jobFilter === 'all' || (jobFilter === 'active' ? ACTIVE : jobFilter === 'attention' ? ATTENTION : DONE).includes(j.status);}
function artifactHTML(a) {
  const url = escapeHTML(a.url), label = escapeHTML(a.label);
  const media = /\.(mp4|webm)$/i.test(a.path) ? `<video src="${url}" controls preload="metadata"></video>` : /\.(png|jpg|jpeg|webp)$/i.test(a.path) ? `<img src="${url}" alt="${label}" loading="lazy">` : /\.(mp3|wav)$/i.test(a.path) ? `<audio src="${url}" controls preload="metadata"></audio>` : '';
  return media ? `<figure class="artifact media">${media}<figcaption><span>${label}</span><a class="btn ghost small" href="${url}" download>Download</a></figcaption></figure>`
    : `<a class="artifact file" href="${url}" download><span class="file-ext">${escapeHTML((a.path.split('.').pop() || '').toUpperCase())}</span><span>${label}</span><span aria-hidden="true">↓</span></a>`;
}
function renderJobs() {
  const jobs = state.jobs.slice().reverse(), active = jobs.filter(j => ACTIVE.includes(j.status)).length;
  $('#job-count').textContent = active; $('#job-count').classList.toggle('is-zero', !active);
  $('#jobs-all').textContent = jobs.length; $('#jobs-active').textContent = active;
  $('#jobs-attention').textContent = jobs.filter(j => ATTENTION.includes(j.status)).length; $('#jobs-done').textContent = jobs.filter(j => DONE.includes(j.status)).length;
  $$('[data-job-filter]').forEach(b => {const on = b.dataset.jobFilter === jobFilter; b.classList.toggle('selected', on); b.setAttribute('aria-pressed', on);});
  if (view !== 'production') return;
  // Re-render only when jobs change, and never under a playing draft: a poll must not reset playback.
  const key = JSON.stringify([jobFilter, state.jobs, allReferences().map(p => [p.id, p.creator, p.title])]);
  if (key === lastJobsKey) return;
  const playing = $$('#jobs video, #jobs audio').find(v => !v.paused && !v.ended);
  if (playing) {playing.addEventListener('pause', renderJobs, {once:true}); playing.addEventListener('ended', renderJobs, {once:true}); return;}
  lastJobsKey = key;
  const shown = jobs.filter(jobMatches), focus = rememberFocus($('#jobs'));
  $('#jobs').innerHTML = shown.length ? shown.map(j => {
    const refs = (j.payload?.posts || []).map(p => p.id), media = j.artifacts.filter(a => /\.(mp4|webm|png|jpe?g|webp|mp3|wav)$/i.test(a.path)), files = j.artifacts.filter(a => !media.includes(a));
    return `<article class="job status-${escapeHTML(j.status)}">
      <div class="job-head"><span class="status ${escapeHTML(j.status)}">${escapeHTML(j.status.replaceAll('_',' '))}</span><h3>${escapeHTML(KIND[j.kind] || j.kind)}</h3>${j.payload?.route ? `<span class="chip">${escapeHTML(j.payload.route)}</span>` : ''}<span class="chip">${j.runner === 'codex-chat' ? 'Current Codex chat' : j.kind === 'search' ? 'Server collector' : 'Local worker'}</span><time class="muted" datetime="${escapeHTML(j.created_at)}">${escapeHTML(dateTime(j.created_at))}</time></div>
      <p class="job-summary">${escapeHTML(j.summary || 'Waiting to start')}</p>
      ${HINT[j.status] ? `<p class="hint">${escapeHTML(HINT[j.status])}</p>` : ''}
      ${j.kind === 'produce' && j.payload?.instructions ? `<details class="disclosure"><summary>Direction</summary><pre>${escapeHTML(j.payload.instructions)}</pre></details>` : ''}
      ${media.length ? `<div class="artifact-grid">${media.map(artifactHTML).join('')}</div>` : ''}
      ${files.length ? `<div class="artifact-files">${files.map(artifactHTML).join('')}</div>` : ''}
      <div class="job-foot">${refs.length ? `<span class="muted small">${refs.length > 4 ? `${refs.length} references, incl.` : 'From'}</span>${refs.slice(0, 4).map(id => findRef(id) ? `<button class="ref-pill" data-open="${escapeHTML(id)}" title="${escapeHTML(findRef(id).title)}">${escapeHTML(findRef(id).creator || findRef(id).title || id)}</button>` : `<span class="chip">${escapeHTML(id)} (removed)</span>`).join('')}` : ''}
        <span class="spacer"></span>${j.kind === 'produce' && !ACTIVE.includes(j.status) ? `<button class="btn accent small" data-revise="${escapeHTML(j.id)}">Request a revision</button>` : ''}<button class="text-button small" data-copy-id="${escapeHTML(j.id)}" title="Copy job ID">ID ${escapeHTML(j.id.slice(0, 8))}</button></div>
    </article>`;
  }).join('') : jobs.length ? '<div class="notice">No jobs in this filter.</div>' : '<div class="empty-filter"><h3>Your production queue is clear.</h3><p>Select references in Discovery and choose <b>Adapt for me</b>. Research, planning and analysis jobs appear here too.</p><button class="btn ghost small" data-view="library">Go to Discovery</button></div>';
  if (focus) $(focus)?.focus({preventScroll:true});
}

// ── Refresh & connections ────────────────────────────────────────────────────
async function refresh() {
  const epoch=brandEpoch;
  const next = await api('state'), json = JSON.stringify(next);
  if(epoch!==brandEpoch)return;
  if (json === lastStateJSON) return;
  lastStateJSON = json; state = next; renderBrands();
  document.body.classList.remove('is-loading'); $('#loading').hidden = true;
  $('#workspace-name').textContent = briefValue('name') || 'Untitled workspace';
  const c = state.connections;
  [['treg', c.treg, c.treg ? 'Treg token configured' : 'Treg not configured'], ['agent', c.agent, c.agent ? 'Codex worker enabled' : 'Codex worker off · chat handoff'], ['ads', c.ads_package, c.ads_package ? 'Ads package ready' : 'Ads package missing']]
    .forEach(([k, ok, text]) => {$(`#${k}-status`).textContent = text; $(`#${k}-dot`).classList.toggle('connected', !!ok);});
  const via = c.agent ? 'Starts one bounded local Codex worker job' : 'Local worker off: creates a handoff for the current Codex chat';
  ['#research-identity', '#prepare-plan', '#prepare-ad-plan', '#analyze'].forEach(q => $(q).title = via);
  syncFilters(); renderCards(); renderJobs();
  if(typeof renderWorkflow==='function')renderWorkflow();
  if (view === 'growth' || view === 'production') renderGrowth();
  if (view === 'search') renderSearch();
  if (view === 'brief' && !briefDirty) renderBrief();
}
function showConnections() {
  const c = state.connections, skills = Object.entries(c.skills).filter(([,v]) => v).map(([k]) => k);
  const row = (ok, title, text) => `<div class="conn-row"><i class="${ok ? 'connected' : ''}"></i><div><b>${title}</b><p>${text}</p></div></div>`;
  $('#connections-content').innerHTML = row(c.treg, 'Treg (organic search)', c.treg ? 'A server token is configured. Live access is verified only when an approved request succeeds.' : 'No server connection. Configure TREG_TOKEN, --treg-token-file, or the shared ~/.config/content-studio/connections.json. A logged-in Treg CLI does not automatically authenticate this server. Credentials never reach the browser.')
    + row(c.ads_package, 'AdRadar (Meta ads)', c.ads_package ? 'Normalizer ready. Live collection needs an adradar_collect tool granted to the executing agent; imports work now.' : 'Install the updated competitor-ad-research package.')
    + row(c.agent, 'Local Codex worker', c.agent ? 'Enabled. Each button starts one bounded job; authentication and tool availability are checked when it runs.' : 'Not enabled. Use “Current Codex chat” handoffs, or restart with --enable-agent and an authenticated Codex CLI.')
    + row(c.analysis_skill, 'video-audio-analysis skill', c.analysis_skill ? 'Installed for timed transcripts and frame analysis (inference needs separate approval).' : 'Not installed; breakdowns rely on supplied captions and local frames.')
    + row(skills.length, 'Production skills', skills.length ? escapeHTML(skills.join(', ')) : 'None installed.')
    + `<p class="small muted">Project data: <code>${escapeHTML(state.workspace)}</code></p><p class="small muted">Nothing publishes automatically. Search approval does not authorize media-generation spending.</p>`;
  $('#connections-dialog').showModal();
}

// ── Events ───────────────────────────────────────────────────────────────────
document.addEventListener('click', async e => {
  const nav = e.target.closest('[data-view]'); if (nav) {switchView(nav.dataset.view); if (nav.dataset.searchTab) searchPanel(nav.dataset.searchTab === 'ads');}
  const close = e.target.closest('[data-close]'); if (close) $('#' + close.dataset.close).close();
  const open = e.target.closest('[data-open]'); if (open) openDetail(open.dataset.open);
  const save = e.target.closest('[data-save]');
  if (save) openSaveReference(save.dataset.save);
  const revise = e.target.closest('[data-revise]');
  if (revise) {const job = state.jobs.find(j => j.id === revise.dataset.revise); openAdapt(job.payload.posts.map(p => p.id), `Revise the previous draft in jobs/${job.id}.\nOriginal direction: ${job.payload.instructions}\nRequested changes: `);}
  const clear = e.target.closest('[data-clear-filter]'); if (clear) {const el = $('#' + clear.dataset.clearFilter); el.value = ''; renderCards(); $('#query').focus();}
  if (e.target.closest('[data-reset-filters]')) {resetFilters(); renderCards();}
  const jf = e.target.closest('[data-job-filter]'); if (jf) {jobFilter = jf.dataset.jobFilter; renderJobs();}
  const copy = e.target.closest('[data-copy-id]'); if (copy) {try {await navigator.clipboard.writeText(copy.dataset.copyId); toast('Job ID copied');} catch {toast(copy.dataset.copyId);}}
  if (e.target.tagName === 'DIALOG') {const r = e.target.getBoundingClientRect(); if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) e.target.close();} // backdrop click
});
document.addEventListener('change', e => {if (e.target.dataset.select) {e.target.checked ? selected.add(e.target.dataset.select) : selected.delete(e.target.dataset.select); renderSelection();}});
$('#detail-dialog').addEventListener('close', () => {
  $('#detail-content').replaceChildren();
  const opener = detailId && ($(`#cards [data-open="${CSS.escape(detailId)}"]:not([tabindex="-1"])`) || $(`[data-open="${CSS.escape(detailId)}"]`));
  detailId = null; opener?.focus({preventScroll:false});
});
$('#brief-form').addEventListener('input', () => {briefDirty = true; renderDirty();});
$('#plan-form').addEventListener('input', () => {planDirty = true; renderDirty(); renderPlanStatus();});
$('#ad-plan-form').addEventListener('input', () => {adPlanDirty = true; renderDirty(); renderAdPlanStatus();});
$('#brief-form').onsubmit = async e => {e.preventDefault(); try {if (await action('brief', {brief:readBrief()}, 'Brief saved. Search approvals cleared.')) {briefDirty = false; renderBrief();}} catch (err) {toast(err.message, 'error');}};
$('#research-identity').onclick = async () => {try {const brief = readBrief(); if (!brief.sources.length) throw new Error('Add a website or social profile first'); if (activeJob()) throw new Error('Another job is active. Wait for it to finish before starting research.'); if (await action('brief', {brief}, '')) {briefDirty = false; renderDirty(); await startJob('research', 'Identity research started');}} catch (err) {toast(err.message, 'error');}};
$('#prepare-plan').onclick = async () => {if (!briefValue('name') && !state.brief.sources?.length) {toast('Add your identity and links first', 'error'); switchView('brief'); return;} await startJob('prepare', 'Search planning started');};
$('#plan-form').onsubmit = async e => {e.preventDefault(); if (await action('plan', {plan:readPlan()}, 'Plan saved. Review and approve this revision.')) {planDirty = false; renderDirty(); renderPlan();}};
$('#approve-plan').onclick = async () => {const current = readPlan(); if (JSON.stringify(current) !== JSON.stringify(state.plan)) {if (!await action('plan', {plan:current}, 'Plan saved')) return;} planDirty = false; renderDirty(); await action('approve', {}, 'Search approved for one run'); renderPlan();};
$('#run-search').onclick = async () => {if (JSON.stringify(readPlan()) !== JSON.stringify(state.plan)) {toast('Unsaved plan changes. Save and approve them before running.', 'error'); return;} if (await action('search', {}, 'Approved collection started')) switchView('production');};
$('#import-plan').onclick = async () => {try {if (await action('plan', {plan:JSON.parse($('#plan-json').value)}, 'Plan loaded for review')) {planDirty = false; renderDirty(); renderPlan();}} catch (err) {toast(err.message, 'error');}};
$('#import-file').onchange = async e => {try {const file = e.target.files[0]; if (!file) return; if (file.size > 5e6) throw new Error('Import must be under 5 MB'); const data = JSON.parse(await file.text()); await action('import', Array.isArray(data) ? {posts:data} : data.provenance?.provider === 'adradar' ? {adradar:data} : {posts:data.posts || [], ads:data.ads || [], analyses:data.analyses || {}, saved_lists:data.saved_lists || []}, 'Research imported. Approvals are never imported.');} catch (err) {toast(err.message, 'error');} finally {e.target.value = '';}};
$('#analyze').onclick = async () => {if (!allReferences().length) return toast('Collect or import references first', 'error'); await startJob('analyze', 'Fit analysis started');};
$('#all-posts').onclick = () => setShelf('organic'); $('#ad-posts').onclick = () => setShelf('ads'); $('#saved-posts').onclick = () => setShelf('saved');
function setShelf(value) {if (value !== 'saved') savedListId = ''; shortlist = value === 'saved'; shelf = value === 'saved' ? shelf : value; resetFilters(); renderCards();}
filterControls().forEach(el => el.addEventListener('input', renderCards));
$('#filters-toggle').onclick = () => {const panel = $('#filter-panel'); panel.hidden = !panel.hidden; $('#filters-toggle').setAttribute('aria-expanded', !panel.hidden); if (!panel.hidden) $('#filter-panel select:not([hidden])')?.focus();};
$('#clear-filters').onclick = () => {resetFilters(); renderCards(); $('#query').focus();};
$('#clear-selection').onclick = () => {selected.clear(); renderCards();};
$('#adapt-selected').onclick = () => openAdapt([...selected]);
$('#analyze-selected').onclick = () => openAnalysis([...selected]);
$('#adapt-form').onsubmit = async e => {
  e.preventDefault(); const chat = $('#adapt-runner').value === 'chat';
  const body = {ids:adaptIds, route:$('#production-route').value, instructions:$('#production-instructions').value};
  const result = await action(chat ? 'handoff' : 'produce', chat ? {kind:'produce', ...body} : body, chat ? 'Production handoff created' : 'Production job started');
  if (!result) return;
  if (chat) {$('#adapt-form').hidden = true; $('#adapt-handoff-box').hidden = false; $('#adapt-handoff').textContent = handoffText(result, 'produce');}
  else {$('#adapt-dialog').close(); switchView('production');}
};
$('#copy-adapt-handoff').onclick = async () => {try {await navigator.clipboard.writeText($('#adapt-handoff').textContent); toast('Handoff prompt copied');} catch {toast('Select and copy the visible prompt', 'error');}};
$('#analysis-form').onsubmit = async e => {
  e.preventDefault(); const chat = $('#analysis-runner').value === 'chat';
  const job = await action(chat ? 'handoff' : 'analyze_content', {kind:'analyze_content', ids:analysisIds, instructions:$('#analysis-instructions').value}, 'Content analysis started');
  if (!job) return;
  if (chat) {$('#analysis-form').hidden = true; $('#analysis-handoff').hidden = false; $('#copy-analysis-handoff').hidden = false; $('#analysis-handoff').textContent = handoffText(job, 'analyze');}
  else {$('#analysis-dialog').close(); switchView('production');}
};
$('#copy-analysis-handoff').onclick = async () => {try {await navigator.clipboard.writeText($('#analysis-handoff').textContent); toast('Handoff prompt copied');} catch {toast('Select and copy the visible prompt', 'error');}};
$('#export').onclick = () => {const blob = new Blob([JSON.stringify({schema_version:1, brand_id:state.active_brand_id, accounts:state.accounts, discovery_policy:state.discovery_policy, brief:state.brief, plan:state.plan, posts:state.posts.map(({performance,...p}) => p), ads:state.ads.map(({performance,...a}) => a), ad_plan:state.ad_plan, analyses:state.analyses, watchlist:state.watchlist, saved_lists:state.saved_lists, library_meta:state.library_meta, runs:state.runs, growth:state.growth, collection_evidence:state.collection_evidence}, null, 2)], {type:'application/json'}); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'organic-research.json'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); toast('Export downloaded. Import restores references and breakdowns; approvals are never exported.');};
$('#connection-help').onclick = showConnections;
$('#organic-search-tab').onclick = () => searchPanel(false); $('#ad-search-tab').onclick = () => searchPanel(true);
$('#ad-plan-form').onsubmit = async e => {e.preventDefault(); if (await action('ad_plan', {plan:readAdPlan()}, 'Ad scope saved; approval cleared')) {adPlanDirty = false; renderDirty(); renderSearch();}};
$('#approve-ad-plan').onclick = async () => {if (canonical(readAdPlan()) !== canonical(state.ad_plan)) {toast('Save ad plan changes before approval', 'error'); return;} adPlanDirty = false; renderDirty(); await action('approve_ads', {}, 'Ad search approved for one collection');};
$('#run-ad-search').onclick = async () => {if (canonical(readAdPlan()) !== canonical(state.ad_plan)) {toast('Save and approve changes before collection', 'error'); return;} if (await action('collect_ads', {}, 'AdRadar collection job started')) switchView('production');};
$('#prepare-ad-plan').onclick = async () => {await startJob('prepare_ads', 'Advertiser scope research started');};
document.addEventListener('keydown', e => {if (e.key === '/' && view === 'library' && !e.target.closest('input,textarea,select') && !$('dialog[open]')) {e.preventDefault(); $('#query').focus();}});

// ── Boot ─────────────────────────────────────────────────────────────────────
(async () => {
  if (matchMedia('(max-width: 820px)').matches) $('#intelligence').open = false; // keep cards above the fold on phones
  try {await session(); await refresh();}
  catch (e) {setOffline('Could not connect to the local studio: ' + e.message); $('#loading').hidden = true;}
  setInterval(async () => {try {await refresh();} catch {/* offline banner already shown */}}, 2500);
})();

// Named lists are workspace data, shared with the chat bridge.
function listOptions(first) {
  return `<option value="">${first}</option>` + savedLists().map(l => `<option value="${escapeHTML(l.id)}">${escapeHTML(l.name)} (${l.reference_ids.length})</option>`).join('');
}
function renderSavedListFilter() {
  if (!savedLists().some(l => l.id === savedListId)) savedListId = '';
  $('#saved-list-filter').innerHTML = listOptions('All saved');
  $('#saved-list-filter').value = savedListId;
}
$('#saved-list-filter').onchange = e => {savedListId = e.target.value; setShelf('saved');};
$('#manage-lists').onclick = () => {$('#edit-list').innerHTML = listOptions('New list'); $('#list-name').value = ''; $('#delete-list').disabled = true; $('#lists-dialog').showModal();};
$('#edit-list').onchange = e => {$('#list-name').value = savedLists().find(l => l.id === e.target.value)?.name || ''; $('#delete-list').disabled = !e.target.value;};
$('#list-editor').onsubmit = async e => {e.preventDefault(); const id = $('#edit-list').value;
  if (await action('saved_list', {operation:id ? 'rename' : 'create', id, name:$('#list-name').value}, 'List saved')) $('#lists-dialog').close();};
$('#delete-list').onclick = async () => {if (await action('saved_list', {operation:'delete', id:$('#edit-list').value}, 'List deleted; references remain saved')) $('#lists-dialog').close();};
function renderSaveChoices(checked) {
  $('#save-list-choices').innerHTML = savedLists().map(l => `<label class="saved-list-choice"><input type="checkbox" value="${escapeHTML(l.id)}" ${checked.includes(l.id) ? 'checked' : ''}> ${escapeHTML(l.name)}</label>`).join('') || '<p class="muted">No named lists yet. Create your first list below.</p>';
}
function openSaveReference(id) {
  savingReferenceId = id; $('#save-context').textContent = findRef(id)?.title || 'Reference';
  renderSaveChoices(savedLists().filter(l => l.reference_ids.includes(id)).map(l => l.id));
  $('#quick-list-name').value = ''; $('#unsave-reference').disabled = !findRef(id)?.saved;
  $('#save-dialog').showModal();
}
$('#quick-list-form').onsubmit = async e => {e.preventDefault();
  const checked = $$('#save-list-choices input:checked').map(el => el.value), previous = savedLists().map(l => l.id);
  if (await action('saved_list', {operation:'create', name:$('#quick-list-name').value}, 'List created')) {
    renderSaveChoices([...checked, ...savedLists().filter(l => !previous.includes(l.id)).map(l => l.id)]); $('#quick-list-name').value = '';
  }
};
async function saveReference(saved) {
  if (await action('save', {id:savingReferenceId, saved, list_ids:$$('#save-list-choices input:checked').map(el => el.value)}, saved ? 'Saved lists updated' : 'Removed from all saved')) {
    $('#save-dialog').close();
    if ($('#detail-dialog').open && detailId === savingReferenceId) renderDetail(findRef(detailId));
  }
}
$('#save-reference-form').onsubmit = e => {e.preventDefault(); saveReference(true);};
$('#unsave-reference').onclick = () => saveReference(false);

// Growth data is shared with the agent bridge; unsaved text survives polling.
let growthVoiceDirty = false, growthVoiceRevision, growthOutcomeDirty = false;
const growthDraftEdits = new Map();
function growthStatus(d) {return d.status === 'approved' && (!state.growth.voice.approved || d.voice_revision !== state.growth.voice.revision) ? 'draft' : d.status;}
function growthTab(name) {
  if(name==='review'){switchView('production');return;}
  $$('.growth-pane').forEach(el => el.hidden = el.id !== 'growth-' + name);
  $$('[data-growth-tab]').forEach(el => {const active = el.dataset.growthTab === name; el.classList.toggle('selected', active); el.setAttribute('aria-pressed', active);});
}
function renderGrowth() {
  const g = state.growth; renderContent(); renderAnalytics();
  $('#growth-collection-status').textContent = `${state.connections.treg ? 'Treg configured' : 'Treg not configured — open Connection details'} · ${(state.collection_evidence || []).length} collected evidence batches. Use Search for approved profile samples and conversation context; analysis never substitutes browser scraping.`;
  $('#growth-overview').innerHTML = [['Conversations',g.opportunities.length],['Ready for review',g.drafts.filter(d => growthStatus(d)==='draft').length],['Approved content',g.drafts.filter(d => growthStatus(d)==='approved').length],['Owned observations',g.outcomes.length]].map(([label,count]) => `<div><strong>${count}</strong><span>${label}</span></div>`).join('');
  const priority = {high:0, medium:1, low:2};
  $('#growth-opportunities').innerHTML = [...g.opportunities].sort((a,b)=>priority[a.priority]-priority[b.priority]).map(o => `<article class="panel growth-card"><div class="growth-card-head"><span class="badge accent">${escapeHTML(o.priority)} priority · inferred fit</span><a href="${escapeHTML(o.source_url)}" target="_blank" rel="noopener noreferrer" class="text-button">Open conversation ↗</a></div><h2>${escapeHTML(o.contribution)}</h2><p>${escapeHTML(o.context)}</p><p class="muted">${escapeHTML(o.rationale)}</p><details><summary>Source evidence · retrieved ${escapeHTML(date(o.observed_at))}</summary><p>${escapeHTML(o.evidence.join('\n'))}</p></details><button class="btn ghost small" data-growth-reply="${escapeHTML(o.id)}">Draft a contribution</button></article>`).join('') || '<div class="panel growth-empty"><h2>Find where you can be useful.</h2><p>Collect relevant references in Search, then analyze their conversation context. No opportunities are invented to fill this view.</p></div>';
  if (!growthVoiceDirty) {
    for (const k of ['guidance','boundaries','examples','feedback']) $('#growth-voice-form').elements[k].value=g.voice[k];
    growthVoiceRevision=g.revision;
  }
  $('#growth-voice-status').textContent = growthVoiceDirty ? 'Unsaved voice edits — polling keeps your text.' : `Revision ${g.voice.revision} · ${g.voice.approved ? 'Approved' : 'Needs review'}`;
  $('#growth-approve-voice').disabled=growthVoiceDirty || g.voice.approved;
  $('#growth-learn').disabled=growthVoiceDirty;
  const filter=$('#growth-review-filter').value;
  $('#growth-drafts').innerHTML = g.drafts.filter(d => filter==='all' || growthStatus(d)===filter).map(d => {
    const source=g.opportunities.find(o=>o.id===d.opportunity_id), edited=growthDraftEdits.get(d.id);
    return `<article class="panel growth-card"><div class="growth-card-head"><span class="kicker">${escapeHTML(d.platform)} · ${escapeHTML(d.kind)}</span><span class="badge">${escapeHTML(growthStatus(d))}${d.voice_revision!==g.voice.revision?' · voice changed':''}</span></div><p class="muted">${escapeHTML(d.hypothesis)}</p>${draftBriefHTML(d)}${visualPackageHTML(d)}<label>Draft copy<textarea rows="6" data-growth-edit="${escapeHTML(d.id)}">${escapeHTML(edited?.text ?? d.text)}</textarea></label><div class="actions"><button class="btn primary small" data-growth-save="${escapeHTML(d.id)}">Save revision</button><button class="btn accent small" data-growth-approve="${escapeHTML(d.id)}" ${edited || d.visual_package?.stale_reason || !g.voice.approved || d.voice_revision!==g.voice.revision ? 'disabled':''}>${d.visual_package?'Approve copy and visuals':'Approve saved copy'}</button><button class="btn ghost small" data-visual-draft="${escapeHTML(d.id)}" ${edited?'disabled':''}>${d.visual_package?'Revise visuals':'Create visuals'}</button><button class="btn ghost small" data-brand-adapt="${escapeHTML(d.id)}">Adapt for another brand</button><button class="btn ghost small" data-growth-copy="${escapeHTML(d.id)}">Copy saved draft</button><button class="text-button" data-growth-dismiss="${escapeHTML(d.id)}">Dismiss</button>${source?`<a class="text-button" href="${escapeHTML(source.source_url)}" target="_blank" rel="noopener noreferrer">Source ↗</a>`:''}</div><details><summary>Evidence · voice revision ${d.voice_revision}</summary><p>${escapeHTML(d.evidence.join('\n'))}</p></details></article>`;
  }).join('') || '<div class="panel growth-empty"><h2>Make your contribution specific.</h2><p>Save your voice and draft original posts or contextual replies. Every generated draft starts unapproved.</p></div>';
  const select=$('#growth-outcome-draft'), previous=select.value;
  select.innerHTML='<option value="">Choose a draft</option>'+g.drafts.map(d=>`<option value="${escapeHTML(d.id)}">${escapeHTML(d.platform+' · '+d.text.slice(0,75))}</option>`).join('');select.value=previous;
  $('#growth-outcomes').innerHTML = [...g.outcomes].reverse().map(o=>`<article class="panel growth-card"><div class="growth-card-head"><h2>${escapeHTML(o.metric)} · ${o.denominator===null?fmt(o.value):`${(o.value/o.denominator*100).toFixed(2)}% (${o.value}/${o.denominator})`}</h2><span class="badge">${escapeHTML(o.distribution)}</span></div><p>${escapeHTML(o.account)} · ${escapeHTML(o.platform)} · ${escapeHTML(o.definition)}</p><p class="muted">${escapeHTML(o.window_start)} → ${escapeHTML(o.window_end)}<br>${escapeHTML(o.attribution)} · Experiment ${escapeHTML(o.experiment_id)}</p><a class="text-button" href="${escapeHTML(o.source_url)}" target="_blank" rel="noopener noreferrer">Owned report ↗</a><details><summary>Evidence and lineage</summary><p>${escapeHTML(o.evidence.join('\n'))}</p><p>Draft ${escapeHTML(o.draft_id)}</p></details></article>`).join('') || '<div class="panel growth-empty"><h2>Measure what actually happened.</h2><p>Add an owned report after publishing. Counts stay separate from rates; unavailable data stays unknown. Nothing here implies a live analytics connection.</p></div>';
}
$('#growth-voice-form').oninput=()=>{if (!growthVoiceDirty) growthVoiceRevision=state.growth.revision;growthVoiceDirty=true;$('#growth-voice-status').textContent='Unsaved voice edits';$('#growth-approve-voice').disabled=true;$('#growth-learn').disabled=true;};
$('#growth-voice-form').onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));if(await action('growth_voice',{...data,revision:growthVoiceRevision},'Voice saved; review required')){growthVoiceDirty=false;renderGrowth();}};
$('#growth-approve-voice').onclick=async()=>{await action('growth_voice',{revision:state.growth.revision,approve:true},'Voice approved');};
$('#growth-learn').onclick=()=>startJob('growth_voice_job','Voice proposal started');
$('#growth-analyze').onclick=()=>startJob('growth_analyze','Conversation analysis started');
$('#growth-draft').onclick=()=>{const data=Object.fromEntries(new FormData($('#draft-context')));startJob('growth_draft','Drafting started',data).then(ok=>{if(ok)draftContextDirty=false;});};
$('#growth-review-filter').onchange=renderGrowth;
$('#growth-outcome-form').oninput=()=>{growthOutcomeDirty=true;};
$('#growth-outcome-form').onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));data.value=Number(data.value);data.denominator=data.denominator===''?null:Number(data.denominator);data.evidence=data.evidence.split('\n').map(s=>s.trim()).filter(Boolean);if(await action('growth_outcome',{...data,revision:state.growth.revision},'Owned observation recorded')){e.target.reset();growthOutcomeDirty=false;}};
document.addEventListener('input',e=>{const id=e.target.dataset.growthEdit;if(id){const prior=growthDraftEdits.get(id);growthDraftEdits.set(id,{text:e.target.value,revision:prior?.revision??state.growth.revision});e.target.closest('article').querySelector('[data-growth-approve]').disabled=true;}});
document.addEventListener('click',async e=>{
  const el=e.target.closest('[data-growth-tab],[data-growth-save],[data-growth-approve],[data-growth-dismiss],[data-growth-copy],[data-growth-reply]');if(!el)return;
  if(el.dataset.growthTab){growthTab(el.dataset.growthTab);return;}
  const id=el.dataset.growthSave||el.dataset.growthApprove||el.dataset.growthDismiss||el.dataset.growthCopy;
  if(el.dataset.growthSave){const draft=state.growth.drafts.find(d=>d.id===id),edit=growthDraftEdits.get(id);if(await action('growth_review',{revision:edit?.revision??state.growth.revision,id,text:edit?.text??draft.text},'Draft saved; approval cleared')){growthDraftEdits.delete(id);renderGrowth();}}
  if(el.dataset.growthApprove||el.dataset.growthDismiss){if(growthDraftEdits.has(id)){toast('Save your draft edits first','error');return;}await action('growth_review',{revision:state.growth.revision,id,status:el.dataset.growthApprove?'approved':'dismissed'},'Review updated');}
  if(el.dataset.growthCopy){try{await navigator.clipboard.writeText(state.growth.drafts.find(d=>d.id===id).text);toast('Saved draft copied — nothing published');}catch{toast('Select and copy the draft text','error');}}
  if(el.dataset.growthReply){if(activeJob())return toast('Another job is active','error');const kind='growth_draft',body={instructions:`Draft a useful reply only for opportunity ID ${el.dataset.growthReply}.`};const job=await action(state.connections.agent?kind:'handoff',{...body,kind},'Draft requested');if(!job)return;if(state.connections.agent)switchView('production');else{$('#handoff-context').textContent='Complete this draft in your current Codex chat.';$('#handoff-text').textContent=handoffText(job,kind);$('#handoff-dialog').showModal();}}
});

// Brands are selected per browser. Every request carries its destination explicitly.
let contentRevision=null, contentDirty=false, policyDirty=false, draftContextDirty=false, crossBrandDraft=null;
const brandName=id=>(state.brands||[]).find(b=>b.id===id)?.name||'Current brand';
function options(select,rows,empty='Choose') {const value=select.value;select.innerHTML=`<option value="">${escapeHTML(empty)}</option>`+rows.map(([id,label])=>`<option value="${escapeHTML(id)}">${escapeHTML(label)}</option>`).join('');select.value=value;}
function renderBrands(){
  const brands=state.brands||[{id:'default',name:briefValue('name')||'My brand',accounts:state.accounts||[],references:state.posts.length,drafts:state.growth.drafts.length}];
  activeBrand=state.active_brand_id||'default';localStorage.setItem('content-studio-brand',activeBrand);
  $('#brand-switcher').innerHTML='<option value="all">All brands</option>'+brands.map(b=>`<option value="${escapeHTML(b.id)}">${escapeHTML(b.name)}</option>`).join('');$('#brand-switcher').value=view==='brands'?'all':activeBrand;
  $('#brand-overview').innerHTML=brands.map(b=>`<article class="panel brand-tile"><span class="kicker">${b.active_jobs||0} active jobs</span><h2>${escapeHTML(b.name)}</h2><p>${b.references} references · ${b.drafts} drafts</p><p class="muted">${escapeHTML((b.accounts||[]).map(a=>a.platform+' · '+a.handle).join(', ')||'No publishing profiles added')}</p><button class="btn primary" data-open-brand="${escapeHTML(b.id)}">Open brand</button></article>`).join('');
}
async function chooseBrand(id){
  if(anyDirty()){toast('Save or clear your edits before switching brands','error');$('#brand-switcher').value=activeBrand;return;}
  if(id==='all'){switchView('brands');$('#brand-switcher').value='all';return;}
  brandEpoch++;activeBrand=id;lastStateJSON='';selected.clear();savedListId='';resetFilters();lastJobsKey='';
  analyticsPlanDirty=false;analyticsImportDirty=false;$('#analytics-plan-form').reset();$('#analytics-import-form').reset();$$('dialog[open]').forEach(d=>d.close());$('#content-brief-form').reset();$('#draft-context').reset();$('#growth-outcome-form').reset();
  await refresh();switchView('growth');growthTab('dashboard');
}
$('#brand-switcher').onchange=e=>chooseBrand(e.target.value);
$('#manage-brands').onclick=()=>{if(!state.brands)return toast('Restart with --multi-brand to manage brands','error');$('#rename-brand-form').elements.name.value=brandName(activeBrand);renderAccounts();$('#brand-dialog').showModal();};
function renderAccounts(){$('#brand-accounts').innerHTML='<h3>Publishing profiles</h3>'+(state.accounts||[]).map(a=>`<p>${escapeHTML(a.platform)} · ${escapeHTML(a.handle)} <a href="${escapeHTML(a.url)}" target="_blank" rel="noopener noreferrer">Profile ↗</a></p>`).join('');}
$('#new-brand-form').onsubmit=async e=>{e.preventDefault();const r=await action('brand_create',Object.fromEntries(new FormData(e.target)),'Brand created');if(r){e.target.reset();$('#brand-dialog').close();await chooseBrand(r.id);}};
$('#rename-brand-form').onsubmit=async e=>{e.preventDefault();await action('brand_rename',Object.fromEntries(new FormData(e.target)),'Brand renamed');};
$('#account-form').onsubmit=async e=>{e.preventDefault();const a={...Object.fromEntries(new FormData(e.target)),id:crypto.randomUUID()};if(await action('accounts',{accounts:[...(state.accounts||[]),a]},'Profile added; voice and copy require review')){e.target.reset();renderAccounts();}};
function briefHTML(b){return `<dl class="practical-brief">${[['audience','Who it helps'],['task','Reader task'],['save_reason','Why save or revisit'],['evidence_needed','Evidence needed'],['format','Format'],['next_action','Next action'],['hypothesis','Measurement hypothesis']].map(([k,label])=>`<div><dt>${label}</dt><dd>${escapeHTML(b[k]||'Not assessed')}</dd></div>`).join('')}</dl>`;}
function draftBriefHTML(d){return `<p class="muted">Publishing: ${escapeHTML(brandName(d.publishing_brand_id))}${d.account_id?' · '+escapeHTML((state.accounts||[]).find(a=>a.id===d.account_id)?.handle||'Account changed'):''} · Subject: ${escapeHTML(brandName(d.subject_brand_id))}${d.campaign_id?' · Campaign '+escapeHTML(d.campaign_id):''}</p>${d.adapted_from?'<p class="notice">Adapted from '+escapeHTML(brandName(d.adapted_from.source_brand_id))+' · source revision '+escapeHTML(d.adapted_from.source_revision)+'. Approval is separate.</p>':''}${d.content_brief?'<details><summary>Practical content brief</summary>'+briefHTML(d.content_brief)+'</details>':'<p class="muted">No practical-content brief attached to this draft.</p>'}`;}
function renderContent(){
  const g=state.growth,briefs=g.content_briefs||[];
  $('#content-briefs').innerHTML=briefs.map(b=>`<article class="panel growth-card"><div class="growth-card-head"><h2>${escapeHTML(b.task)}</h2><span class="badge">${escapeHTML(b.platform)}</span></div>${briefHTML(b)}<details><summary>Source evidence</summary><p>${escapeHTML(b.evidence.join('\n'))}</p></details><div class="actions"><button class="btn primary small" data-use-brief="${escapeHTML(b.id)}">Draft from this brief</button><button class="btn ghost small" data-edit-brief="${escapeHTML(b.id)}">Edit brief</button></div></article>`).join('')||'<div class="panel growth-empty"><h2>Useful beats generic.</h2><p>Collect references and supply your original insight. Then propose a reader task, the evidence it needs and a platform-appropriate format.</p></div>';
  if(!policyDirty)for(const el of $('#discovery-policy-form').elements)if(el.name)el.value=state.discovery_policy?.[el.name]??'';
  if(!draftContextDirty){options($('#draft-brief'),briefs.map(b=>[b.id,b.platform+' · '+b.task]),'No brief selected');options($('#draft-account'),(state.accounts||[]).map(a=>[a.id,a.platform+' · '+a.handle]),'Unassigned account');options($('#draft-subject'),(state.brands||[]).map(b=>[b.id,b.name]),'Current brand');}
  $('#practical-references').innerHTML=state.posts.slice(0,100).map(p=>{const m=p.practical_signals||{};return `<article class="panel"><div class="growth-card-head"><a href="${escapeHTML(sourceLink(p))}" target="_blank" rel="noopener noreferrer">${escapeHTML(p.title||p.creator||p.url)}</a><span class="badge">${escapeHTML(m.match||'unknown')}</span></div><p>${escapeHTML(p.platform)} · Bookmarks ${fmt(m.bookmarks)} · Saves ${fmt(m.saves)} · Views/followers ${m.views_per_follower==null?'unknown':m.views_per_follower.toFixed(1)+'×'}</p><p class="muted">Bookmarks/views ${m.bookmarks_per_view==null?'unknown':(100*m.bookmarks_per_view).toFixed(2)+'%'} · Saves/views ${m.saves_per_view==null?'unknown':(100*m.saves_per_view).toFixed(2)+'%'}</p><details><summary>Definitions and thresholds</summary><p>${escapeHTML(m.metric_definition||'Definition unavailable')}</p><p>${escapeHTML(m.caveat||'Missing metrics remain unknown')}</p><p>${escapeHTML(Object.entries(m.checks||{}).map(([k,v])=>k+': '+v).join(' · '))}</p></details><button class="text-button" data-share-reference="${escapeHTML(p.id)}">Share reference with another brand</button></article>`;}).join('');
  const r=g.profile_review;$('#profile-review').innerHTML=r?`<article class="panel"><h2>${escapeHTML(r.summary)}</h2><p class="notice">${escapeHTML(r.next_action)}</p>${r.findings.map(f=>`<section class="profile-finding"><h3>${escapeHTML(f.surface)}</h3><p>${escapeHTML(f.observed)}</p><p><strong>Suggested change:</strong> ${escapeHTML(f.recommendation)}</p><details><summary>Evidence</summary><p>${escapeHTML(f.evidence.join('\n'))}</p></details></section>`).join('')}<p class="muted">${r.stale?'Brand context changed — review again. ':''}Reviewed ${escapeHTML(dateTime(r.reviewed_at))}. Recommendations, not profile changes.</p></article>`:'<div class="panel growth-empty"><h2>Make the promise clear.</h2><p>Add profile URLs and collect profile evidence through Treg. The review checks the audience promise, bio, featured content, recent posts and next action. Missing evidence stays unknown.</p></div>';
}
$('#content-brief-form').oninput=()=>{if(!contentDirty)contentRevision=state.growth.revision;contentDirty=true;};
$('#content-brief-form').onsubmit=async e=>{e.preventDefault();const b=Object.fromEntries(new FormData(e.target));b.evidence=b.evidence.split('\n').map(s=>s.trim()).filter(Boolean);if(await action('growth_content_brief',{revision:contentRevision??state.growth.revision,content_brief:b},'Content brief saved')){contentDirty=false;contentRevision=null;e.target.reset();}};
$('#clear-content-brief').onclick=()=>{$('#content-brief-form').reset();contentDirty=false;contentRevision=null;};
$('#discovery-policy-form').oninput=()=>{policyDirty=true;};
$('#discovery-policy-form').onsubmit=async e=>{e.preventDefault();const policy=Object.fromEntries([...new FormData(e.target)].filter(([,v])=>v!=='').map(([k,v])=>[k,Number(v)]));if(await action('discovery_policy',{policy},'Discovery thresholds saved'))policyDirty=false;};
$('#draft-context').oninput=()=>{draftContextDirty=true;};
$('#suggest-content').onclick=()=>startJob('growth_content_job','Content research started');
$('#review-profile').onclick=()=>startJob('growth_profile_job','Profile review started');
function crossAccounts(){const b=(state.brands||[]).find(b=>b.id===$('#cross-brand-target').value);options($('#cross-brand-account'),(b?.accounts||[]).map(a=>[a.id,a.platform+' · '+a.handle]),'Unassigned account');}
$('#cross-brand-target').onchange=crossAccounts;
function openCross(value){if(!state.brands||state.brands.length<2)return toast('Create another brand first','error');crossBrandDraft=value;$('#cross-brand-form').reset();options($('#cross-brand-target'),state.brands.filter(b=>b.id!==activeBrand).map(b=>[b.id,b.name]));crossAccounts();$('#cross-brand-title').textContent=value.reference?'Share source evidence':'Adapt for another brand';$('#cross-brand-submit').textContent=value.reference?'Share reference':'Create adaptation';$('#cross-brand-dialog').showModal();}
$('#cross-brand-form').onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));const sourceBrand=activeBrand;let r;if(crossBrandDraft.reference)r=await action('share_references',{target_brand_id:data.target_brand_id,ids:[crossBrandDraft.reference]},'Reference shared; target classifications require review');else r=await action('adapt_brand',{...data,draft_id:crossBrandDraft.draft,handoff:!state.connections.agent},'Separate adaptation requested');if(r){$('#cross-brand-dialog').close();if(r.directory){$('#handoff-context').textContent='Complete this adaptation for the target brand.';$('#handoff-text').textContent=handoffText(r,'growth_draft');$('#handoff-dialog').showModal();}else if(!crossBrandDraft.reference){draftContextDirty=false;await chooseBrand(data.target_brand_id);switchView('production');}}};
document.addEventListener('click',e=>{const el=e.target.closest('[data-open-brand],[data-use-brief],[data-edit-brief],[data-brand-adapt],[data-share-reference]');if(!el)return;
 if(el.dataset.openBrand)chooseBrand(el.dataset.openBrand);
 if(el.dataset.brandAdapt)openCross({draft:el.dataset.brandAdapt});
 if(el.dataset.shareReference)openCross({reference:el.dataset.shareReference});
 if(el.dataset.useBrief){$('#draft-brief').value=el.dataset.useBrief;draftContextDirty=true;growthTab('review');}
 if(el.dataset.editBrief){const b=state.growth.content_briefs.find(b=>b.id===el.dataset.editBrief);for(const [k,v] of Object.entries(b))if($('#content-brief-form').elements[k])$('#content-brief-form').elements[k].value=Array.isArray(v)?v.join('\n'):v;$('#content-brief-form').closest('details').open=true;contentRevision=state.growth.revision;contentDirty=true;}
});

// Preview refresh is explicit; rendering and local-cache reads never spend Treg credit.
let previewIds=[];
$('#refresh-previews').onclick=()=>{
 const rows=(selected.size?[...state.posts,...state.ads]:shelf==='ads'?state.ads:state.posts).filter(p=>selected.size?selected.has(p.id):p.preview?.status!=='cached');
 previewIds=rows.slice(0,100).map(p=>p.id);
 if(!previewIds.length)return toast('All previews are cached. Select individual references to check their cache.');
 $('#preview-scope').textContent=`Check ${previewIds.length} references for ${brandName(activeBrand)}. Reuse cached images and try existing URLs first. Only unavailable previews trigger Treg. Up to one paid detail call per reference; unsupported sources remain linked. ${rows.length>100?'This batch covers the first 100; run again for the remainder.':''}`;
 $('#preview-refresh-dialog').showModal();
};
$('#preview-refresh-form').onsubmit=async e=>{
 e.preventDefault();const per=Number($('#preview-budget').value);
 if(!Number.isFinite(per)||per<0||per>1)return toast('Choose a per-reference ceiling from $0 to $1','error');
 const job=await action('refresh_previews',{ids:previewIds,per_post_micro:Math.round(per*1000000)},'Preview refresh started');
 if(job){brokenThumbs.clear();$('#preview-refresh-dialog').close();switchView('production');}
};
$('#preview-budget').oninput=()=>{$('#preview-total').textContent=`Maximum total: $${(previewIds.length*Number($('#preview-budget').value||0)).toFixed(2)}. Cached previews cost nothing.`;};
$('#refresh-previews').addEventListener('click',()=>$('#preview-budget').oninput());

function visualPackageHTML(d){
 const p=d.visual_package;if(!p)return '<p class="muted">Text draft · Create visuals to turn this into a rendered content package.</p>';
 return `<section class="visual-package"><h3>${escapeHTML(p.format)} · Copy + visuals</h3>${p.stale_reason?`<p class="notice">${escapeHTML(p.stale_reason)}</p>`:''}<p>${escapeHTML(p.concept)}</p><p class="muted">Reader task: ${escapeHTML(p.reader_task)}</p><div class="artifact-grid">${p.assets.map(a=>artifactHTML({...a,label:a.alt||a.label})).join('')}</div><details><summary>Visual inspection and quality review</summary>${['reference_inspection','mobile_check','claim_check','caption_check','audio_check'].filter(k=>p[k]).map(k=>`<p><strong>${escapeHTML(k.replaceAll('_',' '))}</strong>: ${escapeHTML(p[k])}</p>`).join('')}<p class="muted">Caption revision ${p.draft_revision} · ${escapeHTML(p.route)} · ${escapeHTML(p.manifest.slice(0,12))}</p></details></section>`;
}
let visualDraft=null;
document.addEventListener('click',e=>{const el=e.target.closest('[data-visual-draft]');if(!el)return;visualDraft=state.growth.drafts.find(d=>d.id===el.dataset.visualDraft);if(!visualDraft)return;$('#visual-form').reset();$('#visual-caption').textContent=visualDraft.platform+' · '+visualDraft.text;$('#visual-route').innerHTML=Object.entries(state.connections.skills).filter(([,v])=>v).map(([k])=>`<option value="${escapeHTML(k)}">${escapeHTML(k)}</option>`).join('');$('#visual-route').value='frontend-design';$('#visual-references').innerHTML=state.posts.map(p=>`<option value="${escapeHTML(p.id)}">${escapeHTML(p.title||p.creator||p.id)}</option>`).join('');$('#visual-dialog').showModal();});
$('#visual-form').onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.target));data.width=Number(data.width);data.height=Number(data.height);data.ids=[...$('#visual-references').selectedOptions].map(o=>o.value);data.draft_id=visualDraft.id;if(await startJob('growth_visual','Visual production started',data))$('#visual-dialog').close();};

// Analytics is derived from explicitly scoped evidence, never from competitor cards.
let analyticsRequest=0, analyticsFilterKey='', analyticsPlanDirty=false, analyticsImportDirty=false;
$('#analytics-plan-form').oninput=()=>analyticsPlanDirty=true;
$('#analytics-import-form').oninput=()=>analyticsImportDirty=true;
function analyticsOptions(){
 const el=$('#analytics-account'),previous=el.value;const entries=new Map();
 for(const a of [...(state.accounts||[]).map(a=>({account:a.handle,platform:a.platform})),...(state.analytics?.observations||[])])entries.set(JSON.stringify([a.account,a.platform]),a);
 el.innerHTML=[...entries].map(([key,a])=>`<option value="${escapeHTML(key)}">${escapeHTML(a.account+' · '+a.platform)}</option>`).join('')||'<option value="">No account evidence yet</option>';
 if([...el.options].some(o=>o.value===previous))el.value=previous;
}
async function renderAnalytics(force=false){
 analyticsOptions();const form=$('#analytics-filters');
 if(!form.elements.end.value){const now=new Date();form.elements.end.value=now.toISOString().slice(0,10);now.setUTCDate(now.getUTCDate()-13);form.elements.start.value=now.toISOString().slice(0,10);}
 const p=state.analytics?.plan;$('#analytics-plan-preview').textContent=p?JSON.stringify(p,null,2):'No collection plan yet. Prepare one using the current Treg catalog.';
 const approved=state.analytics?.approval;$('#analytics-approve').disabled=!p;$('#analytics-collect').disabled=!p||!approved||approved.used;
 const g=state.growth;
 $('#analytics-pipeline').innerHTML=[['References',state.posts.length,'library'],['Saved',state.posts.filter(p=>p.saved).length,'library'],['Briefs',(g.content_briefs||[]).length,'production'],['Drafts',g.drafts.length,'production'],['Approved',g.drafts.filter(d=>growthStatus(d)==='approved').length,'production'],['Owned observations',g.outcomes.length,'growth']].map(([label,n,target])=>`<button class="btn ghost" data-view="${target}"><strong>${n}</strong><span>${label}</span></button>`).join('');
 $('#analytics-actions').innerHTML=`<p>${g.profile_review?escapeHTML(g.profile_review.next_action):'Review the profile promise and destination alongside measured outcomes.'}</p><button class="btn ghost small" data-growth-tab="profile">Open profile review</button><p>${state.posts.filter(p=>p.saved).length} saved references available for content decisions.</p><button class="btn ghost small" data-view="library">Inspect reference shortlist</button>`;
 $('#analytics-conversations').innerHTML=g.opportunities.slice(0,3).map(o=>`<p><a href="${escapeHTML(o.source_url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(o.contribution)}</a><br><small>${escapeHTML(o.priority)} priority · inferred fit · ${escapeHTML(date(o.observed_at))}</small></p>`).join('')||'<p>No assessed conversations yet. Collect and review relevant references.</p>';
 const selected=$('#analytics-account').value;const q=new URLSearchParams(new FormData(form));
 if(selected){const [account,platform]=JSON.parse(selected);q.set('account',account);q.set('platform',platform);}
 const key=activeBrand+q.toString()+JSON.stringify(state.analytics?.observations||[]);if(!force&&key===analyticsFilterKey)return;analyticsFilterKey=key;
 const epoch=brandEpoch,id=++analyticsRequest;
 $('#analytics-status').textContent='Loading scoped evidence…';
 try{
  const d=await api('analytics?'+q);if(id!==analyticsRequest||epoch!==brandEpoch)return;
  const metric=(label,value,note)=>`<article class="panel metric-card"><span>${escapeHTML(label)}</span><strong>${value==null?'Unknown':escapeHTML(value)}</strong><small>${escapeHTML(note)}</small></article>`;
  const count=v=>v==null?null:fmt(v);const m=d.metrics;
  $('#analytics-kpis').innerHTML=[metric('Followers',count(d.followers),'Latest captured count in selected range'),metric('Sampled post views',count(d.sample_metrics.views),`${d.post_count} dated posts · lifetime counts`),metric('Impressions',count(m.impressions),'Exact-window owned report'),metric('Median post views',count(d.median_post_views),`${d.median_view_count} posts with views · lifetime counts`),metric(q.get('save_metric'),count(d.report?m[q.get('save_metric')]:d.sample_metrics[q.get('save_metric')]),d.report?'Exact-window owned report':`${d.post_count} sampled posts · lifetime counts`),metric('Sample saves / likes',d.sample_save_like_ratio==null?null:d.sample_save_like_ratio.toFixed(2)+'×','Selected save metric · sampled posts'),metric('Follows / 10K views',d.follows_per_10k_views==null?null:d.follows_per_10k_views.toFixed(1),'Same report and window; association'),metric('Profile → follow',d.profile_to_follow==null?null:(d.profile_to_follow*100).toFixed(1)+'%','Follows / profile visits; not causal')].join('');
  $('#analytics-status').textContent=(selected?`${d.scope.account} · ${d.scope.platform} · ${d.scope.start}–${d.scope.end} UTC · ${d.scope.distribution}. `:'Choose a registered account or import evidence. ')+(d.report?'Owned report available. ':'No exact-window owned report; private totals stay unknown. ')+`${d.excluded_undated_posts} undated post observations excluded.`;
  const points=d.points.filter(p=>p.x!=null&&p.y!=null);
  const useful=points.filter(p=>p.quadrant==='Useful; test the opening');const strong=points.filter(p=>p.quadrant==='Reach + saves');
  $('#analytics-actions').innerHTML=`<p>${strong.length} of ${points.length} comparable posts meet both selected thresholds.</p>${useful.length?`<p>${useful.length} post(s) have stronger save ratios than reach under these settings. Test an opening while preserving the useful resource.</p>`:''}<p>${d.report?'Use the owned reporting window to compare conversion diagnostics.':'Connect or import an owned report before interpreting impressions, follows and profile conversion.'}</p><button class="btn ghost small" data-growth-tab="profile">Review profile promise and destination</button><button class="btn ghost small" data-view="library">Inspect saved references</button>`;
  const tx=Number(q.get('reach_threshold')),ty=Number(q.get('save_threshold'));const xmax=Math.max(tx*2,...points.map(p=>p.x)),ymax=Math.max(ty*2,...points.map(p=>p.y));
  const x=v=>60+Math.log1p(v)/Math.log1p(xmax)*590,y=v=>270-v/ymax*230;
  $('#analytics-quadrants').innerHTML=points.length?`<svg viewBox="0 0 710 330" role="img" aria-label="Post quality: views per follower versus saves per like"><path d="M60 30V270H670" fill="none" stroke="currentColor"/><path d="M${x(tx)} 30V270 M60 ${y(ty)}H670" fill="none" stroke="currentColor" stroke-dasharray="5 5"/><text x="65" y="20">${escapeHTML(q.get('save_metric'))} / likes (linear)</text><text x="200" y="315">Views / followers (log scale)</text><text x="${x(tx)}" y="290">${tx}×</text><text x="10" y="${y(ty)}">${ty}×</text>${points.map(p=>`<a href="${escapeHTML(p.url)}" target="_blank" rel="noopener noreferrer"><circle cx="${x(p.x)}" cy="${y(p.y)}" r="7" class="analytics-point"><title>${escapeHTML(p.id)} · ${p.x.toFixed(2)}× reach · ${p.y.toFixed(2)}× saves/likes · ${escapeHTML(p.quadrant)}</title></circle></a>`).join('')}</svg><table><thead><tr><th>Post</th><th>Views/followers</th><th>Saves/likes</th><th>Interpretation</th></tr></thead><tbody>${points.map(p=>`<tr><td><a href="${escapeHTML(p.url)}" target="_blank" rel="noopener noreferrer">${escapeHTML(p.id)}</a></td><td>${p.x.toFixed(2)}×</td><td>${p.y.toFixed(2)}×</td><td>${escapeHTML(p.quadrant)}</td></tr>`).join('')}</tbody></table>`:'<p class="analytics-empty">No comparable post points. Each needs dated post evidence, views, observed follower count, likes and the selected save metric.</p>';
  const h=d.follower_captures;const vals=h.map(p=>p.value),lo=Math.min(...vals),hi=Math.max(...vals);const coords=h.map((p,i)=>`${30+i/Math.max(1,h.length-1)*540},${220-(p.value-lo)/Math.max(1,hi-lo)*170}`);
  $('#analytics-history').innerHTML=h.length?`<svg viewBox="0 0 600 260" role="img" aria-label="Captured follower counts"><polyline points="${coords.join(' ')}" fill="none" stroke="currentColor" stroke-width="2"/>${h.map((p,i)=>{const [cx,cy]=coords[i].split(',');return `<circle cx="${cx}" cy="${cy}" r="5" class="analytics-point"><title>${escapeHTML(p.at)}: ${p.value}</title></circle>`;}).join('')}</svg><p>${h.length} capture(s). ${h.length<2?'A second capture is needed for a comparison.':'Count change between captures: '+(h.at(-1).value-h[0].value)+'. This is not attributed follows.'}</p><details><summary>Captured values</summary>${h.map(p=>`<p>${escapeHTML(dateTime(p.at))}: ${fmt(p.value)} · provider observation ${escapeHTML(p.observed_at||'unknown')}</p>`).join('')}</details>`:'<p class="analytics-empty">No follower snapshots in this scope. Collect public profile evidence through Treg.</p>';
  $('#analytics-sources').innerHTML=`<p>${escapeHTML(d.caveat)}</p>${d.sources.map(r=>`<details><summary>${escapeHTML(r.source)} · ${escapeHTML(r.scope)} · ${escapeHTML(dateTime(r.collected_at))}</summary><p>${escapeHTML(r.definition)}</p><p>${escapeHTML(r.evidence)}</p><a href="${escapeHTML(r.source_url)}" target="_blank" rel="noopener noreferrer">Source</a></details>`).join('')||'<p>No source records.</p>'}`;
 }catch(e){if(id===analyticsRequest&&epoch===brandEpoch){$('#analytics-status').textContent=e.message;$('#analytics-kpis').innerHTML='';$('#analytics-quadrants').textContent='Analytics unavailable';$('#analytics-history').textContent='Analytics unavailable';}}
}
$('#analytics-filters').onsubmit=e=>{e.preventDefault();renderAnalytics(true);};
$('#analytics-import-open').onclick=()=>$('#analytics-import-dialog').showModal();
$('#analytics-import-form').onsubmit=async e=>{e.preventDefault();try{const observations=JSON.parse(e.target.elements.observations.value);if(await action('analytics_import',{observations},'Observations imported')){analyticsImportDirty=false;$('#analytics-import-dialog').close();renderAnalytics(true);}}catch(err){toast(err.message,'error');}};
$('#analytics-plan-form').onsubmit=async e=>{e.preventDefault();try{if(await action('analytics_plan',{plan:JSON.parse(e.target.elements.plan.value)},'Plan saved; approval required'))analyticsPlanDirty=false;}catch(err){toast(err.message,'error');}};
$('#analytics-approve').onclick=()=>action('analytics_approve',{},'Exact analytics plan approved');
$('#analytics-collect').onclick=()=>action('analytics_collect',{},'Analytics collection started');
$('#analytics-prepare').onclick=()=>startJob('analytics_prepare','Analytics planning started',{instructions:'Prepare a public profile and recent owned-post analytics collection plan for the selected brand. Inspect current Treg catalog and available saved receipts. Read analytics-dashboard skill and social.py contract. No paid collection in this planning job. Preserve missing private metrics as unknown.'});
