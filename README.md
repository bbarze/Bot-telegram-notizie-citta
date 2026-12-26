# Notizie Ravenna su Telegram

Bot che legge i feed RSS di testate locali e pubblica le novità (titolo e link) su un canale Telegram. Gira su GitHub Actions, senza server.

## Come funziona

1. Circa ogni 15 minuti GitHub Actions avvia `bot.py`.
2. Lo script legge i feed elencati in `feeds.txt`.
3. Individua le notizie non ancora pubblicate e le invia al canale Telegram.
4. Registra ogni notizia inviata in `storico.json` e la modifica viene salvata nel repository.

### Quante notizie pubblica ogni esecuzione

- Ogni esecuzione invia al massimo **15 notizie** in totale, per tutti i feed. Il limite è `MAX_INVII` in `bot.py`.
- Le notizie rimaste fuori dal limite restano da pubblicare e vengono considerate al giro successivo.
- Al primo avvio di un feed vengono prese al massimo **3 notizie** di quel feed. Le altre notizie già presenti nel feed vengono registrate come viste, senza essere inviate. Questo limite è `PRIMO_AVVIO` in `bot.py`.
- Gli invii successivi iniziano dalle notizie più vecchie presenti nei risultati dei feed e procedono verso le più recenti.
- Tra un invio riuscito e il successivo il bot attende **3 secondi**, per rispettare i limiti di Telegram.

Una notizia inviata con successo viene registrata in `storico.json`; in caso di errore non viene considerata pubblicata e può essere ritentata. Le esecuzioni pianificate possono partire circa ogni 15 minuti, ma GitHub Actions può ritardarle o saltarle.

## File

| File | Contenuto |
|---|---|
| `bot.py` | Lo script |
| `feeds.txt` | Fonti, un indirizzo per riga (`#` per i commenti) |
| `storico.json` | Notizie già viste (aggiornato dal bot) |
| `requirements.txt` | Librerie: feedparser, requests, python-dotenv |
| `.env.example` | Modello per il file `.env` locale |
| `.github/workflows/esegui_bot.yml` | Pianificazione su GitHub |

## Installazione

1. Crea il bot con `@BotFather` e aggiungilo come amministratore del canale.
2. Carica il progetto in un repository GitHub pubblico.
3. In **Settings → Secrets and variables → Actions → Secrets** crea:
   - `TELEGRAM_TOKEN`: il token di BotFather
   - `TELEGRAM_CHAT_ID`: `@nomecanale`, oppure l'ID numerico (`-100…`) se il canale è privato
4. In **Actions → Notizie Ravenna** premi **Run workflow**.

## Prova in locale

```bash
pip install -r requirements.txt
python bot.py --prova   # mostra cosa invierebbe, senza token
python bot.py           # invia davvero (richiede il file .env)
```

Per il file `.env`, copia `.env.example` e inserisci i tuoi dati. Non pubblicarlo mai: è già escluso da `.gitignore`.

Prima di modificare i file sul PC esegui `git pull --rebase`.

## Configurazione

- **Fonti:** modifica `feeds.txt`.
- **Filtro per città:** in `bot.py`, per esempio `CATEGORIE = {"ravenna", "cervia"}`. Funziona solo con i feed che hanno queste categorie.
- **Limiti:** `PRIMO_AVVIO`, `MAX_INVII`, `GIORNI` e `PAUSA` in `bot.py`.
- **Frequenza:** la riga `cron` in `esegui_bot.yml`.

## Problemi comuni

| Messaggio | Cosa fare |
|---|---|
| `Mancano TELEGRAM_TOKEN o TELEGRAM_CHAT_ID` | Controlla che siano *Secrets* e che i nomi siano esatti |
| `SALTATO … 403` | Il sito rifiuta la richiesta: rimuovi il feed o chiedi alla redazione |
| `SALTATO … 404` | Indirizzo del feed sbagliato |
| `Errore Telegram 401` o `404` | Token errato o revocato |
| `Errore Telegram 400` o `403` | Chat ID errato, o bot non amministratore del canale |

## Note

- GitHub può ritardare o saltare le esecuzioni pianificate.
- Nei repository pubblici le disattiva dopo 60 giorni senza attività: controlla ogni tanto la scheda **Actions**.
- La stessa notizia può arrivare da due testate diverse.
- Il bot pubblica solo titolo e link; gli articoli restano delle rispettive testate.
