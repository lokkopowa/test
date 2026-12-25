// Servizi selezionabili per Melchior e Casper: parlano tutti il protocollo
// "chat completions" di OpenAI, quindi basta un solo client.
const CATALOG = [
  { id: 'openrouter', label: 'OpenRouter', baseURL: 'https://openrouter.ai/api/v1', keyEnv: 'OPENROUTER_API_KEY' },
  { id: 'openai', label: 'OpenAI', baseURL: 'https://api.openai.com/v1', keyEnv: 'OPENAI_API_KEY' },
  { id: 'gemini', label: 'Google Gemini', baseURL: 'https://generativelanguage.googleapis.com/v1beta/openai', keyEnv: 'GEMINI_API_KEY' },
  { id: 'mistral', label: 'Mistral', baseURL: 'https://api.mistral.ai/v1', keyEnv: 'MISTRAL_API_KEY' },
  { id: 'xai', label: 'xAI Grok', baseURL: 'https://api.x.ai/v1', keyEnv: 'XAI_API_KEY' },
  { id: 'deepseek', label: 'DeepSeek', baseURL: 'https://api.deepseek.com', keyEnv: 'DEEPSEEK_API_KEY' },
  { id: 'groq', label: 'Groq', baseURL: 'https://api.groq.com/openai/v1', keyEnv: 'GROQ_API_KEY' },
  { id: 'ollama', label: 'Ollama (locale)', baseURL: 'http://localhost:11434/v1', keyEnv: null },
  { id: 'custom', label: 'Personalizzato', baseURL: null, keyEnv: 'CUSTOM_API_KEY', keyOptional: true },
];

export function listProviders(env = process.env) {
  return CATALOG.map((p) => {
    // Gli indirizzi arrivano solo dall'ambiente, mai dal browser.
    const baseURL = (env[`${p.id.toUpperCase()}_BASE_URL`] || p.baseURL || '').replace(/\/+$/, '');
    const key = p.keyEnv ? env[p.keyEnv] || '' : '';
    let missing = null;
    if (!baseURL) missing = `${p.id.toUpperCase()}_BASE_URL`;
    else if (p.keyEnv && !p.keyOptional && !key) missing = p.keyEnv;
    return { id: p.id, label: p.label, baseURL, key, missing };
  });
}

export function getProvider(id, env) {
  const provider = listProviders(env).find((p) => p.id === id);
  if (!provider) throw new Error('Servizio sconosciuto');
  if (provider.missing) throw new Error(`Manca ${provider.missing} nel file .env`);
  return provider;
}

async function request(provider, path, init) {
  let res;
  try {
    res = await fetch(provider.baseURL + path, {
      ...init,
      headers: {
        'Content-Type': 'application/json',
        ...(provider.key && { Authorization: `Bearer ${provider.key}` }),
      },
    });
  } catch (err) {
    if (init.signal?.aborted) throw err;
    throw new Error(`${provider.label} non raggiungibile`);
  }
  if (!res.ok) {
    const body = await res.text();
    let detail = body;
    try {
      const json = JSON.parse(body);
      detail = (Array.isArray(json) ? json[0] : json).error?.message ?? body;
    } catch {}
    throw new Error(`${provider.label}, errore ${res.status}: ${String(detail).slice(0, 300)}`);
  }
  return res;
}

export async function listModels(provider, signal) {
  const res = await request(provider, '/models', { signal });
  const { data } = await res.json();
  return (data ?? []).map((m) => String(m.id).replace(/^models\//, '')).sort();
}

export async function streamChat({ provider, model, system, prompt, signal, onText }) {
  const res = await request(provider, '/chat/completions', {
    method: 'POST',
    signal,
    body: JSON.stringify({
      model,
      stream: true,
      messages: [
        { role: 'system', content: system },
        { role: 'user', content: prompt },
      ],
    }),
  });

  const decoder = new TextDecoder();
  let buffer = '';
  let text = '';
  let finish = null;
  const readLine = (line) => {
    if (!line.startsWith('data:')) return;
    const data = line.slice(5).trim();
    if (!data || data === '[DONE]') return;
    const event = JSON.parse(data);
    if (event.error) throw new Error(`${provider.label}: ${event.error.message ?? 'errore durante la risposta'}`);
    const choice = event.choices?.[0];
    if (typeof choice?.delta?.content === 'string' && choice.delta.content) {
      text += choice.delta.content;
      onText(choice.delta.content);
    }
    finish = choice?.finish_reason ?? finish;
  };
  for await (const chunk of res.body) {
    buffer += decoder.decode(chunk, { stream: true });
    const lines = buffer.split('\n');
    buffer = lines.pop();
    lines.forEach(readLine);
  }
  readLine(buffer + decoder.decode());

  if (!text.trim()) throw new Error(`${provider.label}: risposta vuota${finish ? ` (${finish})` : ''}`);
  let notice = null;
  if (finish === 'length') notice = 'Risposta troncata: raggiunto il limite di lunghezza.';
  else if (finish === 'content_filter') notice = 'Risposta interrotta dal filtro del servizio.';
  else if (!finish) notice = 'La connessione si è chiusa prima della fine: la risposta può essere incompleta.';
  return { text, notice };
}
