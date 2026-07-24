RUNTIME GEGL OPZIONALE

Questa cartella non contiene GEGL.

Non copiare qui il file sorgente .tar.xz.
Non copiare soltanto gegl.exe.

Inserire un runtime Windows già compilato e completo, preferibilmente con:

runtime/gegl/bin/gegl.exe
runtime/gegl/bin/*.dll
runtime/gegl/lib/gegl-0.4/*
runtime/gegl/lib/babl-0.1/*
runtime/gegl/share/*

Dopo la copia, aprire Rubra Image Forge:
Token R3a -> Rileva e testa.

Se il probe LoHalo fallisce, usare modalità auto o lanczos e consultare
docs/GEGL_PORTABLE_WINDOWS.md.
