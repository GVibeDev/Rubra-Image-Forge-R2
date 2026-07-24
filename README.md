# Rubra Image Forge

**R3a — Portable GEGL & Lanczos Fallback · versione 0.3.1**

Rubra Image Forge è un'app desktop locale per conversione WebP e preparazione di token di gioco.

R3a mantiene integralmente la conversione standard R2 e la pipeline Token R3, ma rimuove il blocco operativo che impediva di provarla senza un'installazione GEGL funzionante.

## Pipeline Token

Per ogni immagine:

1. ridimensionamento proporzionale su canvas `256×256`;
2. rimozione dello sfondo collegato ai bordi oppure del bianco;
3. feather e decontaminazione dei pixel di bordo;
4. scrittura WebP con alpha reale;
5. verifica di formato, dimensioni e trasparenza.

I file sorgenti non vengono modificati.

## Motori di ridimensionamento

Nella scheda **Token R3a** sono disponibili tre modalità.

### `auto` — consigliata

1. cerca un runtime GEGL compilato:
   - nel percorso scelto dall'utente;
   - nella variabile `RUBRA_GEGL_PATH`;
   - dentro `runtime/gegl/` accanto all'app;
   - nel `PATH`;
   - nelle installazioni GIMP comuni;
2. esegue un vero probe con `sampler=lohalo`;
3. usa GEGL LoHalo quando il probe riesce;
4. usa Pillow Lanczos quando GEGL manca o non è avviabile.

Il fallback non è silenzioso: anteprima, report CSV/JSON e risultati indicano sempre il motore realmente usato.

### `gegl` — rigorosa

Richiede un runtime GEGL completo e funzionante. Il preflight viene bloccato se il probe LoHalo non riesce.

### `lanczos` — immediata

Usa direttamente Pillow Lanczos senza cercare GEGL. Questa modalità permette di testare subito resize, alpha, pulizia sfondo, WebP, batch e report.

Lanczos non viene chiamato BassAura: i report lo registrano come `Pillow Lanczos` e il preset come `Lanczos fallback`.

## Il file GEGL allegato

`gegl-0.4.70.tar.xz` è una distribuzione di **codice sorgente**. Non contiene un `gegl.exe` Windows pronto all'uso.

Il sorgente dichiara una build tramite Meson e Ninja e, su Windows, richiede un ambiente MSYS2/MINGW con dipendenze come babl, GLib, json-glib, libjpeg e libpng. Non è ragionevole compilare tutto automaticamente al primo avvio dell'app.

Per questo R3a segue due percorsi distinti:

- test immediato con Lanczos;
- integrazione futura di un runtime GEGL Windows già compilato e completo.

## Runtime GEGL portatile

Per distribuirlo insieme all'app, copiare l'intero runtime compilato in:

```text
runtime/
└── gegl/
    ├── bin/
    │   ├── gegl.exe
    │   ├── DLL richieste
    │   └── ...
    ├── lib/
    │   ├── gegl-0.4/
    │   │   └── moduli operations
    │   ├── babl-0.1/
    │   └── ...
    └── share/
        └── ...
```

Copiare soltanto `gegl.exe` non basta. GEGL usa DLL, babl e moduli operations caricati a runtime.

L'app rileva automaticamente:

```text
runtime/gegl/bin/gegl.exe
runtime/gegl/bin/gegl-0.4.exe
vendor/gegl/bin/gegl.exe
tools/gegl/bin/gegl.exe
```

Il percorso manuale può indicare sia l'eseguibile sia la cartella principale del runtime.

## Modalità sfondo

- `auto_border`: stima lo sfondo dai bordi e rimuove soltanto le aree collegate all'esterno;
- `auto_white`: rimuove bianco e quasi-bianco collegati al bordo;
- `preserve_alpha`: conserva il canale alpha già presente senza scontornare un'immagine opaca.

## Report

Il preflight e la conversione registrano:

- motore richiesto;
- motore effettivamente usato;
- percorso e versione GEGL, quando presenti;
- dimensioni input e output;
- preset effettivo;
- modalità sfondo;
- pixel trasparenti e semitrasparenti;
- percentuale alpha 0;
- warning del fallback;
- hash dei file;
- percorso di output.

## Avvio su Windows

Estrarre lo ZIP e avviare:

```text
run_windows.bat
```

Per provare subito la funzione:

1. selezionare **Token 256×256**;
2. aprire la scheda **Token R3a**;
3. lasciare `Motore resize = auto` oppure scegliere `lanczos`;
4. aggiungere file o cartelle;
5. eseguire **Analizza**;
6. controllare l'anteprima;
7. confermare la conversione.

## Stato

R2 v0.2.0 resta la baseline validata.

R3a v0.3.1 è pronta per il test utente e sostituisce la precedente candidata R3 v0.3.0.
