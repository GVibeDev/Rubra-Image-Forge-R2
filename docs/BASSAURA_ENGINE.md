# Motore BassAura

## Identità

Nel progetto, il nome utente **BassAura** corrisponde al sampler **LoHalo** di GIMP/GEGL.

La pipeline invoca GEGL con una catena equivalente a:

```text
gegl input.png -o resized.png -- scale-size x=256 y=256 sampler=lohalo
```

Per immagini non quadrate, `x` e `y` vengono calcolati mantenendo il rapporto d'aspetto; il risultato viene poi centrato su un canvas 256×256 senza ulteriori interpolazioni.

## Perché un processo esterno

Pillow non offre il sampler GEGL LoHalo. Usare Lanczos o bicubica e chiamarli BassAura produrrebbe un risultato diverso e un rapporto falso.

R3 usa quindi l'implementazione GEGL reale distribuita normalmente con GIMP.

## Determinismo

L'ambiente del processo viene configurato con:

```text
GEGL_QUALITY=best
GEGL_THREADS=1
GEGL_USE_OPENCL=no
LC_ALL=C
```

Questo privilegia ripetibilità e accuratezza rispetto alla massima velocità.

## Probe

Prima del preflight, l'app:

1. individua l'eseguibile;
2. legge la versione quando disponibile;
3. crea un PNG temporaneo 8×8;
4. esegue un ridimensionamento 4×4 con `sampler=lohalo`;
5. riapre il PNG e ne verifica le dimensioni.

Un semplice file esistente non è sufficiente per dichiarare BassAura disponibile.

## Nessun fallback

Se il probe fallisce, la modalità Token si interrompe. La conversione standard continua a essere disponibile.

## Riferimenti tecnici

- GIMP documenta LoHalo e NoHalo come interpolazioni differenti.
- GEGL espone il sampler nell'operazione `gegl:scale-size`.
- La sintassi delle catene GEGL supporta proprietà nella forma `sampler=lohalo`.
