# Guide d'upscaling des cinématiques Warcraft III (1.31.1) — 100 % légal

Procédure reproductible pour upscaler vos **propres** cinématiques `.avi` de **Warcraft III 1.31.1** en **1920×864** (VP9 `Profile 0` / `yuv420p`) sur **Apple Silicon (MPS)**, **sans modifier les pistes audio séparées** (`movies/audio/*.mp3`).

> **Note légale :** Ne partagez et ne commitez jamais de fichiers vidéo, audio ou d'images extraites du jeu. Ce dépôt ne fournit que les scripts open-source et la documentation. Vous devez extraire les 9 `.avi` depuis votre propre copie légitime de Warcraft III 1.31.1.

---

## 1. Prérequis

- **FFmpeg & FFprobe** (avec `libvpx-vp9`) :
  ```bash
  brew install ffmpeg
  ```
- **Python (venv MPS)** avec `torch` (MPS), `spandrel`, `opencv-python`, `numpy`.
- **Poids du modèle** (open-source, à récupérer depuis OpenModelDB et placer dans `~/wc3_m1_venv/weights/`) :
  - `4x-PBRify_UpscalerSPANV4.pth` (recommandé : netteté et relief des matières, ~8.8 fps sur M1 `fp16`).

---

## 2. Extraction des 9 cinématiques originales

Avec **CascView**, extrayez depuis votre installation Warcraft III 1.31.1 (`war3.w3mod/movies/`) les 9 fichiers suivants vers `AI_Upscale_Tools/avi/` :

- `humaned.avi` (`800×368`, `289/12` fps, `155.63s`)
- `humanop.avi` (`800×368`, `289/12` fps, `216.91s`)
- `introx.avi` (`800×368`, `24/1` fps, `188.88s`)
- `nightelfed.avi` (`800×368`, `289/12` fps, `161.56s`)
- `orced.avi` (`800×368`, `289/12` fps, `235.56s`)
- `outrox.avi` (`800×368`, `24/1` fps, `186.71s`)
- `tutorialin.avi` (`800×368`, `24/1` fps, `135.88s`)
- `tutorialop.avi` (`800×368`, `289/12` fps, `173.48s`)
- `undeaded.avi` (`800×368`, `289/12` fps, `123.11s`)

> **Important :** Ne touchez pas au dossier `movies/audio/` qui contient les pistes audio localisées (`.mp3`). Les `.avi` originaux ne contiennent aucune piste audio.

---

## 3. Choix techniques & Pipeline (`upscale_movies.py`)

1. **Crop avant upscale (`800×368` → `800×360`)** :
   - Les 9 `.avi` originaux ont une **bande noire de padding de 8 px en bas** (`ffmpeg -vf cropdetect=24:2:0` → `crop=800:360:0:0`).
   - Le crop est appliqué *avant* l'inférence IA pour éviter les halos sur la bordure noire et obtenir une sortie exacte en **`1920×864`** (ratio préservé, dimensions multiples de 16).
2. **Modèle `4x-PBRify_UpscalerSPANV4.pth` (architecture SPAN)** :
   - `~8.8 fps` en `fp16` sur GPU MPS Apple M1 (~7–10 min par cinématique).
   - Nettement plus détaillé que `realesr-animevideov3` (qui lisse trop les textures CG), et ~22× plus rapide que les RRDB classiques (`4x-UltraSharp.pth` à `0.4 fps`).
3. **Downscale propre & encodage compatible WC3 1.31.1** :
   - Downscale `bicubic` depuis `4×` vers **`1920×864`**.
   - Encodage **`libvpx-vp9`**, **`-pix_fmt yuv420p`**, **`-color_range tv`** (**`Profile 0`**, indispensable pour le décodeur VP9 natif de WC3 1.31.1 — sans `-pix_fmt yuv420p`, `ffmpeg` produit du `Profile 1 / gbrp`).
   - **`-crf 28 -b:v 0 -deadline good -cpu-used 4 -row-mt 1`** (bon compromis qualité / taille).
   - **FPS, nombre de frames et durée strictement identiques** à l'original (`24/1` ou `289/12`), **`-an`** (sans audio).

---

## 4. Exécution

- **Pilote sur une seule cinématique** :
  ```bash
  ~/wc3_m1_venv/bin/python AI_Upscale_Tools/upscale_movies.py --movies humaned.avi
  ```
- **Toutes les cinématiques** :
  ```bash
  ~/wc3_m1_venv/bin/python AI_Upscale_Tools/upscale_movies.py
  ```
- Les fichiers finaux et le rapport JSON (`_movies_report.json`) sont écrits dans `HD_Mods/Custom_HD_Movies/movies/`.

---

## 5. Revue visuelle (`AI_Upscale_Tools/review/movies.html`)

La page d'accueil `AI_Upscale_Tools/review/index.html` regroupe les 3 comparateurs :
- **Textures** (`textures.html`)
- **Modèles 3D** (`models3d.html`)
- **Cinématiques HD** (`movies.html`) — lecture vidéo synchronisée (remux sans perte `.avi` → `.webm` via `ffmpeg -c:v copy -an`) + mode **Images clés** avec slider avant/après.

---

## 6. Déploiement (Windows & macOS)

Copiez les `.avi` générés depuis `HD_Mods/Custom_HD_Movies/movies/*.avi` vers le dossier `movies/` de votre installation Warcraft III 1.31.1 **en conservant intact le dossier `movies/audio/`** (pistes FR `.mp3`).

Exemple **PowerShell (Windows)** :
```powershell
$dst = "C:\Games\Warcraft III\movies"
New-Item -ItemType Directory -Force -Path $dst | Out-Null
Copy-Item "HD_Mods\Custom_HD_Movies\movies\*.avi" -Destination $dst -Force
```
