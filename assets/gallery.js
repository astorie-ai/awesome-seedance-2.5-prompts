const elements = Object.fromEntries([
  'heading', 'description', 'search-label', 'search', 'filter-label', 'topic',
  'collection-label', 'collection',
  'result-count', 'cases', 'pagination', 'previous', 'next', 'page-number',
  'repository', 'case-dialog', 'dialog-close', 'case-category', 'case-title',
  'case-credit', 'case-media', 'case-source', 'english-link', 'chinese-link',
].map(id => [id, document.getElementById(id)]));

const url = new URL(window.location.href);
const language = url.searchParams.get('lang') === 'zh-CN' ? 'zh-CN' : 'en';
const pageSize = 24;
const mediaBase = 'https://s3.astorie.ai/seedance-2.5/';
let page = 1;
let catalog;
let locale;
let media;
let lastTrigger;

const dialog = elements['case-dialog'];
const numberFormat = new Intl.NumberFormat(language);

function phrase(key, values = {}) {
  return locale.strings[key].replace(/\{(\w+)\}/g, (_, name) => values[name] ?? '');
}

async function getJSON(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`Unable to load ${path}`);
  return response.json();
}

function controlUrl(lang) {
  const target = new URL(window.location.href);
  if (lang === 'en') target.searchParams.delete('lang');
  else target.searchParams.set('lang', lang);
  return target.href;
}

function syncLanguageLinks() {
  Object.entries({ en: 'english-link', 'zh-CN': 'chinese-link' }).forEach(([lang, element]) => {
    elements[element].href = controlUrl(lang);
    if (lang === language) elements[element].setAttribute('aria-current', 'true');
    else elements[element].removeAttribute('aria-current');
  });
}

function displayTitle(item) {
  return locale.cases?.[item.id]?.title ?? item.title;
}

function displayTopic(item) {
  return locale.topics[item.topic] ?? item.category;
}

function videoUrl(item) {
  const key = media.cases[item.id]?.key;
  const expectedKey = `videos/${item.id.replace(':', '-')}.mp4`;
  if (media.baseUrl !== mediaBase || key !== expectedKey) return null;
  return new URL(expectedKey, mediaBase).href;
}

function newNode(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function displayCredit(item) {
  return [item.creator, item.date].filter(Boolean).join(' · ');
}

function makeCard(item) {
  const card = newNode('article', '', 'case-card');
  const action = newNode('button', phrase(videoUrl(item) ? 'watch' : 'openCase'), 'case-action');
  action.type = 'button';
  action.setAttribute('aria-label', `${action.textContent}: ${displayTitle(item)}`);
  action.addEventListener('click', () => {
    lastTrigger = action;
    if (window.location.hash.slice(1) === item.id) openCase(item);
    else window.location.hash = item.id;
  });
  card.append(
    newNode('p', displayTopic(item), 'tag'),
    newNode('h2', displayTitle(item)),
    newNode('p', displayCredit(item), 'case-credit'),
    action,
  );
  return card;
}

function render() {
  const query = elements.search.value.trim().toLocaleLowerCase(language);
  const topic = elements.topic.value;
  const archive = elements.collection.value === 'archive';
  const records = archive ? catalog.historical_references : catalog.cases;
  const results = records.filter(item => {
    const fields = [displayTitle(item), item.title, item.creator].join(' ').toLocaleLowerCase(language);
    return (!topic || (item.topic ?? item.category) === topic) && fields.includes(query);
  });
  const pages = Math.ceil(results.length / pageSize);
  page = Math.min(page, pages || 1);
  elements.cases.replaceChildren(...results.slice((page - 1) * pageSize, page * pageSize).map(makeCard));
  elements['result-count'].textContent = results.length
    ? phrase('count', { count: numberFormat.format(results.length) })
    : phrase('empty');
  elements.pagination.hidden = pages <= 1;
  elements.previous.disabled = page <= 1;
  elements.next.disabled = page >= pages;
  elements['page-number'].textContent = phrase('pageNumber', { page, total: pages });
}

function mediaStatus(key) {
  elements['case-media'].replaceChildren(newNode('p', phrase(key), 'media-status'));
}

function openCase(item) {
  elements['case-title'].textContent = displayTitle(item);
  elements['case-category'].textContent = displayTopic(item);
  elements['case-credit'].textContent = displayCredit(item);
  elements['case-source'].href = item.source_url;
  const source = videoUrl(item);
  if (source) {
    const video = document.createElement('video');
    video.controls = true;
    video.playsInline = true;
    video.preload = 'metadata';
    video.setAttribute('aria-label', displayTitle(item));
    video.addEventListener('error', () => mediaStatus('videoError'), { once: true });
    video.src = source;
    elements['case-media'].replaceChildren(video);
  } else {
    mediaStatus('videoUnavailable');
  }
  if (!dialog.open) dialog.showModal();
}

function openFromHash() {
  const id = window.location.hash.slice(1);
  const current = catalog.cases.find(entry => entry.id === id);
  const historical = catalog.historical_references.find(entry => entry.id === id);
  const item = current ?? historical;
  if (item) openCase(item);
  else if (dialog.open) dialog.close();
  syncLanguageLinks();
}

function setLanguage() {
  document.documentElement.lang = language;
  document.title = phrase('pageTitle');
  const copy = {
    heading: 'heading', description: 'description', 'search-label': 'searchLabel',
    'filter-label': 'filterLabel', 'collection-label': 'collectionLabel', previous: 'previous', next: 'next',
    repository: 'repository', 'dialog-close': 'close', 'case-source': 'sourceLink',
  };
  for (const [element, key] of Object.entries(copy)) elements[element].textContent = phrase(key);
  elements.search.placeholder = phrase('searchPlaceholder');
  elements.collection.replaceChildren(
    new Option(phrase('primaryCollection'), 'primary'), new Option(phrase('archiveCollection'), 'archive'),
  );
  syncLanguageLinks();
}

function setTopics() {
  const archive = elements.collection.value === 'archive';
  const choices = archive
    ? [...new Set(catalog.historical_references.map(item => item.category))].map(label => [label, label])
    : Object.entries(locale.topics);
  choices.sort((a, b) => a[1].localeCompare(b[1], language));
  elements.topic.replaceChildren(new Option(phrase('anyTopic'), ''), ...choices.map(([key, label]) => new Option(label, key)));
}

async function start() {
  locale = await getJSON(`locales/${language}.json`);
  setLanguage();
  elements['result-count'].textContent = phrase('loading');
  [catalog, media] = await Promise.all([getJSON('catalog.json'), getJSON('media.json')]);
  if (catalog.historical_references.some(item => item.id === window.location.hash.slice(1))) {
    elements.collection.value = 'archive';
  }
  setTopics();
  elements.collection.addEventListener('change', () => {
    page = 1;
    setTopics();
    render();
  });
  for (const field of [elements.search, elements.topic]) {
    field.addEventListener('input', () => {
      page = 1;
      render();
    });
  }
  elements.previous.addEventListener('click', () => { page -= 1; render(); });
  elements.next.addEventListener('click', () => { page += 1; render(); });
  dialog.addEventListener('close', () => {
    elements['case-media'].replaceChildren();
    if (window.location.hash) {
      const target = new URL(window.location.href);
      target.hash = '';
      history.replaceState(null, '', target);
      syncLanguageLinks();
    }
    lastTrigger?.focus();
  });
  window.addEventListener('hashchange', openFromHash);
  render();
  openFromHash();
}

start().catch(() => {
  elements['result-count'].textContent = locale?.strings.loadError ?? 'Could not load the catalog. Reload to try again.';
});
