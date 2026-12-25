// Finti servizi IA: stesso protocollo di quelli veri, risposte preconfezionate.
import http from 'node:http';

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

const ANSWERS = {
  claude: ['**Sì, ma con gradualità.** Automatizzare i test ripaga quando il codice cambia spesso.\n\n- Parti dai flussi critici\n- Misura il tempo risparmiato\n\nIl costo iniziale è reale: va messo in conto.', 'APPROVO'],
  'demo-alfa': ['**Sì.** Le regressioni trovate presto costano molto meno di quelle trovate in produzione.\n\n1. Test unitari sulla logica\n2. Pochi test end-to-end, stabili', 'APPROVO'],
  'demo-beta': ['**No, non adesso.** Se il prodotto cambia direzione ogni settimana, i test diventano zavorra. Meglio aspettare che i requisiti si fermino.', 'RESPINGO'],
};
const SYNTHESIS = '### Punti in comune\nTutte riconoscono che i test hanno un costo iniziale.\n\n### Divergenze\nMELCHIOR-1 e BALTHASAR-2 sono favorevoli; CASPER-3 ritiene che sia troppo presto.\n\n### Conclusione\nConviene iniziare dai soli flussi critici, che cambiano meno.';

export function createUpstream({ delay = 0, answers = ANSWERS } = {}) {
  const requests = [];
  const server = http.createServer(async (req, res) => {
    let raw = '';
    for await (const chunk of req) raw += chunk;
    const body = raw ? JSON.parse(raw) : null;
    requests.push({ url: req.url, headers: req.headers, body });
    if (req.url.endsWith('/models')) return res.end(JSON.stringify({ data: [{ id: 'demo-beta' }, { id: 'demo-alfa' }] }));

    const isClaude = req.url.startsWith('/v1/messages');
    const isSynthesis = isClaude && !JSON.stringify(body.system).includes('VERDETTO');
    const answer = answers[isClaude ? 'claude' : body.model];
    if (!isSynthesis && !answer) {
      res.writeHead(404, { 'Content-Type': 'application/json' });
      return res.end(JSON.stringify({ error: { message: 'modello inesistente' } }));
    }
    const text = isSynthesis ? SYNTHESIS : `${answer[0]}\n\nVERDETTO: ${answer[1]}`;
    const parts = text.match(/[\s\S]{1,7}/g);
    res.writeHead(200, { 'Content-Type': 'text/event-stream' });
    const emit = (data) => res.write(`${data.type ? `event: ${data.type}\n` : ''}data: ${JSON.stringify(data)}\n\n`);

    await wait(delay * (isClaude ? 40 : 20));
    if (isClaude) {
      emit({ type: 'message_start', message: { id: 'msg_demo', type: 'message', role: 'assistant', model: body.model, content: [], stop_reason: null, stop_sequence: null, usage: { input_tokens: 1, output_tokens: 1 } } });
      emit({ type: 'content_block_start', index: 0, content_block: { type: 'text', text: '' } });
      for (const part of parts) {
        emit({ type: 'content_block_delta', index: 0, delta: { type: 'text_delta', text: part } });
        await wait(delay);
      }
      emit({ type: 'content_block_stop', index: 0 });
      emit({ type: 'message_delta', delta: { stop_reason: 'end_turn', stop_sequence: null }, usage: { output_tokens: 50 } });
      emit({ type: 'message_stop' });
    } else {
      for (const part of parts) {
        emit({ choices: [{ delta: { content: part }, finish_reason: null }] });
        await wait(delay);
      }
      emit({ choices: [{ delta: {}, finish_reason: 'stop' }] });
      res.write('data: [DONE]\n\n');
    }
    res.end();
  });
  return { server, requests };
}
