# Changelog

## 0.3.1 — R3a Portable GEGL & Lanczos Fallback

- aggiunta scelta motore `auto`, `gegl` o `lanczos`;
- fallback Pillow Lanczos esplicito e tracciato;
- modalità Token utilizzabile senza installare GEGL;
- modalità GEGL rigorosa ancora disponibile;
- ricerca automatica di runtime portatili accanto all'app;
- il percorso GEGL può indicare un eseguibile oppure una cartella runtime;
- configurazione automatica di `PATH`, `GEGL_PATH` e `GI_TYPELIB_PATH`;
- diagnostica chiara quando sono assenti DLL, babl o operations;
- report con motore richiesto ed effettivamente usato;
- backend conversione distinto:
  - `gegl-lohalo + pillow-webp`;
  - `pillow-lanczos + pillow-webp`;
- nessuna attribuzione falsa del nome BassAura al fallback Lanczos;
- nuova documentazione per integrazione GEGL Windows;
- schema preflight aggiornato alla versione 4;
- schema conversione aggiornato alla versione 3.

## 0.3.0 — R3 Token Pipeline Foundation

- pipeline Token 256×256;
- GEGL LoHalo;
- rimozione sfondo;
- decontaminazione bordi;
- WebP con alpha;
- preview e report.

## 0.2.0 — R2 Conversion Engine

- conversione WebP massiva;
- backend Pillow/cwebp;
- preflight e rapporti;
- verifiche di sicurezza e integrità.
