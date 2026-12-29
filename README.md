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

## 2. Processus itératif (REX)

1. **Extraction des assets classiques** :
   - **Étape CASC (`CascView`)** : Extraction des `5 810` fichiers `.blp` (~186 Mo) depuis le stockage CASC de **Warcraft III 1.31.1 (`war3.w3mod`)** vers `AI_Upscale_Tools/extracted_blp/`, en conservant l'arborescence (`replaceabletextures/`, `ui/`, `textures/`, `doodads/`, `units/`, `terrainart/`, `buildings/`, `sharedmodels/`, `environment/`).
   - **Décodage `.blp` → `.png`** (`AI_Upscale_Tools/extract_blp_to_png.py`) : Conversion vers `.png` (`5 558` décodés, `252` non supportés journalisés dans `_extract_errors.txt` et laissés en fallback natif).
2. **Essais, comparaison et annotation des modèles d'upscale IA** (voir `AI_Upscale_Tools/UPSCALER_SPECIALIZED_DOSSIER.md` et `AI_Upscale_Tools/review/`) :
   - *Essais initiaux* (`RealESRGAN`, `NMKD`, `SD 1.5 / SDXL Tile`) : comparés côte à côte dans l'interface de revue (`review/index.html`) et annotés dans `review/feedback.json` — jugés trop lisses ou sujets à des dérives stylistiques par rapport à la direction artistique originale.
   - *Itération 1 (`m1_batch_ultrasharp.py`)* : `4x-UltraSharp.pth` sur Apple Silicon (MPS) — retenu après revue pour sa netteté fidèle et sa rapidité (~42 min pour 5 558 textures).
   - *Itération 2 (`m1_batch_hybrid_v2.py`)* : pipeline hybride construit à partir des retours d'annotation, avec correction du canal alpha (`alpha_fixed=880`).
   - *Itération 3 (`v3_cavity_relief.py`)* : ajout de relief/cavité validé par comparaison visuelle pour accentuer les détails sans sur-contraster.

   **Matrice d'upscale IA par catégorie (base V2 `m1_batch_hybrid_v2.py`, puis passe relief V3 `v3_cavity_relief.py`) :**

   | Catégorie / Dossier | Pipeline | Modèle(s) utilisé(s) |
   | :--- | :--- | :--- |
   | `units/` | `m1sdusv2lite` | `1x SkinDiffDetail` → `4x UltraSharpV2_Lite` |
   | `buildings/` | `m1sdusv2` | `1x SkinDiffDetail` → `4x UltraSharpV2 DAT2` |
   | `terrainart/` (pierre / falaise / mur) | `m1sdtexdat2` | `1x SkinDiffDetail` → `4x TextureDAT2_otf` |
   | `terrainart/` (autres) | `m1usv2lite` | `4x UltraSharpV2_Lite` |
   | `doodads/` (arbres `*tree*`) | `m1ultrasharp` | `4x-UltraSharp.pth` |
   | `ui/` | `m1illustdat2` | `4x IllustrationJaNai_V1_DAT2_190k` |
3. **Reconversion BLP1** (`AI_Upscale_Tools/batch_png_to_blp1.py` & `build_v3_blp1_pack.py`) :
   - Redimensionnement puissance de 2, génération de mipmaps et compression BLP1 pour un chargement fluide en jeu.
4. **Revue visuelle** (`AI_Upscale_Tools/review/`) :
   - Interface web locale (`index.html`, `models3d.html`) pour comparer les rendus avant/après.

---

## 3. Patch VF (`frFR`) sur une installation EN (`enUS`)

1. Partir d'une installation propre de **Warcraft III 1.31.1 (`enUS`)**.
2. Récupérer les fichiers de langue française depuis une installation/CD-ROM classique **`frFR`** (ex. version `1.27a/1.27b frFR`).
3. Utiliser **`WC3LanguagePatcher`** pour extraire les MPQ français et générer le pack de localisation `frFR` (textes, voix, campagnes).
4. Déployer le pack généré dans le dossier d'override `war3.w3mod/` de l'installation `1.31.1` (la version `1.31.1` lit prioritairement les fichiers locaux dans `war3.w3mod/`).

---

## 4. Installation & Compatibilité macOS (`1.31.1`)

1. **Installation** : Utiliser le client **Warcraft III 1.31.1 Mac** et placer les mods dans `war3.w3mod/`.
2. **Désactivation rapide des mods** : `./HD_Mods/remove_wc3_mods_mac.sh`.
3. **Correctif de fermeture (`mac_quit_fix/`)** :
   - Sur macOS (notamment Apple Silicon), le jeu se fige à la fermeture dans `libClientSdk.dylib`.
   - Appliquer le patch Python documenté dans [mac_quit_fix/README.md](mac_quit_fix/README.md) via `python3 mac_quit_fix/patch_libclientsdk.py`.

---

## 5. Scripts conservés (re-run)

- `AI_Upscale_Tools/extract_blp_to_png.py` — Extraction `.blp` → `.png`
- `AI_Upscale_Tools/m1_batch_ultrasharp.py` — Upscale `4x-UltraSharp` (MPS)
- `AI_Upscale_Tools/m1_batch_hybrid_v2.py` — Upscale `HybridV2` + fix alpha
- `AI_Upscale_Tools/v3_cavity_relief.py` & `build_v3_blp1_pack.py` — Relief V3 + pack BLP1
- `AI_Upscale_Tools/batch_png_to_blp1.py` — Conversion `.png` → `.blp` (BLP1)
- `AI_Upscale_Tools/upscale_movies.py` & [UPSCALING_MOVIES_GUIDE.md](AI_Upscale_Tools/UPSCALING_MOVIES_GUIDE.md) — Upscale des 9 cinématiques `.avi` (`PBRify SPANv4`, VP9 `Profile 0`)
- `AI_Upscale_Tools/review/` — Interface web de revue (`index.html`, `textures.html`, `models3d.html`, `movies.html`)
- `HD_Mods/Switch-*.ps1` & `HD_Mods/remove_wc3_mods_mac.sh` — Gestion des mods
- `mac_quit_fix/patch_libclientsdk.py` — Correctif de fermeture macOS

---

## 6. Reproduire sur une autre machine (pas à pas)

1. **Cloner le dépôt et préparer le jeu** :
   ```bash
   git clone https://github.com/thomasgiroire/wc3-1.31-hd-remaster.git
   cd wc3-1.31-hd-remaster
   ```
   - Installer **Warcraft III 1.31.1** (`enUS`), puis appliquer si besoin le patch `frFR` dans `war3.w3mod/`.
   - Sur **macOS**, appliquer le correctif de fermeture : `python3 mac_quit_fix/patch_libclientsdk.py`.

2. **Extraire, upscaler et reconvertir les textures (pour obtenir le pack final `Custom_AI_HybridV3_Relief`)** :
   - Tous les scripts utilisent des chemins relatifs au dépôt par défaut ; vous pouvez régler `DEFAULT_SRC` / `DEFAULT_DST` (ou passer `--src` / `--dst`) selon vos dossiers de travail.
   - Enchaîner les 5 commandes suivantes :
     ```bash
     python3 AI_Upscale_Tools/extract_blp_to_png.py
     python3 AI_Upscale_Tools/m1_batch_hybrid_v2.py
     python3 AI_Upscale_Tools/batch_png_to_blp1.py
     python3 AI_Upscale_Tools/v3_cavity_relief.py
     python3 AI_Upscale_Tools/build_v3_blp1_pack.py
     ```

3. **Déployer les mods** :
   - **Windows** : `.\HD_Mods\Switch-Mode.ps1 -Mode hd` pour activer le mode **HD Full** (ou `-Mode sd` pour revenir au mode **Normal/SD**).
   - **macOS** : `./HD_Mods/switch_mods_mac.sh hd` pour activer le mode **HD Full** (ou `./HD_Mods/switch_mods_mac.sh sd` pour revenir au mode **Normal/SD**).
