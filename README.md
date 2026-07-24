# Rubra Image Forge

**R3 — Token Pipeline Foundation · versione 0.3.0**

Rubra Image Forge è un'app desktop locale per analizzare e convertire immagini senza modificare i file originali.

R3 mantiene integralmente il preflight e il motore WebP della baseline validata **R2 v0.2.0** e aggiunge una modalità specialistica per produrre token di gioco da immagini grandi con sfondo bianco, chiaro o a checkerboard incorporato.

## Correzione terminologica fondamentale

In R3, **BassAura** non indica un filtro inventato dal progetto.

È l'interpolazione **LoHalo di GIMP/GEGL** selezionata esplicitamente con:

```text
sampler=lohalo
```

Non è:

- bicubica;
- NoHalo / NoAura;
- Lanczos;
- nitidezza;
- micro-contrasto.

La modalità Token non simula BassAura con Pillow e non applica fallback silenziosi. Se GEGL non è disponibile o non supera il test LoHalo, il preflight Token viene bloccato con un messaggio esplicito.

## Modalità disponibili

- **Conversione standard** — conversione WebP sicura della baseline R2.
- **Token BassAura 256×256** — ridimensionamento GEGL LoHalo, estrazione dello sfondo e scrittura WebP con alpha reale.

## Pipeline Token

Per ogni file la modalità Token esegue esattamente:

1. ridimensionamento con **GEGL LoHalo / BassAura**;
2. centratura su canvas trasparente **256×256**, senza un secondo ridimensionamento;
3. rimozione dello sfondo collegato ai bordi oppure conservazione dell'alpha esistente;
4. feather controllato e decontaminazione dell'alone del fondo;
5. scrittura WebP;
6. riapertura e verifica di formato, dimensioni e alpha;
7. pubblicazione atomica nella destinazione pianificata.

Non vengono applicati automaticamente contrasto, sharpen o filtri artistici.

## Requisito BassAura

La modalità Token richiede l'eseguibile GEGL distribuito normalmente con GIMP:

```text
gegl.exe
```

oppure:

```text
gegl-0.4.exe
```

L'app cerca automaticamente:

- il `PATH` di sistema;
- la variabile `RUBRA_GEGL_PATH`;
- le cartelle comuni di GIMP su Windows;
- il percorso selezionato manualmente nella scheda **Token R3**.

Il pulsante **Rileva e testa** non controlla soltanto l'esistenza del file: genera una piccola immagine temporanea ed esegue davvero un ridimensionamento con `sampler=lohalo`.

GIMP e GEGL non sono inclusi nello ZIP.

## Formati

Input predefiniti:

- PNG;
- JPG/JPEG;
- WebP;
- BMP;
- TIFF.

Output Token:

- WebP;
- canvas fisso 256×256;
- alpha reale;
- nome base del sorgente mantenuto.

Le immagini non quadrate vengono ridimensionate mantenendo il rapporto e centrate sul canvas trasparente.

## Rimozione dello sfondo

### `auto_border`

Campiona i colori dominanti dei bordi e rimuove soltanto le aree compatibili collegate al bordo. È adatto anche a checkerboard chiari incorporati nei pixel.

Un dettaglio bianco racchiuso nel soggetto non viene eliminato come accadrebbe con una chiave colore globale.

### `auto_white`

Rimuove bianchi e quasi-bianchi collegati al bordo usando soglia di luminosità e tolleranza cromatica.

### `preserve_alpha`

Non estrae lo sfondo. È utile quando il sorgente possiede già un alpha corretto.

Quando **Preserva alpha già presente** è attivo, i file già trasparenti conservano il proprio alpha dopo il ridimensionamento BassAura.

## Parametri Token

- interpolazione fissa: BassAura / GEGL LoHalo;
- dimensione output: 256×256;
- percorso del motore GEGL;
- timeout GEGL;
- modalità sfondo;
- soglia bianco;
- tolleranza neutra;
- distanza colore dal bordo;
- feather;
- decontaminazione;
- preservazione alpha esistente;
- obbligo di produrre almeno un pixel con alpha 0.

## Preflight Token

Prima della conversione vengono verificati:

- disponibilità reale del sampler LoHalo;
- leggibilità di ogni file;
- dimensioni e formato;
- trasparenza esistente;
- colore di fondo stimato;
- confidenza della stima;
- sfondi ambigui;
- duplicati SHA-256;
- collisioni;
- percorso output.

Le classificazioni possibili sono:

- `already_transparent`;
- `bright_neutral`;
- `uniform_border`;
- `ambiguous`.

Un caso ambiguo viene segnalato e resta verificabile nell'anteprima.

## Anteprima

La scheda **Anteprima Token** usa la stessa pipeline della conversione finale e mostra:

- sorgente;
- risultato su checkerboard;
- dimensioni;
- percentuale alpha 0;
- motore `GEGL LoHalo` e versione rilevata;
- modalità sfondo;
- warning.

Il ridimensionamento delle sole miniature dell'interfaccia può usare Pillow; i pixel del token finale e della sua anteprima Token provengono invece dalla pipeline GEGL LoHalo.

## Rapporti

Preflight e conversione sono esportabili in JSON e CSV UTF-8.

Il rapporto di conversione registra anche:

- `token_preset = BassAura`;
- `token_resize_engine = GEGL LoHalo`;
- percorso del binario GEGL;
- versione GEGL;
- modalità sfondo effettiva;
- dimensioni input/output;
- pixel alpha 0;
- percentuale trasparente;
- pixel semi-trasparenti;
- warning.

Questo permette di distinguere un output BassAura reale da qualsiasi conversione effettuata con un altro motore.

## Sicurezza dei file

- nessun sorgente viene modificato;
- SHA-256 e dimensione vengono ricontrollati dopo il preflight;
- una destinazione comparsa dopo il preflight blocca la conversione;
- due sorgenti non condividono lo stesso output;
- gli output sono prodotti in file temporanei univoci;
- il file viene pubblicato con `os.replace` soltanto dopo la verifica;
- collisioni: `version`, `skip`, `overwrite`.

## Avvio su Windows 11

Richiede Python 3.11 o superiore.

1. Installare GIMP, oppure rendere disponibile un eseguibile GEGL compatibile.
2. Estrarre lo ZIP.
3. Avviare:

```text
run_windows.bat
```

Al primo avvio viene creata la `.venv` e installato Pillow.

## Flusso consigliato

1. Selezionare **Token BassAura 256×256**.
2. Aprire **Token R3**.
3. Premere **Rileva e testa**.
4. Aggiungere file o cartelle.
5. Selezionare la destinazione.
6. Premere **1. Analizza**.
7. Controllare classificazione e anteprima.
8. Premere **2. Conferma e converti**.
9. Esportare il rapporto CSV o JSON.

## Test

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

I test automatici usano un eseguibile GEGL simulato che rifiuta qualunque comando privo di `sampler=lohalo`. La validazione definitiva della resa deve essere eseguita dall'utente con GEGL reale incluso in GIMP.

## Motore BassAura / GEGL

La modalità Token è deliberatamente **strict**:

- se GEGL non è disponibile, il preflight Token viene bloccato;
- non esiste un fallback silenzioso a bicubica, Lanczos o NoHalo;
- il pulsante **Rileva e testa** esegue una vera mini-conversione LoHalo prima del batch;
- percorso, versione e motore usato vengono registrati nei rapporti.

La conversione standard R2 continua a funzionare anche senza GEGL.

## Limiti R3

- GIMP/GEGL è richiesto per BassAura;
- nessuna segmentazione AI;
- nessun pennello di correzione matte;
- nessun riconoscimento semantico del soggetto;
- nessun ritaglio automatico della figura;
- nessuno spritesheet;
- sfondi complessi o simili al soggetto possono richiedere un sorgente già scontornato;
- la verifica visiva resta obbligatoria.

## Origine e licenza

Il progetto nasce dall'analisi di `webp-converter 4.1.0` di JacksGong, distribuito con licenza Apache 2.0. Rubra Image Forge è una riscrittura modulare. Le attribuzioni sono conservate in `THIRD_PARTY_NOTICES.md`.
