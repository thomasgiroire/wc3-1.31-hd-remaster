# Warcraft III (1.31.1) — Remaster HD (Textures, Modèles 3D, Cinématiques & FX)

Un pipeline **open-source, modulaire et reproductible** pour moderniser **Warcraft III 1.31.1 Classic** (Windows & macOS) tout en restant fidèle à la direction artistique *hand-painted* de 2002 : **upscaling IA des textures**, **subdivision des modèles 3D**, **cinématiques HD**, **effets de particules**, **ReShade**, **patch VF** et **correctif de fermeture macOS**.

> **Note légale :** Ce dépôt ne contient aucun fichier propriétaire Blizzard, aucune archive d'installation, ni aucune clé CD. Vous devez posséder une copie légitime de Warcraft III (1.31.1). Tous les chemins sont relatifs au dossier du projet (`./`).

---

## Sommaire

1. [À propos du projet & objectif](#1-à-propos-du-projet--objectif)
2. [Comparaison Avant / Après (en jeu)](#2-comparaison-avant--après-en-jeu)
3. [Comment ça marche (Architecture & fonctionnement)](#3-comment-ça-marche-architecture--fonctionnement)
4. [Quels modèles IA utiliser (et pourquoi ?)](#4-quels-modèles-ia-utiliser-et-pourquoi-)
5. [Web App de revue HD (tester, comparer, annoter)](#5-web-app-de-revue-hd-tester-comparer-annoter)
6. [Processus itératif (REX)](#6-processus-itératif-rex)
7. [Extras : Patch VF (`frFR`), macOS & scripts conservés](#7-extras--patch-vf-frfr-macos--scripts-conservés)
8. [Reproduire sur sa propre machine (pas à pas)](#8-reproduire-sur-sa-propre-machine-pas-à-pas)

---

## 1. À propos du projet & objectif

**Warcraft III 1.31.1** est la dernière version *Classic* du jeu : légère, stable, et compatible avec la majorité des cartes personnalisées — mais ses textures d'origine (`256×256` ou `64×64`), ses maillages low-poly et ses cinématiques (`800×360`) accusent leur âge sur un écran moderne.

L'objectif de ce projet est d'obtenir un **vrai gain de netteté et de relief en jeu** sans :
- modifier les archives originales Blizzard (tout passe par des *overrides* désactivables en 1 commande) ;
- trahir l'identité visuelle *hand-painted* de Warcraft III (éviter l'effet plastique, photoréaliste ou « halluciné » par l'IA) ;
- casser le *team-color*, la transparence alpha, ou les animations des unités.

### Ce qui est modernisé

- **Textures HD (`5 558` textures)** : upscaling `4x` spécialisé par catégorie + passe relief/cavité V3 + **Terrain V3** hybride (`PBRify V4` / `DreamShaper-8 ControlNet Tile`), reconverties en **BLP1** avec mipmaps et compression JPEG optimisée (~85–90%).
- **Modèles 3D (`2 481` fichiers `.mdx` dans `Custom_3D_HybridV2`)** : subdivision et lissage intelligents (`Sharp-Aware V2` / `Loop Strong`) avec préservation intégrale du squelette et des animations.
- **Cinématiques HD (`Custom_HD_Movies`)** : les 9 `.avi` originaux upscalés en **`1920×864`** (VP9 `Profile 0` / `yuv420p`) via **`4x-PBRify_UpscalerSPANV4.pth`**, pistes audio FR séparées intactes ([UPSCALING_MOVIES_GUIDE.md](AI_Upscale_Tools/UPSCALING_MOVIES_GUIDE.md)).
- **Effets & Rendu** : pack de particules (`Custom_FX_Particles`) + profil `ReShade_WC3`.
- **Confort d'utilisation** : bascule **SD ↔ HD** à la volée, patch VF (`frFR`) sur installation `enUS`, et correctif de fermeture sous macOS Apple Silicon.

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
Chaume des toits, colombages, pavés au pied des fermes, et pipeline **Terrain V3** (`4x-PBRify_UpscalerV4` → `dreamshaper-8` ControlNet Tile sur les sols organiques/herbes/falaises, `4x-PBRify_UpscalerV4` sur les pierres/dalles) offrant un rendu *hand-painted* organique sans effet plastique.

![Comparaison Avant/Après zoomée sur les Fermes et le terrain](docs/media/compare_zoom_farms_terrain.png)

#### Unités : Fantassin & Fusilier (`units/` + `Custom_3D_HybridV2`)
Lissage et finesse des textures d'armures, bouclier, visage/barbe et arme sur les maillages subdivisés (`Sharp-Aware V2` / `Loop Strong`).

![Comparaison Avant/Après zoomée sur le Fantassin et le Fusilier](docs/media/compare_zoom_units.png)

#### Interface, Portrait & Icônes (`ui/`)
Bordure en pierre du HUD, portrait du *Fusilier* et icônes de dégâts/armure (`4x IllustrationJaNai_V1_DAT2_190k`).

![Comparaison Avant/Après zoomée sur l'interface et le portrait du Fusilier](docs/media/compare_zoom_ui.png)

#### Curseurs (`ui/cursor/` — `fx_humancursor`)
Netteté du gantelet métallique, des réticules de ciblage et des flèches directionnelles (`256×128 → 1024×512` via `4x-UltraSharp.pth`, canal alpha préservé).

![Comparaison Avant/Après des curseurs SD vs HD](docs/media/compare_zoom_cursor.png)

---

## 3. Comment ça marche (Architecture & fonctionnement)

### Vue d'ensemble du pipeline

```mermaid
flowchart LR
    A["Warcraft III 1.31.1\n(Stockage CASC)"] --> B["Extraction assets\n5 810 .blp + .mdx + .avi"]
    B --> C["Textures .blp → .png\n(5 558 décodées)"]
    C --> D["Upscaling IA spécialisé\n(matrice par dossier)"]
    D --> E["Passes ciblées\n• Relief / Cavité V3\n• Terrain V3 (DS8 Tile)"]
    E --> F["Reconversion BLP1\n(PoT, mipmaps, JPEG 85–90%)"]
    B --> G["Modèles 3D .mdx v800\nSharp-Aware V2 / Loop Strong"]
    B --> H["Cinématiques .avi\nPBRify SPANv4 → VP9 1920×864"]
    F --> I["war3.w3mod/\n(Override non destructif)"]
    G --> I
    H --> I
    D -. "Comparaison, votes,\nannotations" .-> W["Web App de revue HD\n(textures · models3d · movies)"]
    G -. "Inspection WebGL\n(2 481 MDX locaux)" .-> W
```

### Le mécanisme d'override `war3.w3mod/` (zéro risque)
Depuis le patch **1.31.1**, Warcraft III charge prioritairement les fichiers présents dans le sous-dossier `war3.w3mod/` de l'installation avant de lire les archives CASC originales.
- Aucun fichier Blizzard n'est modifié ou supprimé.
- Tout fichier non présent ou non décodé (ex. les `252` `.blp` non supportés) retombe automatiquement sur l'original SD.
- Les scripts `HD_Mods/Switch-Mode.ps1` (Windows) et `HD_Mods/switch_mods_mac.sh` (macOS) copient/retirent proprement les packs en s'appuyant sur un manifeste, ce qui permet de basculer entre **SD Original** et **HD Full** à tout moment.

### Comment les textures sont-elles upscalées ?
1. **Extraction & décodage** : les `5 810` fichiers `.blp` sont extraits via *CascView* puis décodés en `.png` (`extract_blp_to_png.py`).
2. **Protection du canal alpha & du *team-color*** : dans Warcraft III, le canal alpha contrôle la transparence **et** les zones de couleur du joueur (*team-color* sur les armures, bannières, bâtiments). L'IA ne traite **jamais** le canal alpha : il est séparé avant l'upscale puis réinjecté en **bicubique** à la fin. Un correctif automatique force `alpha = 255` pour les textures UI dont l'alpha natif est vide (`alpha.max() == 0`, ex. `ui/alliance-gold.blp`).
3. **Routage spécialisé par catégorie** : chaque dossier (`units/`, `buildings/`, `terrainart/`, `doodads/`, `ui/`, etc.) passe dans le modèle IA le plus adapté à sa matière et à son échelle (voir section 4).
4. **Passe Relief / Cavité V3** (`v3_cavity_relief.py`) : ajout subtil de micro-contraste directionnel (Sobel) et d'occlusion de cavité gaussienne multi-échelle sur la luminance pour redonner du volume *hand-painted* aux armures et pierres. Les icônes UI et particules additives (`glow`, `flare`, `smoke`…) sont automatiquement exclues.
5. **Terrain V3 (tuiles *seamless* & masques noirs)** (`m1_batch_terrain_v3.py`) : les sols organiques et falaises passent en **`4x-PBRify_UpscalerV4` → `DreamShaper-8` + `ControlNet Tile`** avec **tuilage *cosine* à recouvrement** (pas de coutures visibles en jeu), réalignement colorimétrique LAB moyen, et préservation stricte des masques noirs de découpe.
6. **Reconversion BLP1** (`batch_png_to_blp1.py`, `build_v3_blp1_pack.py`) : dimensions en puissance de 2, génération complète des **mipmaps**, et compression JPEG qualité `85–90%` pour garder des temps de chargement rapides et un poids raisonnable (les masques d'ombres `replaceabletextures/shadows/*` sont exclus pour éviter d'assombrir le terrain).

### Comment les modèles 3D (`.mdx v800`) sont-ils améliorés ?
Le moteur Warcraft III 1.31.1 ne supporte pas les *normal maps* ni les shaders PBR (introduits avec Reforged 1.32+). Pour améliorer la silhouette et l'éclairage des modèles sans casser les animations :
- **Subdivision ciblée** (`mdx_test/enhance_mdx.py` & `mdx_batch/batch_enhance_mdx.py`) :
  - **`Sharp-Aware V2`** (bâtiments, unités anguleuses/mécaniques, Paladin) : verrouille les arêtes vives (murs, poutres, marteaux, toits) tout en arrondissant les surfaces courbes.
  - **`Loop Strong` (`PN-Subdiv + Taubin`)** (unités organiques, végétation, *Moonwell*) : adoucit les silhouettes anguleuses sans rétrécir le volume.
- **Soudure des coutures UV & sécurité moteur** : les sommets coïncidents sont soudés par position 3D pour éviter toute fissure de texture, les poids d'os (`GNDX`/`MTGC`/`MATS`) et animations sont conservés à l'identique, et la limite **`uint16` ≤ 65 535 sommets** par *geoset* est vérifiée avant écriture.

### Comment fonctionnent les cinématiques HD ?
Les 9 cinématiques `.avi` sont traitées **image par image** via `4x-PBRify_UpscalerSPANV4.pth` (`upscale_movies.py`), recadrées de `800×360` vers **`1920×864`** et réencodées en **VP9 `Profile 0` / `yuv420p`**. Les pistes audio FR étant stockées à part dans `movies/audio/*.mp3`, elles ne sont **jamais** touchées.

---

## 4. Quels modèles IA utiliser (et pourquoi ?)

Aucun modèle unique n'est optimal partout : un modèle parfait pour la peau dégrade la pierre, et un modèle taillé pour la photo ruine le style *hand-painted*. Après plusieurs vagues de comparaisons à l'aveugle dans la Web App, voici la **matrice finale retenue**.

### Matrice d'upscale IA par catégorie

| Catégorie / Dossier | Pipeline | Modèle(s) utilisé(s) | Rôle / Justification |
| :--- | :--- | :--- | :--- |
| `units/` | `m1sdusv2lite` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4x-UltraSharpV2_Lite` | Ajoute du micro-détail sur peau, poils, visages et cuirs sans déformer les traits. |
| `buildings/` | `m1sdusv2` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4x-UltraSharpV2` (DAT2) | Équilibre netteté/matière sur pierre, bois et dorures, sans artefacts sur zones claires. |
| `terrainart/` (pierre / brique / dalle) | `m1pbrifyv4` | `4x-PBRify_UpscalerV4` | Restauration très fidèle des textures de jeu années 2000, arêtes propres. |
| `terrainart/` (sols organiques) & `replaceabletextures/*cliff*` (`≥128×128`) | `m1pbrifyv4` → `m1dreamshaper` | `4x-PBRify_UpscalerV4` → `Lykon/dreamshaper-8` + `lllyasviel/control_v11f1e_sd15_tile` | Apporte une vraie richesse organique *hand-painted* (herbe, terre, falaises) impossible en SR pure. |
| `textures/` | `m1usv2lite` | `4x-UltraSharpV2_Lite` | Rapide, propre et polyvalent sur roches et surfaces variées. |
| `doodads/` (arbres `*tree*`) | `m1ultrasharp` | `4x-UltraSharp.pth` | Reste le meilleur sur l'écorce et le feuillage sans dérive de teinte chaude. |
| `doodads/` (autres) & icônes `btn*`/`disbtn*`/`pasbtn*` | `m1sdtexdat2` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4xTextureDAT2_otf` | Rendu ultra-propre sur les bordures d'icônes `64×64` et détails architecturaux. |
| `sharedmodels/`, `environment/` | `m1sdusv2lite` | `1x-ITF-SkinDiffDetail-Lite-v1` → `4x-UltraSharpV2_Lite` | Bon compromis texture/netteté sur ciels et modèles partagés. |
| `ui/` | `m1illustdat2` | `4x_IllustrationJaNai_V1_DAT2_190k` (+ fix alpha `0 → 255`) | Lignes nettes et dégradés propres sur les éléments d'interface. |
| **Cinématiques `.avi`** | `pbrifyspan` | `4x-PBRify_UpscalerSPANV4.pth` | Excellent ratio vitesse/qualité sur les milliers de frames vidéo. |

*(Le pré-filtre **`1x-ITF-SkinDiffDetail-Lite-v1`** s'est révélé décisif : appliqué en amont du `4x`, il nettoie et dynamise les détails sur presque toutes les familles de modèles.)*

### Ce qui a été testé… et écarté (pour ne pas perdre de temps)
- **`RealESRGAN` / `NMKD` / `Anime` classiques** : trop lisses ou dérives de style par rapport au trait peint original.
- **`4x-Wood-BC1`** : bonne idée sur le bois, mais légère dérive chaude/rougeâtre (problématique sur l'écorce froide/violette d'Ashenvale).
- **Diffusion (`DreamShaper-8` / `DreamShaper XL v2 Turbo`) sur bâtiments & personnages** : testée avec `ControlNet Tile` (`bfloat16` sur MPS) et relief *baked* IA (`1x-PBRify_NormalV3` + `1x-PBRify_Height`). Résultat : pas de gain visible face à **`cavitymed`** (`altarofkings`, `rifleman`, `footman`) et **`m1sdtexdat2`** (`cathedral`), pour un temps de calcul bien plus élevé. **La diffusion reste donc réservée aux terrains organiques / falaises**, où elle fait une vraie différence.
- **Subdivision `×16` + Micro-Displacement / Normales IA sur modèles 3D** : testés sur `rifleman` et `heropaladin`. Le pack **`Custom_3D_HybridV2`** (`loop_strong` / `sharp_v2`) reste le meilleur compromis netteté/fidélité.

### Temps d'exécution indicatif (référence Apple M1)
À titre d'ordre de grandeur, voici les temps mesurés sur un **Apple M1** pour un traitement complet :
- **Passe généraliste `4x-UltraSharp`** (`5 558` textures) : **~42 min** (~0,45 s/texture en moyenne).
- **Pipeline complet `HybridV2`** (avec modèles `DAT2` tuilés sur `buildings/`, `doodads/`, `ui/`, `units/`) : **~2 h 30 à 4 h**.
- **Terrain V3** (`68` pierres/briques `PBRify V4` + `99` sols/falaises `DreamShaper-8` Tile) : quelques secondes par tuile SR, ~1–2 min par tuile diffusion `1024×1024`.

Le pipeline utilise PyTorch (`MPS` sur Apple Silicon ou `CUDA` sur GPU NVIDIA) via `spandrel` et `diffusers`. Pour tester SDXL + ControlNet Tile sur MPS, privilégier `torch.bfloat16` (sans `enable_attention_slicing` ni `vae.enable_tiling()`).

Le catalogue détaillé des essais est documenté dans [`AI_Upscale_Tools/UPSCALER_SPECIALIZED_DOSSIER.md`](AI_Upscale_Tools/UPSCALER_SPECIALIZED_DOSSIER.md).

---

## 5. Web App de revue HD (tester, comparer, annoter)

Pour piloter les itérations de façon rigoureuse sans juger « à l'aveugle » en jeu, le projet inclut une application web dédiée ([`AI_Upscale_Tools/review/`](AI_Upscale_Tools/review/)) exécutable en local ou via Docker ([`AI_Upscale_Tools/review_docker/`](AI_Upscale_Tools/review_docker/)).

![Page d'accueil de la Web App de revue HD](docs/media/01_hub.png)

### Ce que l'outil permet de faire

| Axe | Fonctions clés | Apport concret |
| :--- | :--- | :--- |
| **Tester** | Chargement automatique de toutes les variantes générées (`pairs/`, modèles 3D, images clés et vidéos HD) | Enchaîner jusqu'à **13–19 variantes** sur une même texture (`footman`, `altarofkings`, `lordsdirt`) et comparer **5 pipelines** de cinématiques. |
| **Comparer** | Modes **Curseur (Split)**, **Côte à côte**, **Mosaïque**, **Zoom 100–400%**, **Plein écran**, **Mode aveugle** & **Mélange aléatoire**, fond damier/noir/gris pour vérifier l'alpha | Identifier finement les artefacts, la préservation de l'alpha, les dérives de couleur et le compromis netteté vs effet aquarelle. |
| **Annoter & Valider** | Statuts (*En attente / Approuvée / Rejetée*), choix de la variante retenue, **approbation de combinaison « Modèle 3D + Texture »**, votes 👍/👎 par variante, pills cyan **`⚡ HD`** signalant les assets actifs en Mode HD, commentaires libres persistés dans [`feedback.json`](AI_Upscale_Tools/review/feedback.json) | Construire et re-valider la **matrice finale hybride par catégorie** à partir de décisions tracées. |
| **Inspecter en 3D & Vidéo** | Comparateur **WebGL MDX** en mode **Superposé (Curseur)** par défaut à caméras liées (stats sommets/triangles, géosets, modes Texturé / Argile / Normales / Fil de fer, approbation combo **Modèle 3D + Texture**, **recherche & chargement à la volée des 2 481 `.mdx`** dans l'onglet *Collection NAS*) et lecteur **Cinématiques HD** avant/après | Vérifier l'impact réel des textures HD et de la subdivision sur n'importe quel modèle du jeu avant déploiement. |

### Captures d'écran des modules

#### 1. Benchmark multi-variantes (`textures.html`)
Affichage simultané des variantes générées pour une même texture avec **votes 👍/👎**, **mélange aléatoire** et **mode aveugle** pour éviter les biais lors de la sélection des modèles.

![Démonstration animée du curseur avant/après sur la texture Footman](docs/media/demo_textures_slider.gif)

#### 2. Comparateur 3D MDX WebGL — Superposé & Fil de fer (`models3d.html`)
Inspection en mode **Superposé (Curseur)** avec **fil de fer actif** et **caméras liées** : métriques de maillage (`531 → 1 395 sommets`, `348 → 1 392 triangles`), filtrage des *geosets* et modes de rendu (*Texturé*, *Argile*, *Normales*, *Fil de fer*) pour valider la combinaison **Modèle 3D + Texture**.

![Comparateur 3D MDX animé en mode superposé avec fil de fer sur le modèle Footman](docs/media/demo_models3d_overlay_wireframe.gif)

#### 3. Comparateur des Cinématiques HD (`movies.html`)
Comparaison avant/après des **9 cinématiques** (`800×368 → 1920×864`) en mode **Lecture vidéo** ou **Images clés** (ici `humaned.avi` à 15%), avec bascule rapide entre *Original*, *MPS HD*, *ClearReality*, *PBRify SPAN*, *UltraSharp* et *Reforged*.

![Comparateur avant/après des cinématiques HD en mode Images clés](docs/media/05_movies_compare.png)

### Lancer la Web App

- **En local (Python 3, sans dépendance)** :
  ```bash
  REVIEW_DIR=./AI_Upscale_Tools/review PORT=8787 python3 AI_Upscale_Tools/review_docker/server.py
  ```
  Puis ouvrir `http://localhost:8787/`.
- **Via Docker** : voir [AI_Upscale_Tools/review_docker/README.md](AI_Upscale_Tools/review_docker/README.md).

---

## 6. Processus itératif (REX)

1. **Extraction des assets classiques** : `5 810` `.blp` extraits via *CascView* (~186 Mo), puis `5 558` décodés en `.png` (`252` laissés en fallback natif, listés dans `_extract_errors.txt`).
2. **Essais initiaux & Itération 1 (`m1_batch_ultrasharp.py`)** : `4x-UltraSharp.pth` retenu comme 1re base propre (~42 min sur Apple M1 pour 5 558 textures).
3. **Itération 2 (`m1_batch_hybrid_v2.py`)** : matrice hybride spécialisée par catégorie + fix automatique du canal alpha (`alpha_fixed=880`).
4. **Itération 3 (`v3_cavity_relief.py`)** : ajout de relief/cavité pour renforcer la lisibilité des armures et reliefs sans sur-contraster.
5. **Itération 4 — Terrain V3 (`m1_batch_terrain_v3.py` & `deploy_terrain_v3_blp1.py`)** : `4x-PBRify_UpscalerV4` sur pierres/dalles (`68` textures) et `4x-PBRify_UpscalerV4` → `dreamshaper-8` ControlNet Tile sur sols organiques & falaises (`99` textures).
6. **Itération 5 — Validation comparative Bâtiments, Personnages & 3D V3 (Human-in-the-Loop)** : confirmation de `Custom_AI_HybridV3_Relief` (bâtiments/personnages) et `Custom_3D_HybridV2` (maillages 3D) face à SD8 Tile, SDXL Turbo (`bfloat16`), relief normal/height IA et subdivision `×16`.

---

## 7. Extras : Patch VF (`frFR`), macOS & scripts conservés

### Patch VF (`frFR`) sur une installation EN (`enUS`)
1. Partir d'une installation propre de **Warcraft III 1.31.1 (`enUS`)**.
2. Récupérer les fichiers de langue française depuis une installation/CD-ROM classique **`frFR`** (ex. `1.27a/1.27b frFR`).
3. Utiliser **`WC3LanguagePatcher`** pour extraire les MPQ français et générer le pack `frFR` (textes, voix, campagnes).
4. Déployer le pack dans `war3.w3mod/`.

### Installation & Compatibilité macOS (`1.31.1`)
1. Utiliser le client **Warcraft III 1.31.1 Mac** et placer les mods dans `war3.w3mod/`.
2. Désactivation rapide des mods : `./HD_Mods/remove_wc3_mods_mac.sh`.
3. **Correctif de fermeture (`mac_quit_fix/`)** : sur macOS (notamment Apple Silicon), le jeu se fige à la fermeture dans `libClientSdk.dylib`. Appliquer le patch documenté dans [mac_quit_fix/README.md](mac_quit_fix/README.md) :
   ```bash
   python3 mac_quit_fix/patch_libclientsdk.py
   ```

### Scripts conservés (re-run)
- `AI_Upscale_Tools/setup_and_build.py` — **Assistant guidé tout-en-un** (préparation des dossiers, guide *CascView*, vérif venv/poids, pipeline complet et activation HD)
- `AI_Upscale_Tools/extract_blp_to_png.py` — Extraction `.blp` → `.png`
- `AI_Upscale_Tools/m1_batch_ultrasharp.py` — Upscale `4x-UltraSharp` (MPS)
- `AI_Upscale_Tools/m1_batch_hybrid_v2.py` — Upscale `HybridV2` + fix alpha
- `AI_Upscale_Tools/v3_cavity_relief.py` & `build_v3_blp1_pack.py` — Relief V3 + pack BLP1
- `AI_Upscale_Tools/m1_batch_terrain_v3.py` & `deploy_terrain_v3_blp1.py` — Pipeline Terrain V3 (`PBRify V4` + `DreamShaper Tile`) & publication BLP1
- `AI_Upscale_Tools/batch_png_to_blp1.py` — Conversion `.png` → `.blp` (BLP1)
- `AI_Upscale_Tools/mdx_test/enhance_mdx.py` & `AI_Upscale_Tools/mdx_batch/batch_enhance_mdx.py` — Subdivision 3D MDX v800
- `AI_Upscale_Tools/upscale_movies.py` & [UPSCALING_MOVIES_GUIDE.md](AI_Upscale_Tools/UPSCALING_MOVIES_GUIDE.md) — Upscale des 9 cinématiques `.avi` (`PBRify SPANv4`, VP9 `Profile 0`)
- `AI_Upscale_Tools/review/` & `AI_Upscale_Tools/review_docker/` — Web App de revue HD (+ explorateur MDX)
- `HD_Mods/Switch-*.ps1` & `HD_Mods/switch_mods_mac.sh` — Gestion modulaire SD ↔ HD
- `mac_quit_fix/patch_libclientsdk.py` — Correctif de fermeture macOS

---

## 8. Reproduire sur sa propre machine (pas à pas)

### Prérequis
- Une copie légitime de **Warcraft III 1.31.1**.
- **Python 3.9+** (`torch`, `spandrel`, `diffusers`).
- Un GPU recommandé (Apple Silicon MPS ou NVIDIA CUDA ; `--low-vram` disponible pour petits GPU).
- *CascView* (pour l'extraction initiale des `.blp` depuis le CASC).

### Démarrage rapide — Commande unique guidée
Après avoir cloné le dépôt, une seule commande **sans dépendance externe** (Python stdlib uniquement) prépare tous les dossiers, vous guide étape par étape depuis **CascView**, vérifie le virtualenv et les poids IA, lance tout le pipeline et vous accompagne jusqu'au **1er lancement du jeu en HD** :

```bash
git clone https://github.com/thomasgiroire/wc3-1.31-hd-remaster.git
cd wc3-1.31-hd-remaster
python3 AI_Upscale_Tools/setup_and_build.py
```

Options utiles :
- `--work-dir <chemin>` : répertoire de travail personnalisé (`./AI_Upscale_Tools` par défaut).
- `--mods-dir <chemin>` : répertoire de sortie des packs HD (`./HD_Mods` par défaut).
- `--venv <chemin>` : chemin du virtualenv Python (`./.venv` par défaut).
- `--weights-dir <chemin>` : répertoire des poids IA (`<work-dir>/weights` par défaut).
- `--wc3-dir <chemin>` : répertoire d'installation Warcraft III 1.31.1.
- `--dry-run` : affiche tout le plan et l'état des prérequis sans rien modifier ni lancer.
- `--init-only` : crée uniquement les dossiers de travail et vérifie les prérequis (*CascView*, venv, poids).
- `--skip-terrain-v3` : saute la passe diffusion Terrain V3 pour un build plus rapide.
- `--v3-preset soft|med` : choisit l'intensité du relief/cavité V3 (`med` par défaut).
- `--yes` : enchaîne toutes les étapes sans pause interactive.

*(En mode interactif, le script demande directement vos répertoires avec des valeurs par défaut.)*

<details>
<summary>Voir les étapes manuelles équivalentes (pas à pas)</summary>

### 1. Préparer le jeu
- Installer **Warcraft III 1.31.1** (`enUS`), puis appliquer si besoin le patch `frFR` dans `war3.w3mod/`.
- Sur **macOS**, appliquer le correctif de fermeture : `python3 mac_quit_fix/patch_libclientsdk.py`.
- Extraire les `.blp` classiques (*CascView* depuis `war3.w3mod`) vers `AI_Upscale_Tools/extracted_blp/` en conservant l'arborescence.

### 2. Installer l'environnement Python & les poids IA
```bash
python3 -m venv .venv
.venv/bin/pip install torch spandrel diffusers transformers accelerate opencv-python Pillow numpy
```
Placer les poids SR (OpenModelDB / GitHub Kim2091) dans `AI_Upscale_Tools/weights/` (ou tout dossier pointé par `WC3_WEIGHTS_DIR`) :
- `4x-UltraSharp.pth`, `4x-UltraSharpV2_Lite.safetensors`, `4x-UltraSharpV2.safetensors`
- `1x-ITF-SkinDiffDetail-Lite-v1.pth`, `4xTextureDAT2_otf.safetensors`, `4x_IllustrationJaNai_V1_DAT2_190k.pth`
- `4x-PBRify_UpscalerV4.pth` *(Terrain V3)* et `4x-PBRify_UpscalerSPANV4.pth` *(Cinématiques HD)*

Les poids Diffusion (`Lykon/dreamshaper-8` et `lllyasviel/control_v11f1e_sd15_tile`) sont téléchargés automatiquement depuis HuggingFace Hub au premier lancement de `m1_batch_terrain_v3.py`.

### 3. Générer le pack complet (`Custom_AI_HybridV3_Relief`)
```bash
# 1) Décodage BLP -> PNG + base hybride V2 + relief V3
.venv/bin/python AI_Upscale_Tools/extract_blp_to_png.py
.venv/bin/python AI_Upscale_Tools/m1_batch_hybrid_v2.py
.venv/bin/python AI_Upscale_Tools/batch_png_to_blp1.py --orig-blp-dir AI_Upscale_Tools/extracted_blp
.venv/bin/python AI_Upscale_Tools/v3_cavity_relief.py --preset med
.venv/bin/python AI_Upscale_Tools/build_v3_blp1_pack.py

# 2) Passe Terrain V3 (68 pierres/briques PBRifyV4 + 99 sols/falaises DreamShaper Tile)
.venv/bin/python AI_Upscale_Tools/m1_batch_terrain_v3.py --phase all --deploy-on-finish
```

*(Le script `m1_batch_terrain_v3.py` supporte aussi l'exécution parallèle sur plusieurs workers via un dossier partagé `--work-dir` et le flag `--reverse`.)*

</details>

### 4. Activer / désactiver le mode HD
- **Windows** :
  ```powershell
  .\HD_Mods\Switch-Mode.ps1 -Mode hd   # Active HD Full (ou .\HD_Mods\Switch-AllMods.ps1 -Mode HDComplet)
  .\HD_Mods\Switch-Mode.ps1 -Mode sd   # Retour au jeu Original / SD
  ```
- **macOS** :
  ```bash
  ./HD_Mods/switch_mods_mac.sh hd      # Active HD Full
  ./HD_Mods/switch_mods_mac.sh sd      # Retour au jeu Original / SD
  ```
