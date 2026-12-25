import { marked } from '/vendor/marked.js';
import DOMPurify from '/vendor/purify.js';

const $ = (selector, root = document) => root.querySelector(selector);
const CHOICES = ['casper', 'melchior'];
const UNITS = ['casper', 'balthasar', 'melchior'];
const STATES = {
  idle: ['待機', 'In attesa'],
  busy: ['審議中', 'In analisi'],
  approve: ['承認', 'Approvato'],
  reject: ['否定', 'Respinto'],
  conditional: ['条件付', 'Condizionato'],
  info: ['情報', 'Informativo'],
  none: ['無効', 'Voto assente'],
  error: ['故障', 'Errore'],
  deadlock: ['膠着', 'Nessuna maggioranza'],
};
const STORE = 'magi-settings';

const saved = (() => {
  try { return JSON.parse(localStorage.getItem(STORE)) ?? {}; } catch { return {}; }
})();
const texts = {};
let config;
let running = null;

// Le risposte sono testo non fidato: niente immagini, stili o moduli.
const render = (text) =>
  DOMPurify.sanitize(marked.parse(text, { breaks: true }), {
    FORBID_TAGS: ['img', 'style', 'form', 'input', 'button', 'video', 'audio', 'svg', 'math'],
    FORBID_ATTR: ['style', 'id', 'class'],
  });
DOMPurify.addHook('afterSanitizeAttributes', (node) => {
  if (node.tagName === 'A') { node.target = '_blank'; node.rel = 'noopener noreferrer'; }
});

const article = (unit) => $(`article[data-unit=${unit}]`);
const modelName = (unit) => (unit === 'balthasar' ? config.claude : $(`#${unit}-model`).value.trim());

function setState(unit, state) {
  const [kanji, label] = STATES[state];
  const block = $(`.unit[data-unit=${unit}]`);
  block.dataset.vote = state;
  $('.kanji', block).textContent = kanji;
  $('.state', block).textContent = label;
  article(unit).dataset.vote = state;
}

function showModel(unit) {
  const name = modelName(unit).split('/').pop();
  $(`.unit[data-unit=${unit}] .model`).textContent = name.length > 27 ? `${name.slice(0, 26)}…` : name;
}

function setResult(text, state = '') {
  $('#result').textContent = text;
  $('#result').dataset.vote = state;
}

function save() {
  if (config.demo) return;
  const data = { synthesis: $('#synthesis').checked, personas: $('#personas').checked, units: selection() };
  try { localStorage.setItem(STORE, JSON.stringify(data)); } catch {}
}

const selection = () =>
  Object.fromEntries(CHOICES.map((u) => [u, { provider: $(`#${u}-provider`).value, model: modelName(u) }]));

async function loadModels(unit) {
  const id = $(`#${unit}-provider`).value;
  const hint = $(`fieldset[data-unit=${unit}] .hint`);
  const list = $(`#${unit}-models`);
  const current = () => $(`#${unit}-provider`).value === id;
  list.replaceChildren();
  const provider = config.providers.find((p) => p.id === id);
  if (provider.missing) {
    hint.textContent = `Aggiungi ${provider.missing} al file .env e riavvia.`;
    return;
  }
  hint.textContent = 'Carico i modelli…';
  try {
    const res = await fetch(`/api/models?provider=${encodeURIComponent(id)}`);
    const data = await res.json();
    if (!current()) return;
    if (!res.ok) throw new Error(data.error);
    list.replaceChildren(...data.models.map((m) => new Option(m, m)));
    hint.textContent = `${data.models.length} modelli: scrivi per cercare.`;
  } catch (err) {
    if (current()) hint.textContent = `${err.message}. Puoi scrivere il nome del modello a mano.`;
  }
}

const pending = new Set();
function draw(unit) {
  if (pending.has(unit)) return;
  pending.add(unit);
  requestAnimationFrame(() => {
    pending.delete(unit);
    $('.body', article(unit)).innerHTML = render(texts[unit]);
  });
}

function onEvent(event) {
  const { unit } = event;
  if (event.type === 'delta') {
    if (unit === 'synthesis') article(unit).hidden = false;
    texts[unit] += event.text;
    draw(unit);
  } else if (event.type === 'done') {
    texts[unit] = event.text;
    draw(unit);
    $('.notice', article(unit)).textContent = event.notice ?? '';
    if (unit !== 'synthesis') setState(unit, event.vote ?? 'none');
  } else if (event.type === 'error') {
    article(unit).hidden = false;
    $('.notice', article(unit)).textContent = event.message;
    if (unit !== 'synthesis') setState(unit, 'error');
  } else if (event.type === 'resolution') {
    const label = STATES[event.result][1];
    setResult(event.count ? `${label}, ${event.count} su 3` : label, event.result);
  } else if (event.type === 'end') {
    return true;
  }
  return false;
}

async function consult(event) {
  event.preventDefault();
  if (running) return;
  const question = $('#question').value.trim();
  if (!question) return;
  save();
  running = new AbortController();
  $('#problem').textContent = '';
  $('#submit').disabled = true;
  $('#stop').hidden = false;
  $('#answers').hidden = false;
  $('#code').textContent = question.length > 90 ? `${question.slice(0, 89)}…` : question;
  setResult('In deliberazione');
  $('#console').scrollIntoView({ block: 'nearest' });
  for (const unit of [...UNITS, 'synthesis']) {
    texts[unit] = '';
    $('.body', article(unit)).replaceChildren();
    $('.notice', article(unit)).textContent = '';
  }
  article('synthesis').hidden = true;
  for (const unit of UNITS) {
    setState(unit, 'busy');
    $('.meta', article(unit)).textContent = modelName(unit) || 'Nessun modello scelto';
  }

  let finished = false;
  try {
    const res = await fetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, units: selection(), synthesis: $('#synthesis').checked, personas: $('#personas').checked }),
      signal: running.signal,
    });
    if (!res.ok) throw new Error((await res.json()).error);
    const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
    let buffer = '';
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split('\n');
      buffer = lines.pop();
      for (const line of lines) if (onEvent(JSON.parse(line))) finished = true;
    }
    if (!finished) throw new Error('Il server ha chiuso la connessione prima della fine');
  } catch (err) {
    $('#problem').textContent = running.signal.aborted ? 'Consultazione interrotta.' : err.message;
    for (const unit of UNITS) if (article(unit).dataset.vote === 'busy') setState(unit, 'idle');
    if ($('#result').textContent === 'In deliberazione') setResult('—');
  }
  running = null;
  $('#submit').disabled = false;
  $('#stop').hidden = true;
}

async function init() {
  config = await (await fetch('/api/config')).json();
  $('#demo').hidden = !config.demo;
  $('#claude-model').textContent = config.claude;
  $('#synthesis').checked = saved.synthesis ?? true;
  $('#personas').checked = saved.personas ?? false;
  const firstReady = config.providers.find((p) => !p.missing && p.id !== 'ollama') ?? config.providers[0];
  CHOICES.forEach((unit, i) => {
    const select = $(`#${unit}-provider`);
    const input = $(`#${unit}-model`);
    select.replaceChildren(...config.providers.map((p) => new Option(p.missing ? `${p.label} (da configurare)` : p.label, p.id)));
    if (config.demo) {
      select.value = 'custom';
      input.value = ['demo-beta', 'demo-alfa'][i];
    } else {
      const old = saved.units?.[unit];
      select.value = config.providers.some((p) => p.id === old?.provider) ? old.provider : firstReady.id;
      input.value = old?.model ?? '';
    }
    select.addEventListener('change', () => { input.value = ''; showModel(unit); loadModels(unit); });
    input.addEventListener('input', () => showModel(unit));
    loadModels(unit);
  });
  for (const unit of UNITS) { setState(unit, 'idle'); showModel(unit); }
  $('#form').addEventListener('submit', consult);
  $('#stop').addEventListener('click', () => running?.abort());
  $('#question').addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) $('#form').requestSubmit();
  });
}

init().catch(() => { $('#problem').textContent = 'Server non raggiungibile: riavvialo e ricarica la pagina.'; });
