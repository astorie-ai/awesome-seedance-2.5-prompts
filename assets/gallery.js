const elements = Object.fromEntries([
  'heading', 'description', 'search-label', 'search', 'filter-label', 'topic',
  'collection-label', 'collection',
  'result-count', 'cases', 'pagination', 'previous', 'next', 'page-number',
  'repository', 'case-dialog', 'dialog-close', 'case-category', 'case-title',
  'case-credit', 'case-media', 'english-link', 'chinese-link',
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
  const response = await fetch(path, { cache: 'no-cache' });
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

function caseClips(item) {
  if (media.baseUrl !== mediaBase) return [];
  const record = media.cases[item.id];
  if (!record) return [];
  const videoPattern = new RegExp(`^videos/${item.id}(?:-[0-9]+)?\\.mp4$`);
  const variants = Array.isArray(record.clips) ? record.clips : [record];
  return variants.filter(clip => videoPattern.test(clip.key)).map(clip => {
    const poster = clip.key.replace(/^videos\//, 'posters/').replace(/\.mp4$/, '.jpg');
    return {
      video: new URL(clip.key, mediaBase).href,
      poster: clip.poster === poster ? new URL(poster, mediaBase).href : null,
    };
  });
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

function caseFragment(id) {
  return id.replace(/^case-/, 'astorie-');
}

function makeCard(item) {
  const card = newNode('article', '', 'case-card');
  const clips = caseClips(item);
  const action = newNode('button', phrase(clips.length ? 'watch' : 'openCase'), 'case-action');
  action.type = 'button';
  action.setAttribute('aria-label', `${action.textContent}: ${displayTitle(item)}`);
  action.addEventListener('click', () => {
    lastTrigger = action;
    const fragment = caseFragment(item.id);
    if (window.location.hash.slice(1) === fragment) openCase(item);
    else window.location.hash = fragment;
  });
  if (clips[0]?.poster) {
    const image = document.createElement('img');
    image.className = 'case-poster';
    image.alt = '';
    image.loading = 'lazy';
    image.decoding = 'async';
    image.addEventListener('error', () => image.remove(), { once: true });
    image.src = clips[0].poster;
    card.append(image);
  }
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
  const clips = caseClips(item);
  if (clips.length) {
    const players = clips.map((clip, index) => {
      const player = newNode('section', '', 'clip');
      const video = document.createElement('video');
      const clipTitle = clips.length > 1 ? phrase('clipNumber', { number: index + 1 }) : displayTitle(item);
      if (clips.length > 1) player.append(newNode('h3', clipTitle));
      video.controls = true;
      video.playsInline = true;
      video.preload = 'none';
      video.setAttribute('aria-label', clipTitle);
      video.addEventListener('error', () => video.replaceWith(newNode('p', phrase('videoError'), 'media-status')), { once: true });
      if (clip.poster) video.poster = clip.poster;
      video.src = clip.video;
      player.append(video);
      return player;
    });
    elements['case-media'].replaceChildren(...players);
  } else {
    mediaStatus('videoUnavailable');
  }
  if (!dialog.open) dialog.showModal();
}

function openFromHash() {
  const fragment = window.location.hash.slice(1);
  const legacy = fragment.match(/^[a-z]+:([0-9]+)$/i);
  const currentId = legacy ? `case-${legacy[1]}` : fragment.replace(/^astorie-/, 'case-');
  const archiveId = legacy ? `archive-${legacy[1]}` : fragment;
  const item = catalog.cases.find(entry => entry.id === currentId)
    ?? catalog.historical_references.find(entry => entry.id === archiveId);
  if (item) {
    const canonical = caseFragment(item.id);
    if (canonical !== fragment) history.replaceState(null, '', `#${canonical}`);
    if (item.id.startsWith('archive-') && elements.collection.value !== 'archive') {
      elements.collection.value = 'archive';
      page = 1;
      setTopics();
      render();
    }
    openCase(item);
  }
  else if (dialog.open) dialog.close();
  syncLanguageLinks();
}

function setLanguage() {
  document.documentElement.lang = language;
  document.title = phrase('pageTitle');
  const copy = {
    heading: 'heading', description: 'description', 'search-label': 'searchLabel',
    'filter-label': 'filterLabel', 'collection-label': 'collectionLabel', previous: 'previous', next: 'next',
    repository: 'repository', 'dialog-close': 'close',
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
