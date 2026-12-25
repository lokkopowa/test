import http from 'node:http';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { claudeModel, streamClaude } from './lib/claude.js';
import { getProvider, listModels, listProviders, streamChat } from './lib/providers.js';
import { parseAnswer, resolve, synthesisPrompt, systemPrompt, SYNTHESIS_SYSTEM } from './lib/magi.js';

const file = (path, type) => ({ path: new URL(path, import.meta.url), type: `${type}; charset=utf-8` });
const STATIC = {
  '/': file('public/index.html', 'text/html'),
  '/style.css': file('public/style.css', 'text/css'),
  '/app.js': file('public/app.js', 'text/javascript'),
  '/vendor/marked.js': file('node_modules/marked/lib/marked.esm.js', 'text/javascript'),
  '/vendor/purify.js': file('node_modules/dompurify/dist/purify.es.mjs', 'text/javascript'),
};
const CSP = "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'; base-uri 'none'";
const MAX_BODY = 200_000;
const TIMEOUT_MS = 10 * 60_000;

class BadRequest extends Error {}

function sendJson(res, status, body) {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(body));
}

async function readBody(req) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    if ((size += chunk.length) > MAX_BODY) throw new BadRequest('Domanda troppo lunga');
    chunks.push(chunk);
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch {
    throw new BadRequest('Richiesta non valida');
  }
}

async function ask(req, res) {
  // Un sito esterno non può inviare JSON qui senza il consenso CORS, che non diamo mai.
  if (!req.headers['content-type']?.startsWith('application/json')) throw new BadRequest('Richiesta non valida');
  const body = await readBody(req);
  const question = typeof body?.question === 'string' ? body.question.trim() : '';
  if (!question) throw new BadRequest('Scrivi una domanda');

  const closed = new AbortController();
  res.on('close', () => closed.abort());
  const signal = AbortSignal.any([closed.signal, AbortSignal.timeout(TIMEOUT_MS)]);
  res.writeHead(200, { 'Content-Type': 'application/x-ndjson; charset=utf-8', 'Cache-Control': 'no-store' });
  const send = (event) => res.writableEnded || res.write(JSON.stringify(event) + '\n');
  const explain = (err) => (signal.aborted ? 'Tempo scaduto' : err.message);

  const consult = async (unit) => {
    const call = {
      system: systemPrompt(unit, Boolean(body.personas)),
      prompt: question,
      signal,
      onText: (text) => send({ type: 'delta', unit, text }),
    };
    try {
      let answer;
      if (unit === 'balthasar') {
        answer = await streamClaude(call); // L'unità centrale è sempre Claude.
      } else {
        const choice = body.units?.[unit];
        const provider = getProvider(choice?.provider);
        const model = typeof choice.model === 'string' ? choice.model.trim() : '';
        if (!model) throw new Error('Scegli un modello');
        answer = await streamChat({ ...call, provider, model });
      }
      const { text, vote } = parseAnswer(answer.text);
      send({ type: 'done', unit, text, vote, notice: answer.notice });
      return { unit, text, vote };
    } catch (err) {
      send({ type: 'error', unit, message: explain(err) });
      return { unit, vote: null };
    }
  };

  const answers = await Promise.all(['melchior', 'balthasar', 'casper'].map(consult));
  send({ type: 'resolution', ...resolve(answers.map((a) => a.vote)) });

  const valid = answers.filter((a) => a.text);
  if (body.synthesis && valid.length >= 2 && !signal.aborted) {
    try {
      const { text, notice } = await streamClaude({
        system: SYNTHESIS_SYSTEM,
        prompt: synthesisPrompt(question, valid),
        signal,
        onText: (delta) => send({ type: 'delta', unit: 'synthesis', text: delta }),
      });
      send({ type: 'done', unit: 'synthesis', text, notice });
    } catch (err) {
      send({ type: 'error', unit: 'synthesis', message: explain(err) });
    }
  }
  send({ type: 'end' });
  res.end();
}

async function handle(req, res) {
  const url = new URL(req.url, 'http://localhost');
  res.setHeader('X-Content-Type-Options', 'nosniff');
  // Blocca il DNS rebinding: le chiavi sono usabili solo da questo computer.
  if (!/^(localhost|127\.0\.0\.1)(:\d+)?$/.test(req.headers.host ?? '')) return sendJson(res, 403, { error: 'Host non consentito' });

  if (req.method === 'GET' && url.pathname === '/api/config') {
    return sendJson(res, 200, {
      claude: claudeModel(),
      demo: Boolean(process.env.MAGI_DEMO),
      providers: listProviders().map(({ id, label, missing }) => ({ id, label, missing })),
    });
  }
  if (req.method === 'GET' && url.pathname === '/api/models') {
    try {
      const provider = getProvider(url.searchParams.get('provider'));
      return sendJson(res, 200, { models: await listModels(provider, AbortSignal.timeout(15_000)) });
    } catch (err) {
      return sendJson(res, 502, { error: err.message });
    }
  }
  if (req.method === 'POST' && url.pathname === '/api/ask') return ask(req, res);

  const asset = req.method === 'GET' && Object.hasOwn(STATIC, url.pathname) && STATIC[url.pathname];
  if (!asset) return sendJson(res, 404, { error: 'Non trovato' });
  const content = await readFile(asset.path);
  res.writeHead(200, { 'Content-Type': asset.type, 'Content-Security-Policy': CSP, 'Cache-Control': 'no-cache' });
  res.end(content);
}

export function createServer() {
  return http.createServer((req, res) => {
    handle(req, res).catch((err) => {
      if (!(err instanceof BadRequest)) console.error(err);
      if (res.headersSent) return res.end();
      sendJson(res, err instanceof BadRequest ? 400 : 500, { error: err instanceof BadRequest ? err.message : 'Errore interno' });
    });
  });
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const port = Number(process.env.PORT) || 3000;
  createServer().listen(port, '127.0.0.1', () => console.log(`MAGI attivo su http://localhost:${port}`));
}
