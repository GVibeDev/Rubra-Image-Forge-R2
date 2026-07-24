# BassAura, LoHalo e Lanczos

## BassAura

Nel progetto, il nome utente **BassAura** indica il resize realizzato con il sampler GEGL **LoHalo**.

Quando GEGL viene effettivamente usato, i report indicano:

```text
token_preset = BassAura
token_resize_engine = GEGL LoHalo
backend_used = gegl-lohalo + pillow-webp
```

## Fallback Lanczos

Lanczos è una soluzione di alta qualità integrata tramite Pillow, ma non è LoHalo.

Quando viene usata, i report indicano:

```text
token_preset = Lanczos fallback
token_resize_engine = Pillow Lanczos
backend_used = pillow-lanczos + pillow-webp
```

Questa distinzione impedisce di attribuire a BassAura un risultato prodotto da un altro algoritmo.

## Pipeline condivisa

Dopo il resize, entrambi i motori usano la stessa pipeline:

- canvas trasparente;
- campionamento dello sfondo;
- flood fill collegato ai bordi;
- feather;
- decontaminazione;
- WebP;
- verifica alpha.

Questo rende possibile valutare la funzione completa anche prima di disporre di GEGL.
