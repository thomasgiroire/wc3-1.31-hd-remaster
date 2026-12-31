# WC3 Texture & 3D Review Web App — Docker sur Synology NAS

## Installation (Container Manager)
1. Dans **Container Manager** → **Projet** → **Créer** :
   - **Nom** : `wc3-review`
   - **Chemin** : `/Dev/WC3_Work/AI_Upscale_Tools/review_docker`
   - Choisis **Utiliser un fichier docker-compose.yml existant**.
2. Clique sur **Suivant** → **Terminé** pour builder et démarrer.
3. Accède à l'interface depuis **Windows** ou **Mac M1** :
   - `http://192.168.6.11:8787/` (ou `http://NAS-Synology:8787/`)

## Mise à jour (après ajout de l'explorateur 3D NAS)
Dans **Container Manager** → **Projet** → `wc3-review` → **Action** → **Construire** (rebuild/restart) pour activer les montages en lecture seule (`:ro`) :
- `HD_Mods/Custom_3D_HybridV2` → `/app/nas_mdx_hd:ro` (2 481 modèles `.mdx` HD)
- `AI_Upscale_Tools/mdx_batch` → `/app/nas_mdx_batch:ro` (`orig_mdx/` détecté à chaud dès sa copie depuis Windows)
- `AI_Upscale_Tools/upscaled_hybrid_v3_relief` → `/app/nas_tex_v3:ro` (textures HD V3 Relief)
- `AI_Upscale_Tools/upscaled_hybrid_v2` → `/app/nas_tex_v2:ro` (textures HD V2)

## Avantages
- Lit et écrit directement dans `/volume1/Dev/WC3_Work/AI_Upscale_Tools/review/` (`pairs/` et `feedback.json`).
- Permet d'explorer et charger à la volée n'importe quel modèle `.mdx` de la collection NAS dans `models3d.html`.
- Plus besoin de `Start-Review.ps1` ni de `Watch-NAS.ps1` !
