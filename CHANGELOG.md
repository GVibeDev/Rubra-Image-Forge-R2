# Changelog

## 0.2.0 — R2 Conversion Engine

- motore di conversione WebP reale;
- backend Pillow integrato;
- backend cwebp opzionale e modalità auto con fallback;
- qualità 1–100, lossy/lossless, alpha 0–100 e metodo 0–6;
- politiche metadati strip/preserve;
- conversione parallela configurabile;
- file temporanei univoci e pubblicazione atomica;
- verifica SHA-256 dei sorgenti dopo il preflight;
- protezione contro destinazioni comparse dopo il preflight;
- verifica integrità WebP, dimensioni e trasparenza;
- gestione duplicati `all`/`first`;
- possibilità di scartare output più grandi del sorgente;
- conservazione opzionale dei timestamp;
- conferma esplicita prima della conversione;
- progresso e annullamento controllato;
- rapporto finale di compressione JSON/CSV;
- nuova scheda UI per risultati di conversione;
- correzione di sicurezza: `overwrite` non assegna mai due sorgenti della stessa collisione allo stesso output;
- suite ampliata a 16 test automatici.

## 0.1.0 — R1 Preflight Foundation

- nuova UI desktop Tkinter;
- sorgenti multiple e scansione ricorsiva;
- filtri estensione/testo/glob/regex;
- ispezione immagini con Pillow;
- hash SHA-256 e gruppi duplicati;
- piano destinazioni WebP con struttura preservata;
- rilevazione collisioni e versionamento deterministico;
- report JSON/CSV;
- blocco esplicito in presenza di file illeggibili;
- test automatici per filtri, scanner e planner.
