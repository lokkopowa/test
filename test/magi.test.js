import test from 'node:test';
import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from '../server.js';
import { createUpstream } from '../demo/upstream.js';
import { parseAnswer, resolve } from '../lib/magi.js';

test('legge il voto anche se decorato in markdown', () => {
  assert.deepEqual(parseAnswer('Sì.\n\n**VERDETTO: APPROVO**\n'), { text: 'Sì.', vote: 'approve' });
  assert.deepEqual(parseAnswer('No.\nVerdetto: respingo.'), { text: 'No.', vote: 'reject' });
  assert.deepEqual(parseAnswer('Il VERDETTO: APPROVO va scritto in fondo.\nFine.').vote, null);
  assert.equal(parseAnswer('Nessun voto').vote, null);
});

test('serve la maggioranza di 2 su 3', () => {
  assert.deepEqual(resolve(['approve', 'approve', 'reject']), { result: 'approve', count: 2 });
  assert.equal(resolve(['approve', 'reject', 'conditional']).result, 'deadlock');
  assert.equal(resolve(['approve', null, null]).result, 'deadlock');
});

test('consultazione completa', async (t) => {
  const { server: upstream, requests } = createUpstream();
  await once(upstream.listen(0, '127.0.0.1'), 'listening');
  const base = `http://127.0.0.1:${upstream.address().port}`;
  Object.assign(process.env, { ANTHROPIC_BASE_URL: base, ANTHROPIC_API_KEY: 'k-claude', CUSTOM_BASE_URL: `${base}/v1`, CUSTOM_API_KEY: 'k-custom' });
  delete process.env.OPENAI_API_KEY;
  delete process.env.CLAUDE_MODEL;
  const app = createServer();
  await once(app.listen(0, '127.0.0.1'), 'listening');
  const url = `http://127.0.0.1:${app.address().port}`;
  t.after(() => { app.close(); upstream.close(); app.closeAllConnections(); upstream.closeAllConnections(); });

  const ask = async (body) => {
    const res = await fetch(`${url}/api/ask`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    return { status: res.status, events: (await res.text()).trim().split('\n').map((l) => JSON.parse(l)) };
  };
  const units = { melchior: { provider: 'custom', model: 'demo-alfa' }, casper: { provider: 'custom', model: 'demo-beta' } };

  await t.test('tre risposte, maggioranza e sintesi', async () => {
    const { events } = await ask({ question: 'Testiamo?', units, synthesis: true });
    const done = Object.fromEntries(events.filter((e) => e.type === 'done').map((e) => [e.unit, e]));
    assert.deepEqual([done.melchior.vote, done.balthasar.vote, done.casper.vote], ['approve', 'approve', 'reject']);
    assert.ok(!done.balthasar.text.includes('VERDETTO'));
    assert.equal(done.melchior.notice, null);
    assert.ok(done.synthesis.text.includes('Divergenze'));
    assert.deepEqual(events.find((e) => e.type === 'resolution'), { type: 'resolution', result: 'approve', count: 2 });
    const claude = requests.find((r) => r.url.startsWith('/v1/messages'));
    assert.equal(claude.body.model, 'claude-opus-5-6');
    assert.equal(claude.headers.authorization, 'Bearer k-claude');
    assert.equal(requests.find((r) => r.body?.model === 'demo-alfa').headers.authorization, 'Bearer k-custom');
  });

  await t.test('l\'unità centrale resta Claude anche se il browser chiede altro', async () => {
    requests.length = 0;
    await ask({ question: 'x', units: { ...units, balthasar: { provider: 'custom', model: 'demo-beta' } } });
    assert.equal(requests.filter((r) => r.url.startsWith('/v1/messages')).length, 1);
    assert.equal(requests.filter((r) => r.body.model === 'demo-beta').length, 1);
  });

  await t.test('un guasto non ferma le altre unità', async () => {
    const { events } = await ask({ question: 'x', units: { melchior: { provider: 'openai', model: 'm' }, casper: { provider: 'custom', model: 'boh' } } });
    const errors = Object.fromEntries(events.filter((e) => e.type === 'error').map((e) => [e.unit, e.message]));
    assert.match(errors.melchior, /OPENAI_API_KEY/);
    assert.match(errors.casper, /404: modello inesistente/);
    assert.ok(events.some((e) => e.type === 'done' && e.unit === 'balthasar'));
    assert.equal(events.find((e) => e.type === 'resolution').result, 'deadlock');
  });

  await t.test('niente chiavi verso il browser, input vuoto rifiutato', async () => {
    const config = await (await fetch(`${url}/api/config`)).text();
    assert.ok(!config.includes('k-custom') && !config.includes('k-claude'));
    assert.equal((await ask({ question: '  ' })).status, 400);
  });
});
