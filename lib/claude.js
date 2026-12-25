import Anthropic from '@anthropic-ai/sdk';

export const claudeModel = () => process.env.CLAUDE_MODEL || 'claude-opus-5-6';

// Modelli che accettano il ripiego lato server quando un filtro rifiuta la richiesta.
const WITH_FALLBACK = /^claude-(opus-5(-[56])?|sonnet-5-[56]|fable-5-[12])$/;

// Una riga vuota nel file .env nasconderebbe l'accesso fatto con `ant auth login`.
if (!process.env.ANTHROPIC_API_KEY) delete process.env.ANTHROPIC_API_KEY;

let client;

export async function streamClaude({ system, prompt, signal, onText }) {
  const model = claudeModel();
  try {
    client ??= new Anthropic();
    const stream = client.beta.messages.stream(
      {
        model,
        max_tokens: 32000,
        thinking: { type: 'adaptive' },
        output_config: { effort: 'medium' },
        system,
        messages: [{ role: 'user', content: prompt }],
        ...(WITH_FALLBACK.test(model) && {
          betas: ['server-side-fallback-2026-07-01'],
          fallbacks: 'default',
        }),
      },
      { signal },
    );
    stream.on('text', onText);
    const message = await stream.finalMessage();
    if (message.stop_reason === 'refusal') throw new Error('Claude ha rifiutato di rispondere a questa domanda');
    const text = message.content.filter((b) => b.type === 'text').map((b) => b.text).join('');
    if (!text.trim()) throw new Error('Claude: risposta vuota');
    return {
      text,
      notice: message.stop_reason === 'max_tokens' ? 'Risposta troncata: raggiunto il limite di lunghezza.' : null,
    };
  } catch (err) {
    if (signal?.aborted) throw err;
    if (err instanceof Anthropic.AuthenticationError) throw new Error('Claude: chiave ANTHROPIC_API_KEY non valida');
    if (err instanceof Anthropic.RateLimitError) throw new Error('Claude: troppe richieste, riprova tra poco');
    if (err instanceof Anthropic.APIConnectionError) throw new Error('Claude non raggiungibile');
    if (err instanceof Anthropic.APIError && err.status) throw new Error(`Claude, errore ${err.status}: ${err.message.slice(0, 300)}`);
    if (/authentication|api.?key|credential/i.test(err.message)) throw new Error('Manca ANTHROPIC_API_KEY nel file .env');
    throw err;
  }
}
