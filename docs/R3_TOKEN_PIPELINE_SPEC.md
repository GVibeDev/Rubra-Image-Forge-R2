# R3 Token Pipeline Foundation — Specifica tecnica

## Contratto principale

Dato un file immagine leggibile, la modalità Token deve restituire un WebP RGBA su canvas 256×256, mantenendo il nome base e senza modificare il sorgente.

## Ordine delle operazioni

1. decode e conversione RGBA;
2. resize tramite processo esterno GEGL con `scale-size` e `sampler=lohalo`;
3. centratura su canvas trasparente 256×256;
4. scelta della strategia alpha;
5. flood-fill dei candidati di sfondo a partire dal bordo;
6. alpha morbido sui soli pixel adiacenti al matte;
7. decontaminazione cromatica;
8. codifica WebP tramite Pillow;
9. verifica e pubblicazione atomica.

## Invarianti

- `output.width == 256`;
- `output.height == 256`;
- formato finale WebP;
- i dettagli chiari non collegati al bordo non devono essere rimossi dal semplice riconoscimento del bianco;
- il canale alpha originale non deve essere peggiorato quando `preserve_existing_alpha` è attivo;
- con `require_transparency` attivo, l'assenza di alpha 0 è un errore;
- preview e conversione usano la stessa funzione `process_token_image`;
- il file finale appare soltanto dopo verifica completata.

## BassAura / GEGL LoHalo

La definizione R3 è congelata:

- il motore deve essere un eseguibile GEGL rilevato o selezionato dall’utente;
- il preflight esegue un probe reale su una mini-immagine;
- il comando usa l’operazione `scale-size` con `sampler=lohalo`;
- le proporzioni vengono conservate;
- il risultato viene centrato su canvas trasparente 256×256 senza ulteriore interpolazione;
- `GEGL_QUALITY=best`, un solo thread e OpenCL disattivato rendono il processo più ripetibile;
- non esiste fallback silenzioso ad altri interpolatori;
- percorso e versione del motore sono registrati.

## Estrazione dello sfondo

### Campionamento

Il bordo viene quantizzato in una palette limitata. Vengono registrati copertura, luminosità media, neutralità e colore mediano.

### Connessione

Il matte non è un color-key globale: soltanto i pixel candidati raggiungibili dal bordo tramite flood-fill vengono eliminati.

### Alpha di confine

Un primo e un secondo anello di foreground vengono confrontati con la palette. I pixel simili allo sfondo ricevono alpha proporzionale fra distanza hard e soft.

### Decontaminazione

I colori semi-trasparenti vengono demattati rispetto al colore di sfondo stimato. I pixel totalmente trasparenti vengono normalizzati a RGBA `(0,0,0,0)`.

## Errori espliciti

- immagine illeggibile;
- configurazione fuori intervallo;
- preset sconosciuto;
- nessun alpha 0 quando richiesto;
- sorgente cambiato dopo il preflight;
- destinazione inattesa;
- output vuoto, corrotto, non WebP o di dimensione errata.
