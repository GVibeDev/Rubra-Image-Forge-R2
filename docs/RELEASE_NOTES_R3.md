# Release Notes — R3 Token Pipeline Foundation

R3 aggiunge a Rubra Image Forge un flusso operativo dedicato ai token di Arena Rubra.

La funzione parte da immagini grandi, compresi asset con checkerboard chiaro incorporato, produce un canvas 256×256, ricostruisce un canale alpha reale e salva il risultato in WebP.

La release non usa strumenti AI e non inventa parti mancanti dell'immagine. L'estrazione è prudenziale, ispezionabile e regolabile. I casi ambigui vengono dichiarati nel preflight invece di essere corretti in modo invisibile.

R2 resta disponibile nella stessa applicazione come modalità Conversione standard.
