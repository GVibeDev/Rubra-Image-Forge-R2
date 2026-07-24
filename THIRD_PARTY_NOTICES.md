# Third-party notices

Rubra Image Forge usa librerie o programmi installati separatamente e non ne incorpora i sorgenti nel pacchetto.

## GEGL

La modalità Token invoca l'eseguibile GEGL come processo esterno per il ridimensionamento con sampler LoHalo, corrispondente all'interpolazione BassAura richiesta.

GEGL non è incluso nello ZIP. Si applica la licenza del progetto GEGL distribuito dall'utente, normalmente LGPL-3.0-or-later per la libreria e i termini applicabili ai componenti installati.

## GIMP

GIMP può fornire l'eseguibile GEGL usato dall'app. GIMP non è incluso nello ZIP e mantiene la propria licenza GPL.

## Pillow

Pillow è usata per:

- lettura e ispezione delle immagini;
- gestione RGBA e alpha;
- estrazione dello sfondo;
- decontaminazione dei bordi;
- scrittura e verifica WebP;
- anteprime Tkinter.

**Pillow non viene usata per il ridimensionamento del token BassAura.**

Pillow è distribuita secondo la licenza HPND.

## Python / Tkinter

Usati per runtime, filesystem e interfaccia desktop. Si applica la Python Software Foundation License.

## cwebp opzionale

La modalità standard può usare `cwebp` installato separatamente. Il binario non è incluso. Si applicano le licenze del progetto WebP distribuito dall'utente.

## Origine storica

Il progetto deriva dall'analisi di `webp-converter 4.1.0` di JacksGong. L'attribuzione Apache 2.0 è conservata in:

```text
licenses/Apache-2.0-upstream.txt
```
