# Validazione R3

Stato: **PRONTA PER TEST UTENTE — NON ANCORA VALIDATA**

Baseline precedente: **Rubra Image Forge R2 v0.2.0 VALIDATA**.

## Definizione di BassAura usata dalla build

BassAura è l'interpolazione **GIMP/GEGL LoHalo**.

La build deve invocare esplicitamente:

```text
scale-size ... sampler=lohalo
```

Sono condizioni bloccanti:

- uso di Lanczos, bicubica o NoHalo al posto di LoHalo;
- fallback automatico a Pillow;
- etichetta BassAura senza tracciamento del backend;
- applicazione automatica di sharpen o micro-contrasto presentata come parte di BassAura.

## Controlli automatici

Comando:

```bash
python -m pytest -q
```

Esito della build: **25 test superati**.

Copertura:

- regressione completa R1/R2;
- individuazione e probe operativo dell'eseguibile GEGL;
- contratto CLI obbligatorio con `sampler=lohalo`;
- rifiuto di un motore che non supporta LoHalo;
- mantenimento del rapporto d'aspetto;
- centratura senza secondo ridimensionamento;
- input file singolo e cartelle;
- rifiuto di sorgenti sovrapposte;
- checkerboard chiaro trasformato in alpha reale;
- conservazione di dettagli bianchi racchiusi nel soggetto;
- classificazione preflight;
- rimozione di un bordo uniforme colorato;
- preservazione alpha esistente;
- conversione WebP 256×256;
- verifica alpha minimo 0;
- tracciamento motore/versione/percorso;
- duplicati e collisioni;
- verifica SHA-256;
- blocco di sorgenti modificate;
- pubblicazione atomica;
- conversione standard R2 senza regressioni.

## Limite del test automatico

L'ambiente di build non contiene GIMP/GEGL. I test usano un eseguibile controllato che verifica la sintassi e rifiuta ogni sampler diverso da `lohalo`; non possono certificare l'identità pixel-per-pixel con una specifica installazione GIMP.

La resa BassAura reale deve quindi essere validata su Windows con GEGL incluso in GIMP.

## Test utente richiesti

Prima della conversione, premere **Rileva e testa** nella scheda Token e verificare che il rapporto indichi `GEGL LoHalo`.

1. installare o individuare GIMP/GEGL;
2. premere **Rileva e testa** e verificare “BassAura verificata”;
3. elaborare la PNG Arena Rubra 1254×1254 allegata;
4. verificare output WebP 256×256;
5. verificare alpha 0 reale;
6. confrontare il ridimensionamento con GIMP impostato manualmente su BassAura/LoHalo;
7. controllare bordi su fondi chiaro e scuro;
8. provare una cartella batch;
9. provare un sorgente già trasparente;
10. esportare il CSV di conversione e verificare:

```text
token_preset = BassAura
token_resize_engine = GEGL LoHalo
backend_used = gegl-lohalo + pillow-webp
```

## Condizioni bloccanti

R3 non deve essere validata quando:

- GEGL non supera il probe LoHalo;
- il rapporto non indica il motore reale;
- lo sfondo resta opaco senza warning;
- parti significative del soggetto vengono cancellate;
- l'output non è 256×256 WebP;
- non esistono pixel alpha 0 quando richiesti;
- un sorgente viene modificato;
- due sorgenti condividono lo stesso output;
- anteprima e conversione finale differiscono con gli stessi parametri.
