# Warcraft III (1.31.1) — REX Remaster HD (Textures, Modèles 3D, FX & Compatibilité macOS)

Retour d'expérience (REX) et pipeline reproductible pour moderniser **Warcraft III 1.31.1** (Windows & macOS) : upscaling IA des textures, amélioration des modèles 3D, effets de particules, ReShade, patch VF sur installation EN, et correctif de compatibilité macOS.

> **Note légale :** Ce dépôt ne contient aucun fichier propriétaire Blizzard, aucune archive d'installation, ni aucune clé CD. Vous devez posséder une copie légitime de Warcraft III (1.31.1). Tous les chemins sont relatifs au dossier du projet (`./`).

---

## 1. Résultat final

- **Textures HD (`5 558` textures)** : Upscaling `4x` avec préservation du canal alpha / *team-color*, reconverties en **BLP1** avec mipmaps et compression JPEG optimisée (~85–90%).
- **Modèles 3D (`Custom_3D_HybridV2`)** : Subdivision et lissage/renforcement des maillages classiques.
- **Cinématiques HD (`Custom_HD_Movies`)** : Upscaling des 9 `.avi` originaux (crop `800×360` → **`1920×864`**, VP9 `Profile 0` / `yuv420p`) via **`4x-PBRify_UpscalerSPANV4.pth`** sur MPS, pistes audio FR séparées (`movies/audio/*.mp3`) intactes. Voir [UPSCALING_MOVIES_GUIDE.md](AI_Upscale_Tools/UPSCALING_MOVIES_GUIDE.md).
- **Effets & Rendu** : Pack de particules (`Custom_FX_Particles`) + profil `ReShade_WC3`.
- **Gestion modulaire** : Activation/désactivation à la volée dans `war3.w3mod/` via les scripts `HD_Mods/Switch-*.ps1` (Windows) et `HD_Mods/remove_wc3_mods_mac.sh` (macOS).

---

## 2. Comparaison Avant / Après (en jeu)

Comparaison directe sur une même scène en jeu entre **Warcraft III 1.31.1 Original (SD)** et le pack complet **Remaster HD** (`Custom_AI_HybridV3_Relief` + **Terrain V3** `PBRify V4 / DreamShaper Tile` + `Custom_3D_HybridV2` + `Custom_FX_Particles`).

### Vue d'ensemble

| Avant — Original SD (`1.31.1`) | Après — Remaster HD (`V3 + 3D V2 + FX`) |
| :---: | :---: |
| [![Warcraft III 1.31.1 Original SD en jeu](docs/media/ingame_before_sd.jpg)](docs/media/ingame_before_sd.jpg) | [![Warcraft III 1.31.1 Remaster HD en jeu](docs/media/ingame_after_hd.jpg)](docs/media/ingame_after_hd.jpg) |

*(Cliquez sur une capture pour l'ouvrir en pleine résolution `1600×900`.)*

### Zooms comparatifs (éléments alignés)

Chaque planche met côte à côte la même zone recalée (à gauche **Original SD**, à droite **Remaster HD**) sans double rééchantillonnage pour une comparaison fidèle.

#### Hôtel de ville & Cour (`buildings/` + `terrainart/`)
Netteté de la maçonnerie, de l'horloge, des tuiles, du bois, des pierres d'enceinte et de la forêt en arrière-plan.

![Comparaison Avant/Après zoomée sur l'Hôtel de ville et la cour](docs/media/compare_zoom_townhall.png)

#### Caserne & Forêt (`buildings/` + `doodads/`)
Détails des pierres, des bannières, des portes en bois et des troncs/feuillages (`4x-UltraSharp` sur les arbres).

![Comparaison Avant/Après zoomée sur la Caserne et les arbres](docs/media/compare_zoom_barracks.png)

#### Fermes & Terrain (`buildings/` + `terrainart/` Terrain V3)
Chaume des toits, colombages, pavés au pied des fermes, et nouveau pipeline **Terrain V3** (`4x-PBRify_UpscalerV4` → `dreamshaper-8` ControlNet Tile sur les sols organiques/herbes/falaises, `4x-PBRify_UpscalerV4` sur les pierres/dalles) offrant un rendu *hand-painted* organique sans effet plastique.

![Comparaison Avant/Après zoomée sur les Fermes et le terrain](docs/media/compare_zoom_farms_terrain.png)

#### Unités : Fantassin & Fusilier (`units/` + `Custom_3D_HybridV2`)
Lissage et finesse des textures d'armures, bouclier, visage/barbe et arme sur les maillages subdivisés (`Sharp-Aware V2`).

![Comparaison Avant/Après zoomée sur le Fantassin et le Fusilier](docs/media/compare_zoom_units.png)

#### Interface, Portrait & Icônes (`ui/`)
Bordure en pierre du HUD, portrait du *Fusilier* et icônes de dégâts/armure (`4x IllustrationJaNai_V1_DAT2_190k`).

![Comparaison Avant/Après zoomée sur l'interface et le portrait du Fusilier](docs/media/compare_zoom_ui.png)

#### Curseurs (`ui/cursor/` — `fx_humancursor`)
Netteté du gantelet métallique, des réticules de ciblage et des flèches directionnelles (`256×128 → 1024×512` via `4x-UltraSharp.pth`, canal alpha préservé).

![Comparaison Avant/Après des curseurs SD vs HD](docs/media/compare_zoom_cursor.png)

---

## 3. Web App de revue HD (tester, comparer, annoter)

Pour piloter les itérations de façon rigoureuse sans juger « à l'aveugle » en jeu, le projet inclut une application web dédiée ([`AI_Upscale_Tools/review/`](AI_Upscale_Tools/review/)) servie en local ou via Docker sur Synology NAS ([`AI_Upscale_Tools/review_docker/`](AI_Upscale_Tools/review_docker/)).

![Page d'accueil de la Web App de revue HD](docs/media/01_hub.png)

### Ce que l'outil a permis de faire

| Axe | Fonctions clés | Apport concret dans le REX |
| :--- | :--- | :--- |
| **Tester** | Chargement automatique de toutes les variantes générées (`pairs/`, modèles 3D, images clés et vidéos HD) | Enchaîner jusqu'à **13–16 variantes** sur une même texture (`footman`, `lordsdirt`, `lordsgrass`) et comparer **5 pipelines** de cinématiques (`PBRify SPAN`, `ClearReality`, `UltraSharp`, `MPS HD`, `Reforged`). |
| **Comparer** | Modes **Curseur (Split)**, **Côte à côte**, **Mosaïque**, **Zoom 100–400%**, **Plein écran**, **Mode aveugle** & **Mélange aléatoire**, fond damier/noir/gris pour vérifier l'alpha | Identifier finement les artefacts, la préservation de l'alpha, les dérives de couleur (ex. peau/barbe du *Footman*) et le compromis netteté vs effet aquarelle. |
| **Annoter & Valider** | Statuts (*En attente / Approuvée / Rejetée*), choix de la variante retenue, **approbation de combinaison « Modèle 3D + Texture »**, votes 👍/👎 par variante, pills cyan **`⚡ HD`** signalant les assets actifs en Mode HD, commentaires libres persistés dans [`feedback.json`](AI_Upscale_Tools/review/feedback.json) | Construire et re-valider la **matrice finale hybride par catégorie** à partir de décisions tracées (ex. `m1ultrasharp` pour les arbres, `m1sdusv2lite` pour les unités, `m1sdtexdat2` pour la pierre, `m1illustdat2` pour l'UI, `cavitymed` sur les reliefs). |
| **Inspecter en 3D & Vidéo** | Comparateur **WebGL MDX** en mode **Superposé (Curseur)** par défaut à caméras liées (stats sommets/triangles, géosets, modes Texturé / Argile / Normales / Fil de fer, approbation combo **Modèle 3D + Texture**, **recherche & chargement à la volée des 2 481 `.mdx` du NAS** dans l'onglet *Collection NAS*) et lecteur **Cinématiques HD** avant/après | Vérifier l'impact réel des textures HD, de la subdivision (**`Sharp-Aware V2`** / **`loop_strong`**) et des variantes expérimentales (**`×16`**, displacement & normales IA) sur n'importe quel modèle du jeu avant déploiement. |

### Captures d'écran des modules

#### 1. Benchmark multi-variantes en mode Mosaïque (`textures.html`)
Affichage simultané des **13 variantes** générées pour une même texture avec **votes 👍/👎**, **mélange aléatoire** et **mode aveugle** pour éviter les biais lors de la sélection des modèles.

![Démonstration animée du curseur avant/après sur la texture Footman](docs/media/demo_textures_slider.gif)

#### 2. Comparateur 3D MDX WebGL — Superposé & Fil de fer (`models3d.html`)
Inspection en mode **Superposé (Curseur)** avec **fil de fer actif** et **caméras liées** : affichage des métriques de maillage (`531 → 1 395 sommets`, `348 → 1 392 triangles`), filtrage des *geosets* et modes de rendu (*Texturé*, *Argile*, *Normales*, *Fil de fer*) pour valider directement le modèle retenu par défaut **`Sharp-Aware V2`** + texture *HD Hybride V2*.

![Comparateur 3D MDX animé en mode superposé avec fil de fer sur le modèle Footman](docs/media/demo_models3d_overlay_wireframe.gif)

#### 3. Comparateur des Cinématiques HD (`movies.html`)
Comparaison avant/après des **9 cinématiques** (`800×368 → 1920×864`) en mode **Lecture vidéo** ou **Images clés** (ici `humaned.avi` à la position 15%), avec bascule rapide entre *Original*, *MPS HD*, *ClearReality*, *PBRify SPAN*, *UltraSharp* et *Reforged*.

![Comparateur avant/après des cinématiques HD en mode Images clés](docs/media/05_movies_compare.png)

### Lancer la Web App

- **En local (Python 3, sans dépendance)** :
  ```bash
  REVIEW_DIR=./AI_Upscale_Tools/review PORT=8787 python3 AI_Upscale_Tools/review_docker/server.py
  ```
  Puis ouvrir `http://localhost:8787/`.
- **Via Docker / Synology NAS** : voir [AI_Upscale_Tools/review_docker/README.md](AI_Upscale_Tools/review_docker/README.md).

---

## 4. Processus itératif (REX)

1. **Extraction des assets classiques** :
   - **Étape CASC (`CascView`)** : Extraction des `5 810` fichiers `.blp` (~186 Mo) depuis le stockage CASC de **Warcraft III 1.31.1 (`war3.w3mod`)** vers `AI_Upscale_Tools/extracted_blp/`, en conservant l'arborescence (`replaceabletextures/`, `ui/`, `textures/`, `doodads/`, `units/`, `terrainart/`, `buildings/`, `sharedmodels/`, `environment/`).
   - **Décodage `.blp` → `.png`** (`AI_Upscale_Tools/extract_blp_to_png.py`) : Conversion vers `.png` (`5 558` décodés, `252` non supportés journalisés dans `_extract_errors.txt` et laissés en fallback natif).
2. **Essais, comparaison et annotation des modèles d'upscale IA** (voir `AI_Upscale_Tools/UPSCALER_SPECIALIZED_DOSSIER.md` et `AI_Upscale_Tools/review/`) :
   - *Essais initiaux* (`RealESRGAN`, `NMKD`, `SD 1.5 / SDXL Tile`) : comparés côte à côte dans l'interface de revue (`review/index.html`) et annotés dans `review/feedback.json` — jugés trop lisses ou sujets à des dérives stylistiques par rapport à la direction artistique originale.
   - *Itération 1 (`m1_batch_ultrasharp.py`)* : `4x-UltraSharp.pth` sur Apple Silicon (MPS) — retenu après revue pour sa netteté fidèle et sa rapidité (~42 min pour 5 558 textures).
   - *Itération 2 (`m1_batch_hybrid_v2.py`)* : pipeline hybride construit à partir des retours d'annotation, avec correction du canal alpha (`alpha_fixed=880`).
   - *Itération 3 (`v3_cavity_relief.py`)* : ajout de relief/cavité validé par comparaison visuelle pour accentuer les détails sans sur-contraster.
   - *Itération 4 — Terrain V3 (`m1_batch_terrain_v3.py` & `deploy_terrain_v3_blp1.py`)* : remplacement du terrain lissé par `4x-PBRify_UpscalerV4` sur les pierres/dalles (`68` textures) et `4x-PBRify_UpscalerV4` → `dreamshaper-8` ControlNet Tile (`99` sols organiques `terrainart/` & falaises `256×256` avec tuilage *cosine* sans couture et préservation du masque noir).
   - *Itération 5 — Validation comparative Bâtiments, Personnages & 3D V3 (Human-in-the-Loop)* :
     - **Bâtiments (`altarofkings`, `cathedral`)** : `PBRify v4`, relief *baked* IA (`1x-PBRify_NormalV3` + `1x-PBRify_Height`), `DreamShaper-8` Tile (`0.18`/`0.24`/blend) et `DreamShaper XL v2 Turbo` + `xinsir/controlnet-tile-sdxl-1.0` (`bfloat16` sur MPS) comparés aux gagnants actuels → **`cavitymed`** (`altarofkings`) et **`m1sdtexdat2`** (`cathedral`) confirmés optimaux.
     - **Personnages (`rifleman`, `footman`)** : relief IA sur `USv2Lite`, `DS8 Tile` (`0.15`), `SDXL Turbo` (`0.18`/`0.25`/blend) et `SDXL + cavity_soft` → **`cavitymed`** confirmé sur les deux unités (la diffusion SD8/SDXL reste équivalente ou inférieure sans gain justifiant la complexité).
     - **Modèles 3D (`rifleman`, `rifleman_portrait`, `heropaladin`)** : double subdivision `Sharp-Aware V3 (×16)`, micro-displacement IA (`1x-PBRify_Height`, `0.012R` / `0.024R`) et blend de normales IA (`1x-PBRify_NormalV3`, 35 %) → maintien validé du pack **`Custom_3D_HybridV2`** (`loop_strong + v3_relief` sur `rifleman`/`portrait`, `sharp_v2 + v3_relief` sur `heropaladin`).
     - **Conclusion REX** : la diffusion `DreamShaper-8 Tile` apporte un vrai saut qualitatif sur les **terrains organiques / falaises** (déjà déployée en Terrain V3), tandis que **`Custom_AI_HybridV3_Relief` + `Custom_3D_HybridV2`** représente déjà le meilleur compromis *hand-painted* et géométrique sur les bâtiments, unités et modèles 3D MDX v800.

   **Matrice d'upscale IA par catégorie (base V2 `m1_batch_hybrid_v2.py` + Terrain V3 + passe relief V3) :**

   | Catégorie / Dossier | Pipeline | Modèle(s) utilisé(s) |
   | :--- | :--- | :--- |
   | `units/` | `m1sdusv2lite` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4x-UltraSharpV2_Lite` |
   | `buildings/` | `m1sdusv2` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4x-UltraSharpV2` (DAT2) |
   | `terrainart/` (pierre / brique / dalle) | `m1pbrifyv4` | `4x-PBRify_UpscalerV4` |
   | `terrainart/` (sols organiques) & `replaceabletextures/*cliff*` (`≥128×128`) | `m1pbrifyv4` → `m1dreamshaper` | `4x-PBRify_UpscalerV4` → `Lykon/dreamshaper-8` + `lllyasviel/control_v11f1e_sd15_tile` |
   | `textures/` | `m1usv2lite` | `4x-UltraSharpV2_Lite` |
   | `doodads/` (arbres `*tree*`) | `m1ultrasharp` | `4x-UltraSharp.pth` |
   | `doodads/` (autres) & icônes `btn*`/`disbtn*`/`pasbtn*` | `m1sdtexdat2` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4xTextureDAT2_otf` |
   | `sharedmodels/`, `environment/` | `m1sdusv2lite` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4x-UltraSharpV2_Lite` |
   | `ui/` | `m1illustdat2` | `4x_IllustrationJaNai_V1_DAT2_190k` (+ fix alpha `0 → 255`) |
3. **Reconversion BLP1** (`AI_Upscale_Tools/batch_png_to_blp1.py` & `build_v3_blp1_pack.py`) :
   - Redimensionnement puissance de 2, génération de mipmaps et compression BLP1 pour un chargement fluide en jeu.
4. **Revue visuelle** (`AI_Upscale_Tools/review/`) :
   - Interface web locale (`index.html`, `models3d.html`) pour comparer les rendus avant/après.

---

## 5. Patch VF (`frFR`) sur une installation EN (`enUS`)

1. Partir d'une installation propre de **Warcraft III 1.31.1 (`enUS`)**.
2. Récupérer les fichiers de langue française depuis une installation/CD-ROM classique **`frFR`** (ex. version `1.27a/1.27b frFR`).
3. Utiliser **`WC3LanguagePatcher`** pour extraire les MPQ français et générer le pack de localisation `frFR` (textes, voix, campagnes).
4. Déployer le pack généré dans le dossier d'override `war3.w3mod/` de l'installation `1.31.1` (la version `1.31.1` lit prioritairement les fichiers locaux dans `war3.w3mod/`).

---

## 6. Installation & Compatibilité macOS (`1.31.1`)

1. **Installation** : Utiliser le client **Warcraft III 1.31.1 Mac** et placer les mods dans `war3.w3mod/`.
2. **Désactivation rapide des mods** : `./HD_Mods/remove_wc3_mods_mac.sh`.
3. **Correctif de fermeture (`mac_quit_fix/`)** :
   - Sur macOS (notamment Apple Silicon), le jeu se fige à la fermeture dans `libClientSdk.dylib`.
   - Appliquer le patch Python documenté dans [mac_quit_fix/README.md](mac_quit_fix/README.md) via `python3 mac_quit_fix/patch_libclientsdk.py`.

---

## 7. Scripts conservés (re-run)

- `AI_Upscale_Tools/extract_blp_to_png.py` — Extraction `.blp` → `.png`
- `AI_Upscale_Tools/m1_batch_ultrasharp.py` — Upscale `4x-UltraSharp` (MPS)
- `AI_Upscale_Tools/m1_batch_hybrid_v2.py` — Upscale `HybridV2` + fix alpha
- `AI_Upscale_Tools/v3_cavity_relief.py` & `build_v3_blp1_pack.py` — Relief V3 + pack BLP1
- `AI_Upscale_Tools/m1_batch_terrain_v3.py` & `deploy_terrain_v3_blp1.py` — Pipeline Terrain V3 multi-machine (`PBRify V4` + `DreamShaper Tile`) & publication BLP1/NAS/Mac
- `AI_Upscale_Tools/batch_png_to_blp1.py` — Conversion `.png` → `.blp` (BLP1)
- `AI_Upscale_Tools/upscale_movies.py` & [UPSCALING_MOVIES_GUIDE.md](AI_Upscale_Tools/UPSCALING_MOVIES_GUIDE.md) — Upscale des 9 cinématiques `.avi` (`PBRify SPANv4`, VP9 `Profile 0`)
- `AI_Upscale_Tools/review/` — Interface web de revue (`index.html`, `textures.html`, `models3d.html`, `movies.html`)
- `HD_Mods/Switch-*.ps1` & `HD_Mods/remove_wc3_mods_mac.sh` — Gestion des mods
- `mac_quit_fix/patch_libclientsdk.py` — Correctif de fermeture macOS

---

## 8. Reproduire sur une autre machine (pas à pas)

1. **Cloner le dépôt et préparer le jeu** :
   ```bash
   git clone https://github.com/thomasgiroire/wc3-1.31-hd-remaster.git
   cd wc3-1.31-hd-remaster
   ```
   - Installer **Warcraft III 1.31.1** (`enUS`), puis appliquer si besoin le patch `frFR` dans `war3.w3mod/`.
   - Sur **macOS**, appliquer le correctif de fermeture : `python3 mac_quit_fix/patch_libclientsdk.py`.
   - Extraire les `.blp` classiques (`CascView` depuis `war3.w3mod`) vers `AI_Upscale_Tools/extracted_blp/` (en conservant l'arborescence d'origine).

2. **Installer la stack Python & les poids IA** :
   - Créer un environnement virtuel **Python 3.9+** (`~/wc3_m1_venv` par défaut) et installer la stack validée (`torch 2.8.0` MPS/CUDA, `spandrel 0.4.1`, `diffusers 0.36.0`, `transformers 4.57.6`, `opencv-python 5.1.0`, `Pillow 11.3.0`, `numpy`, `accelerate`) :
     ```bash
     python3 -m venv ~/wc3_m1_venv
     ~/wc3_m1_venv/bin/pip install torch spandrel diffusers transformers accelerate opencv-python Pillow numpy
     ```
   - Placer les poids SR (OpenModelDB / GitHub Kim2091) dans `~/wc3_m1_venv/weights/` :
     - `4x-UltraSharp.pth`, `4x-UltraSharpV2_Lite.safetensors`, `4x-UltraSharpV2.safetensors`
     - `1x-ITF-SkinDiffDetail-Lite-v1.pth`, `4xTextureDAT2_otf.safetensors`, `4x_IllustrationJaNai_V1_DAT2_190k.pth`
     - `4x-PBRify_UpscalerV4.pth` *(Terrain V3)* et `4x-PBRify_UpscalerSPANV4.pth` *(Cinématiques HD)*
   - Les poids Diffusion (`Lykon/dreamshaper-8` et `lllyasviel/control_v11f1e_sd15_tile`) sont téléchargés automatiquement depuis HuggingFace Hub lors du premier lancement de `m1_batch_terrain_v3.py`.

3. **Extraire, upscaler, appliquer Terrain V3 et reconvertir en BLP1 (`Custom_AI_HybridV3_Relief`)** :
   ```bash
   # 1) Décodage BLP -> PNG + base hybride V2 + relief V3
   ~/wc3_m1_venv/bin/python AI_Upscale_Tools/extract_blp_to_png.py
   ~/wc3_m1_venv/bin/python AI_Upscale_Tools/m1_batch_hybrid_v2.py
   ~/wc3_m1_venv/bin/python AI_Upscale_Tools/batch_png_to_blp1.py
   ~/wc3_m1_venv/bin/python AI_Upscale_Tools/v3_cavity_relief.py
   ~/wc3_m1_venv/bin/python AI_Upscale_Tools/build_v3_blp1_pack.py

   # 2) Passe Terrain V3 (68 pierres/briques PBRifyV4 + 99 sols/falaises DreamShaper Tile)
   ~/wc3_m1_venv/bin/python AI_Upscale_Tools/m1_batch_terrain_v3.py --phase all --deploy-on-finish
   ```
   - **Exécution multi-machine (Mac MPS + PC CUDA en parallèle sur un partage réseau)** :
     - Worker principal : `python m1_batch_terrain_v3.py --phase diffusion --work-dir <NAS>/AI_Upscale_Tools/terrain_v3_work --deploy-each --deploy-on-finish`
     - Worker secondaire (ordre inverse + verrous atomiques) : `python m1_batch_terrain_v3.py --phase diffusion --work-dir <NAS>/AI_Upscale_Tools/terrain_v3_work --device cuda --reverse --deploy-each` *(ajouter `--low-vram` sur GPU 2–4 Go)*.

4. **Déployer les mods** :
   - **Windows** : `.\HD_Mods\Switch-Mode.ps1 -Mode hd` (ou `.\HD_Mods\Switch-AllMods.ps1 -Mode HDComplet`) pour activer le mode **HD Full** (ou `-Mode sd` pour revenir au mode **Normal/SD**).
   - **macOS** : `./HD_Mods/switch_mods_mac.sh hd` pour activer le mode **HD Full** (ou `./HD_Mods/switch_mods_mac.sh sd` pour revenir au mode **Normal/SD**).
