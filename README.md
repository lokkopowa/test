# MAGI System

Fai una domanda, rispondono tre IA in parallelo, come i supercomputer di *Neon Genesis Evangelion*.

- **Balthasar-2** (al centro): sempre Claude, il server non permette di cambiarlo.
- **Melchior-1** e **Casper-3**: li scegli tu tra OpenRouter, OpenAI, Gemini, Mistral, Grok, DeepSeek, Groq, Ollama o qualsiasi servizio compatibile con l'API di OpenAI.

Ogni unità vota: approvato, respinto, condizionato, oppure informativo per le domande aperte. Servono 2 voti uguali su 3. Alla fine Claude confronta le risposte senza sapere quale modello le ha scritte.

## Avvio

Serve Node.js 22.9 o successivo.

```sh
npm install
npm run demo            # prova con risposte finte, senza chiavi

cp .env.example .env    # inserisci le tue chiavi
npm start               # http://localhost:3000
```

Al posto di `ANTHROPIC_API_KEY` puoi usare `ant auth login` (CLI `ant`: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).

## Note

- Ogni domanda fa tre chiamate a pagamento, quattro con la sintesi.
- Le chiavi restano nel server, che accetta connessioni solo da questo computer. Non pubblicarlo su internet così com'è: chiunque potrebbe usare le tue chiavi.
- `CLAUDE_MODEL` cambia il modello Claude; serve uno recente, che supporti il pensiero adattivo.
- Test: `npm test`.

Progetto amatoriale, non affiliato ai titolari di Evangelion.
