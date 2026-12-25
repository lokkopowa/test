# Tutor dogfight

Un tutor vocale per i combattimenti contro gli NPC in Star Citizen. Guarda
l'immagine dello schermo, segue il nemico agganciato e ti dice a voce cosa fare.

Non legge la memoria, i file o la rete del gioco e non preme nessun comando.

**Attenzione:** l'EULA di Star Citizen vieta il software esterno non autorizzato
che dà un vantaggio, senza eccezioni chiare per gli NPC. Usarlo durante il gioco
può costare l'account. Il tutor non sa distinguere un NPC da un giocatore:
fermalo se incontri giocatori veri.

## Avvio (Windows)

1. Installa Python 3.10 o successivo da python.org.
2. Fai doppio clic su `avvia.bat`. La prima volta scarica i componenti.
3. Premi **Demo**: senza aprire il gioco senti la voce e vedi un finto nemico.

## Nel gioco

1. Imposta Star Citizen in finestra senza bordi e disattiva l'HDR.
2. Aggancia un nemico, premi **Calibra colore** e torna al gioco entro 5 secondi.
   Nella foto dello schermo clicca sulla linea colorata del marcatore del nemico.
3. Premi **Avvia**. Nell'anteprima il riquadro verde deve restare sul nemico.
   Se possibile, tieni la finestra del tutor su un secondo monitor.

**Prova un video** fa la stessa analisi su una registrazione: è il modo migliore
per controllare la calibrazione.

## Cosa dice

| Frase | Quando |
|---|---|
| "Collisione! Scarta a destra!" | impatto stimato entro 2,5 secondi |
| "Ostacolo davanti! Vira!" | qualcosa cresce in fretta al centro dello schermo |
| "Arriva addosso, spostati a sinistra" | impatto stimato entro 5 secondi |
| "Sta per andare in alto" | riconosce una sequenza di manovre già vista |
| "È uscito a destra, seguilo" | il nemico è uscito dallo schermo |

Le previsioni arrivano dopo aver visto più volte la stessa sequenza. Quello che
impara resta in `.dogfight-tutor` nella cartella utente: cancellala per ripartire da zero.

## Limiti

- Provato solo su scene simulate, non ancora su immagini vere di Star Citizen.
- Vede solo il nemico sullo schermo, non chi ti arriva alle spalle.
- Scritte o spie dello stesso colore del marcatore possono confonderlo.

## Test

    pip install pytest
    python -m pytest
