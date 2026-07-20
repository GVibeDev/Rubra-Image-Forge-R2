# Rubra Image Forge

**R2 — Conversion Engine · versione 0.2.0**

Utility desktop Python/Tkinter per analizzare e convertire in massa gli asset grafici in WebP senza modificare gli originali.

R2 conserva il preflight introdotto in R1 e aggiunge il motore di conversione reale, la conferma esplicita del piano, il controllo di integrità e il rapporto effettivo di compressione.

## Funzioni principali

### Preflight prima della conversione

- selezione di una o più cartelle sorgente;
- scansione ricorsiva di cartelle e sottocartelle;
- esclusione automatica della cartella output quando si trova dentro una sorgente;
- estensioni configurabili e case-insensitive;
- filtri per testo, glob ed espressione regolare;
- lettura di dimensioni, modalità colore e trasparenza reale;
- hash SHA-256 dei sorgenti;
- rilevamento duplicati identici anche con nomi differenti;
- conservazione opzionale della struttura delle sottocartelle;
- collisioni gestite con `version`, `skip` oppure `overwrite`;
- versionamento deterministico `nome__v2.webp`, `nome__v3.webp`;
- blocco della conversione quando sono presenti immagini corrotte o illeggibili;
- esportazione del preflight in JSON e CSV UTF-8.

### Conversione WebP

- backend integrato **Pillow**;
- backend opzionale **cwebp**, selezionabile manualmente o tramite modalità `auto`;
- qualità regolabile da 1 a 100;
- modalità lossy o lossless;
- qualità alpha regolabile da 0 a 100;
- metodo di compressione da 0 a 6;
- rimozione o conservazione di EXIF, ICC e XMP quando supportati;
- conversione parallela da 1 a 16 worker;
- conversione di tutti i duplicati oppure soltanto del primo file di ogni gruppo;
- possibilità di scartare il WebP quando risulta più grande dell'originale;
- conservazione opzionale della data e ora del sorgente;
- verifica SHA-256 immediatamente prima della conversione;
- verifica del file WebP prodotto, delle dimensioni e del canale alpha;
- annullamento controllato;
- rapporto finale con peso iniziale, peso finale, byte risparmiati e percentuale;
- esportazione del rapporto di conversione in JSON e CSV UTF-8.

## Sicurezza dei file

Rubra Image Forge non modifica mai i sorgenti.

Ogni output viene prima prodotto con un nome temporaneo univoco **nella stessa cartella di destinazione**. Solo dopo la verifica viene pubblicato con `os.replace`, così la sostituzione è atomica quando il filesystem lo consente.

R2 protegge inoltre da un preflight diventato obsoleto:

- se il sorgente cambia dopo l'analisi, la conversione viene rifiutata;
- se una destinazione prevista come libera compare dopo l'analisi, non viene sovrascritta;
- due sorgenti differenti non vengono mai indirizzate allo stesso file, neppure con politica `overwrite`.

## Avvio su Windows 11

Richiede Python 3.11 o superiore.

Fare doppio clic su:

```text
run_windows.bat
```

Al primo avvio lo script crea `.venv`, installa Pillow e apre l'interfaccia.

Avvio manuale:

```bat
py -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

## Avvio su Linux

```bash
chmod +x run_linux.sh
./run_linux.sh
```

## Flusso consigliato

1. Aggiungere una o più cartelle sorgente.
2. Scegliere la cartella output.
3. Configurare filtri e gestione collisioni.
4. Premere **Analizza**.
5. Controllare file, duplicati, collisioni e avvisi.
6. Configurare qualità e backend nella scheda **WebP**.
7. Premere **Conferma e converti**.
8. Leggere o esportare il rapporto finale.

## Backend cwebp

Il binario `cwebp` non è incluso nel pacchetto. Può essere installato separatamente e poi:

- lasciato nel `PATH` di sistema;
- oppure indicato nel campo **Percorso cwebp**.

Modalità backend:

- `pillow`: usa sempre il backend integrato;
- `cwebp`: richiede obbligatoriamente un eseguibile valido;
- `auto`: preferisce cwebp quando disponibile e ripiega su Pillow per il singolo file in caso di errore del backend.

## Significato di alcune opzioni

- **Mantieni WebP anche se più grande**: utile quando il gioco richiede uniformità di formato. Se disattivata, il file temporaneo viene eliminato e la destinazione non viene creata.
- **Duplicati: all**: conserva tutti i percorsi e converte ogni file, scelta più sicura per manifest e asset di gioco.
- **Duplicati: first**: converte soltanto il primo file di ciascun gruppo SHA-256.
- **Metadati: strip**: riduce informazioni non necessarie e tutela meglio la privacy.
- **Metadati: preserve**: tenta di conservare EXIF, ICC e XMP supportati dal formato e dal backend.

## Test

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

## Limiti R2

- non converte animazioni GIF o WebP animate;
- non ridimensiona né ritaglia le immagini;
- non sostituisce gli originali;
- non include ancora preset Arena Rubra o packaging EXE autonomo;
- la verifica visiva finale degli asset resta necessaria, soprattutto con compressione lossy.

## Origine e licenza

Il progetto nasce a partire dall'analisi di `webp-converter 4.1.0` di JacksGong, distribuito con licenza Apache 2.0. Rubra Image Forge è una riscrittura modulare. Le attribuzioni sono conservate in `THIRD_PARTY_NOTICES.md` e `licenses/Apache-2.0-upstream.txt`.
