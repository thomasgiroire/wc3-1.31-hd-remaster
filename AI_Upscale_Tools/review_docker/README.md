# WC3 Texture Review Web App — Docker sur Synology NAS

## Installation (Container Manager)
1. Dans **Container Manager** → **Projet** → **Créer** :
   - **Nom** : `wc3-review`
   - **Chemin** : `/Dev/WC3_Work/AI_Upscale_Tools/review_docker`
   - Choisis **Utiliser un fichier docker-compose.yml existant**.
2. Clique sur **Suivant** → **Terminé** pour builder et démarrer.
3. Accède à l'interface depuis **Windows** ou **Mac M1** :
   - `http://192.168.6.11:8787/` (ou `http://NAS-Synology:8787/`)

## Avantages
- Lit et écrit directement dans `/volume1/Dev/WC3_Work/AI_Upscale_Tools/review/` (`pairs/` et `feedback.json`).
- Plus besoin de `Start-Review.ps1` ni de `Watch-NAS.ps1` !
