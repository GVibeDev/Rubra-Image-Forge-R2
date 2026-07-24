# Third-party notices

Rubra Image Forge non incorpora in questa build un runtime GEGL.

## Pillow

Usata per:

- lettura immagini;
- fallback Lanczos;
- compositing alpha;
- elaborazione sfondo e bordi;
- esportazione WebP.

Licenza del progetto originale: HPND.

## GEGL

Supporto opzionale tramite processo esterno.

Il sorgente GEGL 0.4.70 allegato contiene:

- file `COPYING` con GNU GPL v3;
- file `COPYING.LESSER` con GNU LGPL v3;
- progetto Meson dichiarato `GPL3+`;
- programma a riga di comando GEGL distribuito sotto GPL v3 o successiva.

Questa build non ridistribuisce il binario GEGL né le sue dipendenze. Chi inserisce e redistribuisce un runtime compilato dentro `runtime/gegl/` deve conservare le licenze applicabili e rispettare gli obblighi di distribuzione del componente e delle relative dipendenze.

Rubra Image Forge comunica con GEGL come programma esterno; il codice dell'app resta sotto la propria licenza dichiarata.
