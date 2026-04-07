/* ════════════════════════════════════════════════════════
   科技日报 · app.js
   - 收藏 / 已读 全存 localStorage（服务器重启不丢失）
   - API Key 存 localStorage
   - 一键分享（复制中文解读）
   - 读懂文章后自动加入收藏
   ════════════════════════════════════════════════════════ */

const API = '';

/* ── localStorage helpers ── */
const LS = {
  get: k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
  set: (k,v) => localStorage.setItem(k, JSON.stringify(v)),
};

/* ── State ── */
let apiKey     = localStorage.getItem('kejiri_api_key') || '';
let currentTab = 'hn';
let searchQuery = '';
let allData    = { hn: null, tldr: null, skift: null, tc: null };

// 收藏：{ url -> {title,title_zh,url,cat,source,explain,implications,saved_at} }
function getFavs()       { return LS.get('kejiri_favs') || {}; }
function saveFavs(favs)  { LS.set('kejiri_favs', favs); }
function isFaved(url)    { if (!url) return false; return !!getFavs()[url]; }

function toggleFavData(item) {
  const favs = getFavs();
  const key  = item.url || item.title;
  if (favs[key]) {
    delete favs[key];
  } else {
    favs[key] = { ...item, saved_at: new Date().toLocaleString('zh-CN', {hour12:false}).slice(0,16) };
  }
  saveFavs(favs);
}

// 已读：Set of URLs stored as array
function getReadUrls()     { return new Set(LS.get('kejiri_read') || []); }
function markReadUrl(url)  {
  if (!url) return;
  const s = getReadUrls(); s.add(url);
  LS.set('kejiri_read', [...s]);
}
function isRead(url)       { return url && getReadUrls().has(url); }

/* ── Category / source labels ── */
const CAT_LABELS = {
  ai:'AI', startup:'创业', security:'安全', dev:'开发',
  science:'科学', design:'设计', other:'科技',
  airline:'航空', hotel:'酒店', ota:'OTA', payment:'支付',
  latest:'最新', startups:'创业', venture:'风投', apps:'应用', transportation:'交通', transport:'交通',
};
const SRC_LABELS = { hn:'Hacker News', tldr:'TLDR', skift:'Skift', tc:'TechCrunch' };

/* ── DOM helpers ── */
const $  = id  => document.getElementById(id);
const $$ = sel => document.querySelectorAll(sel);

/* ════════════ API Key ════════════ */
function initApiKey() {
  const bar   = $('apikey-bar');
  const input = $('apikey-input');
  if (!bar || !input) return;  // API key bar is hidden, skip
  bar.classList.add('hidden');
  $('apikey-save').onclick = () => {
    const val = input.value.trim();
    if (!val) return;
    apiKey = val;
    localStorage.setItem('kejiri_api_key', val);
    bar.classList.add('hidden');
    loadCurrentTab();
  };
  input.addEventListener('keydown', e => { if (e.key==='Enter') $('apikey-save').click(); });
  const changeBtn = $('apikey-change');
  if (changeBtn) changeBtn.onclick = () => { bar.classList.remove('hidden'); input.focus(); };
}

/* ════════════ Tabs ════════════ */
function initTabs() {
  $$('.nav-tab').forEach(tab => {
    tab.onclick = () => {
      const name = tab.dataset.tab;
      if (name === 'read') { $('read-panel').classList.add('visible'); return; }
      $$('.nav-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      $$('.tab-content').forEach(c => c.classList.remove('active'));
      $(`tab-${name}`).classList.add('active');
      currentTab = name;
      loadCurrentTab();
    };
  });
}

function loadCurrentTab() {
  if (currentTab === 'hn'    && !allData.hn)    loadSource('hn');
  if (currentTab === 'tldr'  && !allData.tldr)  loadSource('tldr');
  if (currentTab === 'skift' && !allData.skift) loadSource('skift');
  if (currentTab === 'tc'    && !allData.tc)    loadTC();
  if (currentTab === 'favs') renderFavs();
}

/* ════════════ Load & render news ════════════ */
async function loadSource(source) {
  const container = $(`${source}-container`);
  container.innerHTML = skeletonRows(5);
  try {
    const data = await apiFetch(`/api/${source}`);
    allData[source] = data;
    renderSource(source);
  } catch(e) {
    container.innerHTML = errorBlock(e.message || '加载失败，请稍后重试');
  }
}

function renderSource(source) {
  const container = $(`${source}-container`);
  const data = allData[source];
  if (!data) return;
  const q = searchQuery.toLowerCase();

  if (source === 'hn') {
    const days = Object.keys(data).sort((a,b) => b.localeCompare(a));
    const wds  = ['日','一','二','三','四','五','六'];
    let html = '', idx = 1;
    days.forEach(dateStr => {
      let stories = data[dateStr];
      if (q) stories = stories.filter(s => matches(s, q));
      if (!stories.length) return;
      const dt = new Date(dateStr + 'T12:00:00');
      const daysAgo = Math.round((Date.now()-dt)/86400000);
      html += sectionHeader(`${dateStr} · 周${wds[dt.getDay()]} · ${daysAgo<=3?'近期':'较早'}`, stories.length);
      stories.forEach(s => { html += articleRow(s, idx++, 'hn'); });
    });
    container.innerHTML = html || emptyMsg('没有找到相关新闻');

  } else if (source === 'tldr') {
    const ORDER  = ['ai','dev','startup','security','design','science','other'];
    const LABELS = { ai:'AI & 机器学习',dev:'开发者',startup:'创业 & 商业',
                     security:'安全',design:'设计',science:'科学',other:'更多' };
    const sections = {};
    data.forEach(a => {
      if (q && !matches(a,q)) return;
      (sections[a.section] = sections[a.section]||[]).push(a);
    });
    let html = '', idx = 1;
    ORDER.forEach(sec => {
      if (!sections[sec]) return;
      html += sectionHeader(LABELS[sec], sections[sec].length);
      sections[sec].forEach(a => { html += articleRow(a, idx++, 'tldr'); });
    });
    container.innerHTML = html || emptyMsg('没有找到相关文章');

  } else if (source === 'skift') {
    const ORDER  = ['ai','airline','hotel','ota','startup','payment','other'];
    const LABELS = { ai:'🤖 AI',airline:'✈️ 航空',hotel:'🏨 酒店',
                     ota:'🌐 OTA',startup:'🚀 初创',payment:'💳 支付',other:'🗺️ 旅游科技' };
    const sections = {};
    data.forEach(a => {
      if (q && !matches(a,q)) return;
      (sections[a.section] = sections[a.section]||[]).push(a);
    });
    let html = '', idx = 1;
    ORDER.forEach(cat => {
      if (!sections[cat]) return;
      html += sectionHeader(LABELS[cat], sections[cat].length);
      sections[cat].forEach(a => { html += articleRow(a, idx++, 'skift'); });
    });
    container.innerHTML = html || emptyMsg('没有找到相关文章');
  }
}

function matches(item, q) {
  return item.title.toLowerCase().includes(q) || (item.summary||'').toLowerCase().includes(q);
}

/* ════════════ TechCrunch ════════════ */
const TC_SECTION_CONFIG = [
  { key: 'latest',    label: '📰 封面 & 最新',      max: 10 },
  { key: 'ai',        label: '🤖 AI',               max: 10 },
  { key: 'startups',  label: '🚀 Startups',         max: 10 },
  { key: 'security',  label: '🔒 Security',         max: null },
  { key: 'venture',   label: '💰 Venture',          max: null },
  { key: 'apps',      label: '📱 Apps',             max: null },
  { key: 'transport', label: '🚗 Transportation',   max: null },
];

async function loadTC() {
  const container = $('tc-container');
  container.innerHTML = skeletonRows(6);
  try {
    const data = await apiFetch('/api/tc');
    allData.tc = data;
    renderTC();
  } catch(e) {
    container.innerHTML = errorBlock(e.message || '加载失败，请稍后重试');
  }
}

function renderTC() {
  const container = $('tc-container');
  const data = allData.tc;
  if (!data) return;
  const q = searchQuery.toLowerCase();
  let html = '';
  let idx = 1;

  TC_SECTION_CONFIG.forEach(({ key, label, max }) => {
    let articles = data[key] || [];
    if (q) articles = articles.filter(a => matches(a, q));
    if (max) articles = articles.slice(0, max);
    if (!articles.length) return;
    html += sectionHeader(label, articles.length);
    articles.forEach(a => { html += articleRow(a, idx++, 'tc'); });
  });

  container.innerHTML = html || emptyMsg('没有找到相关文章');
}

/* ════════════ Article row HTML ════════════ */
function articleRow(item, idx, source) {
  const url      = item.url || '';
  const read     = isRead(url);
  const faved    = isFaved(url);
  const cat      = item.category || item.section || 'other';
  const catLbl   = CAT_LABELS[cat] || '科技';
  const score    = item.score ? `<span class="article-score">↑${item.score}</span>` : '';
  const readBadge= read ? `<span class="article-tag read">已读</span>` : '';
  const byline   = item.by ? `${item.by} · ${item.descendants||0} 评论` : (item.date||'');
  const uid      = (source + '_' + idx + '_' + btoa(encodeURIComponent((url||item.title).slice(0,40))).slice(0,12)).replace(/[+/=]/g,'_');
  const dispTitle= item.title_zh || item.title;

  return `
  <div class="article-row" id="row-${uid}"
    data-uid="${uid}" data-title="${esc(item.title)}" data-url="${esc(url)}"
    data-summary="${esc(item.summary||'')}" data-source="${source}"
    data-title-zh="${esc(item.title_zh||'')}"
    data-explain="${esc(item.explain||'')}"
    data-implications="${esc(item.implications||'')}">
    <button class="article-summary" onclick="toggleArticle('${uid}')">
      <span class="article-index">${String(idx).padStart(2,'0')}</span>
      <span class="article-meta-left">
        <span class="article-tags">
          <span class="article-tag">${catLbl}</span>
          <span class="article-tag">${SRC_LABELS[source]||source}</span>
          ${score}${readBadge}
        </span>
        <span class="article-title${read?' read':''}" id="title-${uid}">${esc(dispTitle)}</span>
        ${byline ? `<span class="article-byline">${esc(byline)}</span>` : ''}
      </span>
      <span class="article-arrow" id="arrow-${uid}">›</span>
    </button>
    <div class="article-body" id="body-${uid}">
      <div class="article-body-inner">
        ${url ? `<a class="article-orig-link" href="${esc(url)}" target="_blank" rel="noopener">原文 ↗ <span style="opacity:.4">${esc(url.slice(0,55))}${url.length>55?'…':''}</span></a>` : ''}
        <div id="explain-${uid}">
          ${item.explain ? explainHtml(item, uid, faved) : ''}
        </div>
      </div>
    </div>
  </div>`;
}

function explainHtml(item, uid, faved) {
  const url = item.url || '';
  const explain      = item.explain || '';
  const implications = item.implications || '';
  const title_zh     = item.title_zh || item.title || '';

  return `
    <p class="article-title-zh">${esc(title_zh)}</p>
    <p class="article-title-en">${esc(item.title||'')}</p>
    ${explain ? `<p class="article-explain">${esc(explain)}</p>` : ''}
    ${implications ? `
    <div class="article-implications">
      <p class="implications-label">对普通人的意义</p>
      <p class="implications-text">${esc(implications)}</p>
    </div>` : ''}
    <div class="article-actions" style="margin-top:1rem;display:flex;align-items:center;gap:.8rem;flex-wrap:wrap">
      <button class="btn ${faved?'fav-active':''}" id="fav-btn-${uid}"
        onclick="doToggleFav('${uid}')">
        ${faved ? '★ 已收藏' : '☆ 收藏'}
      </button>
      <button class="btn" style="display:inline-flex;align-items:center;gap:4px"
        onclick="doShare('${uid}')">
        ↗ 分享解读
      </button>
    </div>`;
}

/* ════════════ Toggle article open/close ════════════ */
function toggleArticle(uid) {
  const body  = $(`body-${uid}`);
  const arrow = $(`arrow-${uid}`);
  const row   = $(`row-${uid}`);
  const isOpen = body.classList.contains('visible');

  // Close all others
  $$('.article-body.visible').forEach(b => {
    b.classList.remove('visible');
    const u = b.id.replace('body-','');
    const a = $(`arrow-${u}`);
    const r = $(`row-${u}`);
    if (a) a.style.transform = '';
    if (r) r.classList.remove('expanded');
  });

  if (isOpen) return;

  body.classList.add('visible');
  arrow.style.transform = 'rotate(90deg)';
  row.classList.add('expanded');

  const explainZone = $(`explain-${uid}`);
  if (explainZone.innerHTML.trim()) {
    // Already loaded — just mark read
    markReadUrl(row.dataset.url);
    return;
  }

  // Show loading
  explainZone.innerHTML = `
    <div class="article-loading">
      <div class="loading-dots"><span></span><span></span><span></span></div>
      AI 解读中
    </div>`;

  const { title, url, summary } = row.dataset;

  fetch(API + '/api/explain', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title, url, summary })
  })
  .then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.json(); })
  .then(data => {
    // Mark read
    markReadUrl(url);
    $(`title-${uid}`).textContent = data.title_zh || title;
    $(`title-${uid}`).classList.add('read');

    // Add read badge if not there
    const tags = row.querySelector('.article-tags');
    if (tags && !tags.querySelector('.read')) {
      tags.insertAdjacentHTML('beforeend', '<span class="article-tag read">已读</span>');
    }

    // ★ 关键：把解读内容存回 row 的 data 属性，收藏时才能读到
    row.dataset.titleZh      = data.title_zh || '';
    row.dataset.explain      = data.explain || '';
    row.dataset.implications = data.implications || '';

    const faved = isFaved(url);
    explainZone.innerHTML = explainHtml({
      title, url,
      title_zh:     data.title_zh,
      explain:      data.explain,
      implications: data.implications,
    }, uid, faved);
  })
  .catch(err => {
    explainZone.innerHTML = `
      <div class="error-block">
        <p>解读失败：${esc(err.message)}</p>
        <button class="btn" onclick="retryExplain('${uid}')">重试</button>
      </div>`;
  });
}

function retryExplain(uid) {
  const row = $(`row-${uid}`);
  $(`explain-${uid}`).innerHTML = '';
  toggleArticle(uid);
  // Re-open
  setTimeout(() => {
    const body = $(`body-${uid}`);
    if (!body.classList.contains('visible')) toggleArticle(uid);
  }, 100);
}

/* ════════════ Favorites ════════════ */
function doToggleFav(uid) {
  const row = $(`row-${uid}`);
  if (!row) return;
  const url = row.dataset.url || '';

  // 从 row 的 data attributes 读取（展开后已更新）
  const item = {
    title:        row.dataset.title || '',
    title_zh:     row.dataset.titleZh || row.dataset.title || '',
    url,
    explain:      row.dataset.explain || '',
    implications: row.dataset.implications || '',
    cat:          row.querySelector('.article-tag')?.textContent?.trim() || '科技',
    source:       row.dataset.source || '',
  };

  toggleFavData(item);
  const nowFaved = isFaved(url);

  // Update button state
  const btn = $(`fav-btn-${uid}`);
  if (btn) {
    btn.textContent = nowFaved ? '★ 已收藏' : '☆ 收藏';
    btn.classList.toggle('fav-active', nowFaved);
  }
  renderFavSidebar();
  if (currentTab === 'favs') renderFavs();
}

function renderFavSidebar() {
  const el   = $('sidebar-favs');
  const favs = Object.values(getFavs()).reverse().slice(0,6);
  if (!favs.length) {
    el.innerHTML = '<p class="sidebar-empty">展开文章点击「收藏」保存。</p>';
    return;
  }
  el.innerHTML = favs.map(f => `
    <div class="sidebar-fav-item">
      <div class="sidebar-fav-title">${esc(f.title_zh||f.title)}</div>
      <div class="sidebar-fav-meta">${esc(f.cat||'')} · ${esc(f.saved_at||'')}</div>
    </div>`).join('');
}

function renderFavs() {
  const container = $('favs-container');
  const favs = Object.values(getFavs()).reverse();
  if (!favs.length) {
    container.innerHTML = '<p class="sidebar-empty" style="padding:2rem 0">还没有收藏，展开任意文章点击「收藏」。</p>';
    return;
  }
  const q = searchQuery.toLowerCase();
  const filtered = q ? favs.filter(f =>
    (f.title||'').toLowerCase().includes(q) ||
    (f.title_zh||'').toLowerCase().includes(q)) : favs;

  let html = '', idx = 1;
  filtered.forEach(f => {
    const uid = btoa(encodeURIComponent(f.url||f.title)).slice(0,20).replace(/[+/=]/g,'_');
    html += `
    <div class="article-row">
      <div class="article-summary" style="cursor:default">
        <span class="article-index">${String(idx++).padStart(2,'0')}</span>
        <span class="article-meta-left">
          <span class="article-tags">
            <span class="article-tag">${esc(f.cat||'科技')}</span>
            <span class="article-tag">${esc((f.source||'').toUpperCase())}</span>
            <span class="article-tag read">${esc(f.saved_at||'')}</span>
          </span>
          <span class="article-title">${esc(f.title_zh||f.title)}</span>
          <span class="article-byline">${esc(f.title)}</span>
        </span>
      </div>
      <div class="article-body visible">
        <div class="article-body-inner">
          ${f.url ? `<a class="article-orig-link" href="${esc(f.url)}" target="_blank">原文 ↗</a>` : ''}
          ${f.explain ? `<p class="article-explain">${esc(f.explain)}</p>` : ''}
          ${f.implications ? `
          <div class="article-implications">
            <p class="implications-label">对普通人的意义</p>
            <p class="implications-text">${esc(f.implications)}</p>
          </div>` : ''}
          <div class="article-actions">
            <button class="btn" onclick="doShare('${uid}', ${JSON.stringify(f).replace(/'/g,"&#39;")})">↗ 分享</button>
            <button class="btn fav-active" onclick="removeFav('${esc(f.url||f.title)}')">★ 取消收藏</button>
          </div>
        </div>
      </div>
    </div>`;
  });
  container.innerHTML = html;
}

function removeFav(key) {
  const favs = getFavs();
  delete favs[key];
  saveFavs(favs);
  renderFavSidebar();
  renderFavs();
}

/* ════════════ Share ════════════ */
function doShare(uid, directItem) {
  let item = directItem;
  if (!item) {
    const row = $(`row-${uid}`);
    if (!row) { showToast('找不到文章内容'); return; }
    item = {
      title_zh:     row.dataset.titleZh || row.dataset.title || '',
      explain:      row.dataset.explain || '',
      implications: row.dataset.implications || '',
      url:          row.dataset.url || '',
    };
  }

  const lines = [
    `📰 ${item.title_zh || item.title || ''}`,
    '',
    item.explain || '',
    item.implications ? `\n💡 对普通人的意义\n${item.implications}` : '',
    '',
    item.url ? `原文：${item.url}` : '',
    '— 科技日报',
  ].filter(l => l !== undefined);

  const text = lines.join('\n').trim();
  if (!text) { showToast('暂无内容可分享'); return; }

  // 最可靠的复制方式：直接用 textarea + execCommand
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.style.cssText = 'position:fixed;left:-9999px;top:-9999px;opacity:0;pointer-events:none';
  document.body.appendChild(ta);
  ta.focus();
  ta.select();
  let copied = false;
  try {
    copied = document.execCommand('copy');
  } catch {}
  document.body.removeChild(ta);

  if (copied) {
    showToast('已复制到剪贴板 ✓');
  } else if (navigator.clipboard) {
    navigator.clipboard.writeText(text)
      .then(() => showToast('已复制到剪贴板 ✓'))
      .catch(() => showToast('复制失败，请手动复制'));
  } else {
    showToast('复制失败，请手动复制');
  }
}

function showToast(msg) {
  let toast = $('toast');
  if (!toast) {
    toast = document.createElement('div');
    toast.id = 'toast';
    toast.style.cssText = `position:fixed;bottom:2rem;left:50%;transform:translateX(-50%);
      background:var(--ink);color:var(--cream);font-family:var(--font-mono);
      font-size:11px;letter-spacing:.1em;padding:10px 20px;z-index:999;
      opacity:0;transition:opacity .2s;pointer-events:none;`;
    document.body.appendChild(toast);
  }
  toast.textContent = msg;
  toast.style.opacity = '1';
  setTimeout(() => { toast.style.opacity = '0'; }, 2200);
}

/* ════════════ Search ════════════ */
function initSearch() {
  $('search-input').addEventListener('input', e => {
    searchQuery = e.target.value.trim();
    if (currentTab === 'hn')    renderSource('hn');
    if (currentTab === 'tldr')  renderSource('tldr');
    if (currentTab === 'skift') renderSource('skift');
    if (currentTab === 'tc')    renderTC();
    if (currentTab === 'favs')  renderFavs();
  });
}

/* ════════════ Deep read panel ════════════ */
function initDeepRead() {
  $('panel-close').onclick = () => $('read-panel').classList.remove('visible');
  $('read-panel').onclick  = e => { if (e.target===$('read-panel')) $('read-panel').classList.remove('visible'); };
  $('read-submit').onclick = doDeepRead;
  $('read-url-input').addEventListener('keydown', e => { if (e.key==='Enter') doDeepRead(); });
}

async function doDeepRead() {
  const url = $('read-url-input').value.trim();
  if (!url) return;
  const result = $('read-result');
  result.innerHTML = `<div class="article-loading"><div class="loading-dots"><span></span><span></span><span></span></div> 正在读取并分析，请稍候…</div>`;

  try {
    const data = await apiFetch('/api/read', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    });

    result.innerHTML = `
      <p style="font-family:var(--font-mono);font-size:10px;color:var(--ink-faint);margin-bottom:1rem">${esc(url.slice(0,70))}${url.length>70?'…':''}</p>
      <p class="panel-result-title">${esc(data.title_zh||data.page_title)}</p>
      <p class="panel-result-orig">${esc(data.page_title)}</p>
      ${data.what   ? `<p class="panel-section-label">这是什么</p><p class="panel-section-body">${esc(data.what)}</p>`   : ''}
      ${data.why    ? `<p class="panel-section-label">为什么重要</p><p class="panel-section-body">${esc(data.why)}</p>`    : ''}
      ${data.impact ? `<p class="panel-section-label">对普通人的影响</p><p class="panel-section-body">${esc(data.impact)}</p>` : ''}
      ${data.concepts ? `<p class="panel-section-label">关键概念速查</p><div class="panel-concepts">${esc(data.concepts)}</div>` : ''}
      <div class="article-actions" style="margin-top:1.4rem">
        <button class="btn" id="read-share-btn">↗ 分享解读</button>
        <button class="btn fav-active" id="read-fav-btn">★ 已加入收藏</button>
      </div>`;

    // 自动加入收藏
    const favItem = {
      title:        data.page_title,
      title_zh:     data.title_zh || data.page_title,
      url,
      explain:      data.what || '',
      implications: data.impact || '',
      cat:          '深度解析',
      source:       'reader',
    };
    const wasAlreadyFaved = isFaved(url);
    if (!wasAlreadyFaved) {
      toggleFavData(favItem);
      renderFavSidebar();
    }

    // Share button for read panel
    $('read-share-btn').onclick = () => {
      doShare(null, {
        title_zh: data.title_zh || data.page_title,
        explain:  data.what || '',
        implications: data.impact || '',
        url,
      });
    };

    // Fav toggle
    const favBtn = $('read-fav-btn');
    favBtn.onclick = () => {
      toggleFavData(favItem);
      const nowFaved = isFaved(url);
      favBtn.textContent = nowFaved ? '★ 已加入收藏' : '☆ 收藏';
      favBtn.classList.toggle('fav-active', nowFaved);
      renderFavSidebar();
    };

  } catch(e) {
    result.innerHTML = `<p style="color:#c0392b;font-family:var(--font-mono);font-size:11px">${esc(e.message||'解析失败，请稍后重试')}</p>`;
  }
}

/* ════════════ Cache status ════════════ */
async function updateCacheStatus() {
  try {
    const status = await apiFetch('/api/cache/status');
    const SRC_NAMES = { hn:'HN', tldr:'TLDR', skift:'Skift', tc:'TechCrunch' };
    const parts = Object.entries(status).map(([src, s]) => {
      const name = SRC_NAMES[src] || src.toUpperCase();
      if (!s.cached) return `${name} 未加载`;
      const mins = Math.round(s.next_refresh_seconds / 60);
      return `${name} 更新于 ${s.updated_at}（${mins}分钟后刷新）`;
    });
    const text = parts.join(' · ');

    // Update both masthead and sidebar
    const mastheadEl = $('masthead-cache-status');
    if (mastheadEl) mastheadEl.textContent = text;

    const sidebarEl = $('cache-status');
    if (sidebarEl) sidebarEl.textContent = text;
  } catch {}
}

/* ════════════ Fetch helper ════════════ */
async function apiFetch(path, opts={}) {
  const res = await fetch(API + path, opts);
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try { const d = await res.json(); msg = d.detail || msg; } catch {}
    throw new Error(msg);
  }
  return res.json();
}

/* ════════════ HTML helpers ════════════ */
function sectionHeader(label, count) {
  return `<div class="section-header">
    <span class="section-label">${label}</span>
    <span class="section-count">${count} 篇</span>
  </div>`;
}

function skeletonRows(n) {
  return Array(n).fill(0).map((_,i) => `
    <div class="article-row" style="pointer-events:none;opacity:.4">
      <div class="article-summary">
        <span class="article-index" style="color:var(--rule)">${String(i+1).padStart(2,'0')}</span>
        <span class="article-meta-left">
          <span class="article-tags"><span class="article-tag">···</span></span>
          <span class="article-title" style="color:var(--rule-light)">${'▓'.repeat(15+Math.random()*25|0)}</span>
        </span>
      </div>
    </div>`).join('');
}

function errorBlock(msg) {
  return `<div style="padding:2rem 0;border-left:2px solid #c0392b;padding-left:1rem;margin:1rem 0">
    <p style="font-family:var(--font-mono);font-size:11px;color:#c0392b;letter-spacing:.06em">${esc(msg)}</p>
    <button class="btn" style="margin-top:.8rem" onclick="loadSource('${currentTab}');allData['${currentTab}']=null">重试</button>
  </div>`;
}

function emptyMsg(msg) {
  return `<p style="padding:2rem 0;font-family:var(--font-mono);font-size:11px;color:var(--ink-faint);letter-spacing:.1em">${msg}</p>`;
}

function esc(str) {
  if (!str) return '';
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;').replace(/'/g,'&#39;');
}

/* ════════════ Init ════════════ */
document.addEventListener('DOMContentLoaded', () => {
  // Masthead date
  const now = new Date();
  const DAYS   = ['Sunday','Monday','Tuesday','Wednesday','Thursday','Friday','Saturday'];
  const MONTHS = ['January','February','March','April','May','June','July',
                  'August','September','October','November','December'];
  $('masthead-date').textContent =
    `${DAYS[now.getDay()]}, ${MONTHS[now.getMonth()]} ${now.getDate()}, ${now.getFullYear()}`;

  initApiKey();
  initTabs();
  initSearch();
  initDeepRead();
  renderFavSidebar();

  // 直接加载，不需要 API Key 门控
  currentTab = 'hn';
  loadSource('hn');

  // Cache status update every 5 min
  updateCacheStatus();
  setInterval(updateCacheStatus, 300000);
});
