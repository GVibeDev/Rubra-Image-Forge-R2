# Changelog

## 0.3.0 — R3 Token Pipeline Foundation

- mantiene integralmente preflight e conversion engine R2;
- aggiunge selezione fra conversione standard e modalità Token;
- aggiunge input singoli oltre alle cartelle batch;
- implementa **BassAura come sampler GEGL LoHalo reale**;
- elimina la precedente simulazione Lanczos/contrasto/sharpen;
- nessun fallback silenzioso quando GEGL o LoHalo non sono disponibili;
- rilevamento automatico di `gegl`, `gegl.exe` e `gegl-0.4.exe`;
- ricerca nelle cartelle GIMP comuni su Windows;
- percorso GEGL configurabile da UI;
- test operativo LoHalo mediante immagine temporanea;
- elaborazione GEGL deterministica con qualità best, CPU, un thread e OpenCL disattivato;
- resize proporzionale e centratura su canvas trasparente 256×256 senza secondo resampling;
- riconoscimento di sorgenti già trasparenti;
- rimozione `auto_border`, adatta anche a checkerboard chiari incorporati;
- rimozione `auto_white`;
- modalità `preserve_alpha`;
- estrazione limitata alle aree collegate ai bordi;
- feather configurabile;
- decontaminazione dei bordi semi-trasparenti;
- obbligo opzionale di alpha 0 reale;
- preflight con stato, confidenza, colore stimato e warning;
- anteprima sorgente/risultato su checkerboard;
- output WebP 256×256 verificato;
- rapporto con motore, percorso e versione GEGL;
- supporto batch, collisioni, duplicati e scrittura atomica della R2;
- suite automatica ampliata a **25 test**.

## 0.2.0 — R2 Conversion Engine

- motore di conversione WebP reale;
- backend Pillow integrato;
- backend cwebp opzionale e modalità auto;
- conversione parallela;
- verifica SHA-256 e output;
- scrittura temporanea e pubblicazione atomica;
- rapporti JSON/CSV.

## 0.1.0 — R1 Preflight Foundation

- UI desktop Tkinter;
- sorgenti multiple e scansione ricorsiva;
- filtri;
- ispezione immagini;
- duplicati SHA-256;
- collisioni e piano output;
- rapporti JSON/CSV.
