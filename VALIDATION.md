# Validazione R2

Data: 20 luglio 2026

## Test automatici

Comando:

```bash
python -m pytest -q
```

Esito: **16 test superati**.

Copertura verificata:

- estensioni case-insensitive;
- filtri inclusivi, esclusivi, glob e rifiuto regex non valide;
- rilevamento alpha reale, duplicati SHA-256 e immagini corrotte;
- esclusione della cartella output interna alla sorgente;
- rifiuto di cartelle sorgente sovrapposte;
- collisioni appiattite e versionamento `__vN`;
- separazione destinazioni per sorgenti differenti;
- sicurezza della politica overwrite nelle collisioni batch;
- conversione Pillow di immagini RGB e RGBA;
- conservazione di dimensioni e trasparenza;
- politica duplicati `first`;
- rifiuto dei sorgenti cambiati dopo il preflight;
- rifiuto di destinazioni comparse dopo il preflight;
- eliminazione di output più grandi quando richiesto;
- annullamento prima dell'avvio dei job;
- errore esplicito quando cwebp è richiesto ma assente;
- rifiuto assoluto quando la destinazione coincide con il sorgente.

## Smoke test UI

La finestra Tkinter R2 è stata costruita e avviata in ambiente virtual display (`xvfb`) senza eccezioni.

## Conversione reale di riferimento

Il motore Pillow è stato eseguito sulle sei immagini PNG presenti nella cartella `arts/` del repository upstream `webp-converter-4.1.0`.

Esito effettivo:

- file analizzati: 6;
- errori preflight: 0;
- file convertiti: 6;
- errori conversione: 0;
- peso sorgenti: 210.284 byte;
- peso output: 423.860 byte;
- variazione: +213.576 byte (`-101,57%` di risparmio).

Il caso di prova dimostra anche che WebP non è sempre più piccolo di PNG: con l'opzione **Mantieni WebP anche se più grande** disattivata, R2 elimina il temporaneo e non pubblica l'output. Dimensioni e integrità dei sei WebP sono state verificate; i rapporti JSON e CSV sono stati esportati correttamente e nessun sorgente è stato modificato.

## Limiti della validazione

- non è stato eseguito un test manuale interattivo su Windows 11;
- il backend cwebp non era installato nell'ambiente di validazione, quindi è stata verificata la gestione della sua assenza ma non una codifica reale tramite quel binario;
- la qualità visiva lossy va valutata sugli asset reali di Arena Rubra.
