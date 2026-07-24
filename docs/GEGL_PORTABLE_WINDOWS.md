# GEGL portatile su Windows

## Perché il file `.tar.xz` non basta

L'archivio GEGL 0.4.70 allegato è il codice sorgente ufficiale. Contiene file C, Meson, documentazione e licenze, ma non contiene un runtime Windows già compilato.

Per costruirlo, la documentazione inclusa indica:

```text
meson _build
ninja -C _build
ninja -C _build install
```

Su Windows la build richiede MSYS2/MINGW e numerose dipendenze. Le dipendenze core dichiarate comprendono almeno:

- babl;
- GLib;
- json-glib;
- libjpeg;
- libpng.

Per la conversione WebP possono servire anche i componenti WebP previsti dalla build.

## Strategia consigliata

Non compilare GEGL al primo avvio di Rubra Image Forge.

Una compilazione automatica richiederebbe:

- toolchain C;
- Meson;
- Ninja;
- pkg-config;
- dipendenze native;
- download esterni;
- gestione degli errori di compilazione;
- tempi e spazio elevati;
- obblighi di licenza e distribuzione.

La strategia R3a è:

1. usare Lanczos per testare subito l'intera pipeline;
2. preparare separatamente un runtime GEGL Windows;
3. testarlo su una macchina pulita;
4. copiarlo integralmente in `runtime/gegl/`;
5. eseguire **Rileva e testa** dall'app.

## Layout riconosciuto

```text
rubra_image_forge.../
├── app.py
├── run_windows.bat
└── runtime/
    └── gegl/
        ├── bin/
        │   ├── gegl.exe
        │   ├── libgegl-0.4-0.dll
        │   ├── libbabl-0.1-0.dll
        │   └── altre DLL
        ├── lib/
        │   ├── gegl-0.4/
        │   │   └── moduli operations
        │   ├── babl-0.1/
        │   └── girepository-1.0/
        └── share/
```

I nomi esatti dipendono dalla toolchain usata.

## Variabili impostate dall'app

Quando trova un runtime portatile, Rubra Image Forge configura per il processo GEGL:

- `PATH`;
- `GEGL_PATH`;
- `GI_TYPELIB_PATH`, quando disponibile;
- `GEGL_QUALITY=best`;
- `GEGL_THREADS=1`;
- `GEGL_USE_OPENCL=no`.

Il probe produce un PNG reale con:

```text
scale-size x=4 y=4 sampler=lohalo
```

Solo dopo questo test il motore viene considerato valido.

## Modalità operative

### Auto

Consigliata per l'uso normale.

- GEGL valido → LoHalo;
- GEGL assente o incompleto → Lanczos;
- warning registrato nel report.

### GEGL

Consigliata per la validazione comparativa.

- nessun fallback;
- errore leggibile quando manca una dipendenza.

### Lanczos

Consigliata per provare subito il workflow.

- nessun processo esterno;
- resa deterministica tramite Pillow;
- motore dichiarato chiaramente nei rapporti.
