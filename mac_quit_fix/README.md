# Warcraft III 1.31.1.12173 Mac — Fix du blocage sur "Quitter"

## Symptôme
Sous macOS récent (Apple Silicon / Rosetta 2), cliquer sur **Quitter** dans Warcraft III `1.31.1.12173` fige le jeu indéfiniment (roue multicolore, ~13-15 % CPU = 1 cœur à 100 %).

## Cause racine
L'exécutable principal `Contents/MacOS/Warcraft III` n'est **pas** en cause.  
Le blocage se produit dans la bibliothèque dynamique compagnon `Contents/Frameworks/libClientSdk.dylib` (SDK télémétrie / client PTR 2019), dans le destructeur `0x2c3aa0` :

```asm
2c3af0: 48 8b 7b 20       mov  rdi, qword ptr [rbx + 0x20]
2c3af4: be 02 00 00 00    mov  esi, 0x2                     ; UV_RUN_NOWAIT
2c3af9: e8 a2 7e 77 00    call _uv_run
2c3afe: e8 bd 69 00 00    call 0x2ca4c0
2c3b03: 48 8b 7b 20       mov  rdi, qword ptr [rbx + 0x20]
2c3b07: e8 e4 bb 78 00    call _uv_loop_close
2c3b0c: 85 c0             test eax, eax
2c3b0e: 75 e0             jne  0x2c3af0                     ; boucle infinie si UV_EBUSY (-16)
```

`_uv_loop_close` renvoie systématiquement `UV_EBUSY` (`-16`), ce qui fait boucler `75 e0` à l'infini.

## Correctif appliqué (1 octet)
- **Fichier modifié** : `/Applications/Warcraft III/x86_64/Warcraft III.app/Contents/Frameworks/libClientSdk.dylib`
- **Exécutable principal** : `Contents/MacOS/Warcraft III` (**intact / non modifié**)
- **Offset fichier / VM** : `0x2c3b0f` (`0x2c3b0e` : `75 e0` → `75 42`, soit `jne 0x2c3b52` vers l'épilogue `pop rbx; pop r14; pop rbp; ret`)
- **Signature** : `codesign -f -s - libClientSdk.dylib`

## Fichiers dans ce dossier
- `libClientSdk.dylib.orig` — sauvegarde originale signée Blizzard (`SHA-256: fe8405f72e1c8fecf7767ddf6bf10b09aee24345b855693ca9bb192ae7d4fd63`)
- `patch_libclientsdk.py` — script reproductible pour réappliquer le patch d'1 octet sur une installation neuve
