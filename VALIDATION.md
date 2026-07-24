# Validazione R3a

Stato: **PRONTA PER TEST UTENTE — NON ANCORA VALIDATA**

Baseline validata corrente: **R2 v0.2.0**.

## Controlli automatici

**30 test superati**.

Copertura:

- regressione R1/R2/R3;
- probe GEGL LoHalo;
- resize GEGL con aspect-fit;
- rilevamento di un eseguibile dentro una cartella runtime;
- Lanczos selezionato manualmente;
- fallback automatico quando GEGL manca;
- blocco corretto in modalità GEGL rigorosa;
- preflight Token senza GEGL;
- conversione WebP 256×256 tramite Lanczos;
- conservazione e creazione di alpha reale;
- background bianco, checkerboard chiaro e bordo colorato;
- preservazione dei dettagli bianchi interni al soggetto;
- output verificato;
- hash e sorgenti invariati;
- gestione collisioni e duplicati.

## Test sugli allegati reali

Sono stati elaborati:

- PNG sorgente `1254×1254`;
- WebP token già trasparente.

Con `resize_backend=lanczos`:

- 2 file pianificati;
- 2 file convertiti;
- 0 errori;
- output WebP `256×256`;
- canale alpha con estremi `0–255`;
- motore registrato come `Pillow Lanczos`;
- backend registrato come `pillow-lanczos + pillow-webp`.

## Smoke test UI

L'interfaccia si avvia correttamente sotto display virtuale.

## Test utente richiesto

1. avvio con `Motore resize = auto` senza GEGL;
2. preflight e preview della PNG allegata;
3. conversione WebP 256×256;
4. controllo visivo su sfondo scuro e chiaro;
5. verifica del report CSV;
6. prova `preserve_alpha` sul WebP allegato;
7. eventuale prova GEGL rigorosa quando sarà disponibile un runtime Windows completo.
