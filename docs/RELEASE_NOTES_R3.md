# Release Notes — R3 Token Pipeline Foundation

Questa nota descrive la candidata R3 v0.3.0, ora sostituita da **R3a v0.3.1**.

R3 introdusse:

- pipeline Token 256×256;
- GEGL LoHalo come motore BassAura;
- rimozione dello sfondo;
- alpha reale;
- WebP;
- preview e report.

Limite emerso nel test:

- il preflight richiedeva obbligatoriamente un eseguibile GEGL;
- l'archivio GEGL disponibile era codice sorgente e non un runtime Windows;
- la funzione non poteva essere provata senza compilazione o installazione esterna.

R3a conserva R3 e aggiunge runtime portatile opzionale e fallback Lanczos dichiarato.
