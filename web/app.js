const API_BASE_URL = 'https://c2kbu77pf2.execute-api.us-east-1.amazonaws.com';

const form = document.querySelector('#search-form');
const queryInput = document.querySelector('#query-input');
const versionSelect = document.querySelector('#version-select');
const systemsSelect = document.querySelector('#systems-select');
const modeSelect = document.querySelector('#mode-select');
const limitSelect = document.querySelector('#limit-select');
const searchButton = document.querySelector('#search-button');
const clearButton = document.querySelector('#clear-button');
const statusMessage = document.querySelector('#status-message');
const summary = document.querySelector('#summary');
const results = document.querySelector('#results');
const template = document.querySelector('#result-template');

function setStatus(message) {
  statusMessage.textContent = message;
}

function clearResults() {
  summary.hidden = true;
  summary.innerHTML = '';
  results.innerHTML = '';
  setStatus('Ready when you are.');
}

function buildSearchUrl() {
  const url = new URL('/codes', API_BASE_URL);
  url.searchParams.set('q', queryInput.value.trim());
  url.searchParams.set('version', versionSelect.value);
  url.searchParams.set('systems', systemsSelect.value);
  url.searchParams.set('mode', modeSelect.value);
  url.searchParams.set('limit', limitSelect.value);
  return url;
}

function systemLabel(system) {
  if (system === 'i10cm') return 'ICD-10-CM';
  if (system === 'i10pcs') return 'ICD-10-PCS';
  return system?.toUpperCase() || 'ICD';
}

function renderSummary(data) {
  const versions = data.searchedVersions?.length ? data.searchedVersions : [versionSelect.value];
  const tokenHtml = (data.tokens || [])
    .map((token) => `<code>${escapeHtml(token)}</code>`)
    .join(' ');

  summary.innerHTML = `
    <strong>${data.count ?? 0}</strong> result${data.count === 1 ? '' : 's'} for
    <strong>${escapeHtml(data.query || queryInput.value.trim())}</strong>
    across version${versions.length === 1 ? '' : 's'} ${versions.map(escapeHtml).join(', ')}.
    ${tokenHtml ? `<div class="summary-tokens">Tokens: ${tokenHtml}</div>` : ''}
  `;
  summary.hidden = false;
}

function renderResults(data) {
  results.innerHTML = '';

  if (!data.results?.length) {
    results.innerHTML = '<div class="empty-state">No matching codes came back. Try fewer words, switch to Any word, or search all years.</div>';
    return;
  }

  data.results.forEach((item, index) => {
    const node = template.content.firstElementChild.cloneNode(true);
    node.style.animationDelay = `${Math.min(index * 35, 420)}ms`;
    node.querySelector('.system-badge').textContent = systemLabel(item.system);
    node.querySelector('.version-badge').textContent = item.version || 'unknown year';
    node.querySelector('.score-badge').textContent = `score ${item.score ?? 0}`;
    node.querySelector('.code').textContent = item.code || 'Unknown code';
    node.querySelector('.description').textContent = item.longDescription || 'No long description returned.';

    const shortDescription = node.querySelector('.short-description');
    if (item.shortDescription && item.shortDescription !== item.longDescription) {
      shortDescription.textContent = item.shortDescription;
    } else {
      shortDescription.remove();
    }

    const tokens = node.querySelector('.matched-tokens');
    tokens.innerHTML = (item.matchedTokens || [])
      .map((token) => `<span class="token">${escapeHtml(token)}</span>`)
      .join('');

    results.appendChild(node);
  });
}

function renderError(error) {
  summary.hidden = true;
  results.innerHTML = `
    <div class="error-state">
      <strong>Search failed.</strong><br />
      ${escapeHtml(error.message || 'The API did not return a usable response.')}
    </div>
  `;
}

function escapeHtml(value) {
  return String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;');
}

async function search(event) {
  event.preventDefault();

  if (!queryInput.value.trim()) {
    queryInput.focus();
    return;
  }

  const url = buildSearchUrl();
  searchButton.disabled = true;
  setStatus('Searching the ICD index...');

  try {
    const startedAt = performance.now();
    const response = await fetch(url.toString(), { method: 'GET' });
    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
      throw new Error(data.message || `API returned HTTP ${response.status}`);
    }

    renderSummary(data);
    renderResults(data);
    const elapsed = Math.round(performance.now() - startedAt);
    setStatus(`Search complete in ${elapsed} ms.`);
  } catch (error) {
    renderError(error);
    setStatus('Something went sideways. The details are below.');
  } finally {
    searchButton.disabled = false;
  }
}

form.addEventListener('submit', search);
clearButton.addEventListener('click', () => {
  queryInput.value = '';
  clearResults();
  queryInput.focus();
});

queryInput.focus();

