# Release Notes — R3a Portable GEGL & Lanczos Fallback

La candidata R3 richiedeva GEGL anche per aprire il preflight Token. L'archivio GEGL disponibile era però una distribuzione sorgente, non un programma Windows pronto.

R3a risolve il blocco in due modi:

- riconosce un futuro runtime GEGL portatile completo collocato accanto all'app;
- permette di usare immediatamente Pillow Lanczos come fallback dichiarato.

La rimozione dello sfondo, il canale alpha, il WebP, il batch, la preview e i report sono quindi testabili senza compilare GEGL.

La modalità rigorosa resta disponibile per la futura validazione LoHalo.
