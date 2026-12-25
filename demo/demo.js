// Avvia l'app contro i finti servizi: nessuna chiave, nessun costo, risposte finte.
import { createServer } from '../server.js';
import { createUpstream } from './upstream.js';

const { server } = createUpstream({ delay: 40 });
server.listen(0, '127.0.0.1', () => {
  const base = `http://127.0.0.1:${server.address().port}`;
  Object.assign(process.env, {
    MAGI_DEMO: '1',
    ANTHROPIC_BASE_URL: base,
    ANTHROPIC_API_KEY: 'demo',
    CUSTOM_BASE_URL: `${base}/v1`,
    CUSTOM_API_KEY: 'demo',
  });
  const port = Number(process.env.PORT) || 3000;
  createServer().listen(port, '127.0.0.1', () => console.log(`MAGI (DEMO, risposte finte) su http://localhost:${port}`));
});
