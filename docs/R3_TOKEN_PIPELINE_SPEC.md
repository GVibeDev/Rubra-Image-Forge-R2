# R3a Token Pipeline — Specifica tecnica

## Contratto input/output

Input:

- PNG;
- JPG/JPEG;
- WebP;
- altri formati leggibili dalla modalità standard.

Output Token:

- WebP;
- `256×256`;
- alpha reale;
- nome base conservato;
- sorgente invariato.

## Resize engine policy

Campo:

```text
resize_backend
```

Valori:

- `auto`;
- `gegl`;
- `lanczos`.

### Auto

Tenta `bassaura_resize()`. In caso di `GeglBackendError`, richiama `_lanczos_resize()` e conserva la diagnostica nel warning.

### GEGL

Ogni errore del backend viene trasformato in `TokenPipelineError` e blocca preflight o conversione.

### Lanczos

Non esegue probe né ricerca di GEGL.

## Aspect fit

Per entrambi i motori:

```text
scale = min(output_size / width, output_size / height)
```

L'immagine viene ridimensionata mantenendo il rapporto e centrata su canvas trasparente.

## Sicurezza

- niente sovrascritture non pianificate;
- hash sorgente verificabile;
- temp file unico;
- sostituzione atomica;
- controllo WebP;
- controllo dimensioni;
- controllo alpha;
- nessun fallback nascosto;
- motore effettivo registrato per ogni file.
