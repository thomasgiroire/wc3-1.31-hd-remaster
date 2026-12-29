# Dossier de recommandation & de test — Upscalers spécialisés (Mac M1 Pro)

**Projet :** Warcraft III Classic `1.31.1` FR (5 810 textures `.blp` extraites, 5 558 déjà upscalées avec `4x-UltraSharp.pth`)  
**Date :** 2026-12-20  
**Machine cible :** Apple **M1 Pro**, **16 Go RAM unifiée**, `torch 2.8.0` (`mps=True`), `spandrel 0.4.1`  
**Sources de référence internes :** [HANDOFF.md](file:///Volumes/Dev/WC3_Work/HANDOFF.md), [design.md](file:///Volumes/Dev/WC3_Work/AI_Upscale_Tools/refs/design.md), [feedback.json](file:///Volumes/Dev/WC3_Work/AI_Upscale_Tools/review/feedback.json)

---

## 1. Synthèse & point clé de direction artistique

Oui, il existe bien des **upscalers spécialisés** par matière/usage sur **OpenModelDB** (herbe/sol, bois/écorce, tissu, pierre/métal, peau/visages, suppression de compression `1x` DDS/DXT/BC1/JPEG, peinture numérique/illustration).

> [!IMPORTANT]
> **Garde-fou Warcraft III ([design.md](file:///Volumes/Dev/WC3_Work/AI_Upscale_Tools/refs/design.md)) :**
> La cible esthétique WC3 Classic 2002 est le ***hand-painted*** lisible à distance RTS (coups de pinceau visibles, éclairage *baked*, contrastes francs).  
> Les modèles entraînés sur des photos réelles (*grass, bark, skin pores*) peuvent apporter un excellent **relief de matière**, mais risquent de créer un rendu **trop photoréaliste** ou bruyant. La bonne stratégie est donc :
> 1. Tester les modèles spécialisés **sur un échantillon ciblé** par dossier (`terrainart/`, `doodads/`, `units/`, `buildings/`, `ui/`).
> 2. Envisager un **blend (mélange alpha 40–70 %)** entre `4x-UltraSharp` (cohérence *hand-painted*) et le modèle spécialisé (micro-détail bois/herbe/pierre/peau), plutôt qu'un remplacement brut.

---

## 2. Bilan de l'existant (déjà téléchargé & testé sur Mac M1)

Les poids présents dans `~/wc3_m1_venv/weights/` et les variantes archivées dans `AI_Upscale_Tools/review/` constituent notre **base de comparaison** :

### A. Modèles SR locaux (`PyTorch MPS` + `Spandrel 0.4.1`)
| Alias | Fichier `.pth` | Taille | Retour / Statut actuel |
| :--- | :--- | :---: | :--- |
| `m1ultrasharp` | `4x-UltraSharp.pth` | 64 Mo | **Gagnant local actuel** — utilisé pour le batch complet (`5 558` textures en `2506.3s` ≈ 42 min). Très apprécié sur `ashentree`, `grunt`, `sentinel`, bon 1er niveau sur `footman`. |
| `m1` / `m12pass` / `m1twopass` | `RealESRGAN_x4plus.pth` | 64 Mo | Testé (1 passe et 2 passes). Généraliste correct mais battu par `UltraSharp` en piqué/rendu. |
| `m1anime` | `RealESRGAN_x4plus_anime_6B.pth` | 17 Mo | Testé — trop lisse / typé anime pour le texturing organique WC3. |
| `m1animesharp` | `4x-AnimeSharp.pth` | 64 Mo | Testé — contours nets mais tendance à simplifier les matières peintes. |
| `m1nmkd` | `4x_NMKD-Superscale-SP_178000_G.pth` | 64 Mo | Testé — disponible aussi dans le worker MQTT. |
| `m1siax` | `4x_NMKD-Siax_200k.pth` | 64 Mo | Testé — généraliste plus doux/propre. |
| `m1remacri` | `4x_foolhardy_Remacri.pth` | 64 Mo | Testé — bon compromis photo/textures, pas retenu devant `UltraSharp`. |
| `m1nomos` | `4xNomos8kSC.pth` | 64 Mo | Testé — orienté photo haute résolution. |
| `m1swinir` | `003_realSR_BSRGAN_DFOWMFC_s64w8_SwinIR-L_x4_GAN.pth` | 136 Mo | Testé — architecture SwinIR lourde. |
| `m1hat` | `Real_HAT_GAN_SRx4.pth` | 162 Mo | Testé — bonne base détaillée (utilisée en entrée de `dreamshaper`), mais lourde. |

### B. Pipelines Diffusion testés sur M1 (`diffusers`)
- `m1sd15tile` (`runwayml/stable-diffusion-v1-5` + `control_v11f1e_sd15_tile`) — testé sur `footman`.
- `m1dreamshaper` (`Lykon/dreamshaper-8` + `control_v11f1e_sd15_tile` sur base `m1hat`) — testé sur `footman`.
- `m1sdxl` (`stabilityai/stable-diffusion-xl-base-1.0` + `sdxl-vae-fp16-fix`, `bfloat16`) — **échec** (`footman_m1sdxl.png` ≈ 6,5 Ko, sortie invalide/noire).

### C. Référence externe (cloud)
- `Nano Banana` / `HD 4K` / `HD 4K V2` : **référence visuelle ultime** dans `feedback.json`, mais peut halluciner sémantiquement (ex. `acolyte` transformé en zombie moderne à cause du prompt).

---

## 3. Catalogue des modèles spécialisés à tester (OpenModelDB)

Répartition des **5 810 `.blp`** extraits à cibler : `replaceabletextures\` (2 784), `ui\` (1 430), `textures\` (649), `doodads\` (344), `units\` (315), `terrainart\` (159), `buildings\` (114), `sharedmodels\` (10), `environment\` (5).

### 3.1. Pré-traitement `1x` — Nettoyage de compression (JPEG / BLP1 / DDS / DXT / BC1)
Utiles **en amont** d'un upscale `4x` (chaîne `1x → 4x`) pour éviter d'amplifier les artefacts de compression des textures de 2002.

| Modèle (OpenModelDB) | Archi / Scale | Spécialité | Pertinence WC3 |
| :--- | :--- | :--- | :--- |
| **`BCGone Detailed V2`** *(Mutin Choler)* | ESRGAN `1x` | Supprime les blocs/artefacts BC1/DXT tout en gardant le détail | **Haute** — à tester avant `4x-UltraSharp` sur `units/`, `buildings/`, `terrainart/`. |
| **`BCGone Smooth`** *(Mutin Choler)* | ESRGAN `1x` | Même rôle, rendu plus lisse | Moyenne — utile sur dégradés peints propres ou `ui/`. |
| **`DEDXT`** *(CF2lter)* | ESRGAN `1x` | Restauration textures de jeu compressées DXT (*Paladins*, style stylisé) | **Haute** — jeu stylisé proche de l'ADN WC3. |
| **`ITF SkinDiffDDS v1`** *(intheflesh)* | ESRGAN `1x` | Textures diffuse **peau** compressées DDS (BC2/BC3) + corrige la dérive verdâtre DDS | **Moyenne/Haute** — à tester uniquement sur unités organiques/peau. |

### 3.2. Herbe, Sol, Terre, Pierre & Roches (`terrainart\`, `doodads\`, `textures\`)
| Modèle (OpenModelDB) | Archi / Scale | Spécialité | Vigilance |
| :--- | :--- | :--- | :--- |
| **`4x Ground`** *(tldr_coder)* | ESRGAN `4x` | Sols, terre, roche, feuillage au sol | Vérifier le **raccord *seamless*** des tuiles `terrainart\`. |
| **`4x Realistic Misc`** *(Alsa)* | ESRGAN `4x` | Dataset photo **herbe, plantes, bois, écorce, briques, pierre, terre, métal** | Risque de rendu trop photo → tester en **blend 40–60 %**. |
| **`4x-PBRify_UpscalerV4`** *(Kim2091)* | DAT2 `4x` | Restauration textures de jeu années 2000 + suppression compression (ambientCG / Polyhaven) | Lent sur M1 (DAT2) ; excellent candidat qualité max sur `terrainart\` et `buildings\`. |
| **`4x-PBRify_UpscalerSPANV4`** *(Kim2091)* | SPAN `4x` | Variante **rapide** de `PBRify_Remix` | **Très bon compromis vitesse/qualité M1**. |
| **`4x-PBRify_RPLKSRd_V3`** *(Kim2091)* | RealPLKSR + DySample `4x` | ~8× plus rapide que DAT2, arêtes/lignes propres pour textures PBR | Vérifier vitesse/stabilité `DySample` sur MPS. |
| **`1x-PBRify_Height`** *(Kim2091)* | SPAN `1x` | Génère une *heightmap* depuis une diffuse | **Bonus** uniquement si vous explorez des shaders/normal maps (inutile pour BLP1 pur 1.31.1). |

### 3.3. Bois, Écorce, Feuillage & Plantes (`doodads\`, `replaceabletextures\`)
| Modèle (OpenModelDB) | Archi / Scale | Spécialité | Vigilance |
| :--- | :--- | :--- | :--- |
| **`4x Wood BC1`** *(RunDevelopment)* | ESRGAN `4x` | **Planches, troncs, écorce d'arbre** compressés BC1 | Légère **dérive rouge/chaude** connue → comparer teinte sur `ashentree_orig.png` (écorce Ashenvale froide/violette !). |
| **`1x Plants`** *(Muf)* | ESRGAN `1x` | Plantes, arbres, feuillage (OutdoorSceneTrain_v2) | Passe de renforcement `1x` à chaîner avec un `4x`. |
| **`4x Realistic Misc`** *(Alsa)* | ESRGAN `4x` | Polyvalent bois/écorce/herbe | Voir §3.2. |

### 3.4. Peau, Visages & Personnages (`units\`, `replaceabletextures\`)
> [!NOTE]
> Il faut distinguer les modèles **peints/artistiques** (plus fidèles à WC3 Classic) des modèles **photo/peau réaliste** (pores, contraste peau).

| Modèle (OpenModelDB) | Archi / Scale | Spécialité | Pertinence WC3 |
| :--- | :--- | :--- | :--- |
| **`4xArtFaces_realplksr_dysample`** *(Phhofm/Helaman)* | RealPLKSR + DySample `4x` | **Visages peints / art** (dataset ArtFaces / MetFaces) | **Très haute** — idéal pour visages/portraits *hand-painted*. |
| **`Trixie`** *(LyonHrt)* | ESRGAN `4x` | Textures de personnages de jeu (visages, héros, créatures) | **Haute** — conçu pour du texturing de personnages 3D. |
| **`ITF SkinDiffDetail Lite v1`** *(intheflesh)* | ESRGAN `1x` | Ajoute du micro-détail haute fréquence sur textures diffuse **peau** 3D | **Moyenne/Haute** — à doser (risque de grain sur *hand-painted*). |
| **`1xSkinContrast-SuperUltraCompact`** *(Brigadeiro)* | Compact `1x` | Rehausse le **contraste de peau** (ultra rapide) | **Moyenne** — tester en passe légère post-upscale. |
| **`4xFaceUpDAT` / `4xFaceUpSharpDAT`** *(Helaman)* | DAT `4x` | Visages réalistes (photo) | Basse pour WC3 pur (trop réaliste), utile en référence de comparaison. |
| **`4xFFHQLDAT`** *(Helaman)* | DAT `4x` | Portraits photo FFHQ (entrées dégradées/bruitées) | Basse pour WC3 pur (même réserve). |

### 3.5. Bâtiments, Pierre, Métal, Tissu/Armures (`buildings\`, `units\`)
| Modèle (OpenModelDB) | Archi / Scale | Spécialité | Pertinence WC3 |
| :--- | :--- | :--- | :--- |
| **`4xTextureDAT2_otf`** *(Philip Hofmann)* | DAT2 `4x` | Textures de jeu (métal propre/rouillé, surfaces d'environnement), robuste compression/flou | **Très haute** pour `buildings\` et armures (`footman`, `grunt`). |
| **`Fabric` / `Fabric-Alt`** *(Kim2091)* | ESRGAN `4x` | **Tissus, capes, cuir/matières fibreuses**, fourrure | **Moyenne/Haute** pour bannières, capes (`arthascloak*`), robes (`acolyte`). |
| **`ThiefGoldMod`** *(Akven)* | ESRGAN `4x` | Textures de jeu rétro **bois, métal, pierre** | **Moyenne/Haute** — même époque début 2000 ! |

### 3.6. Généralistes nouvelle génération, Peinture numérique & UI/Icônes (`ui\`, `replaceabletextures\`)
| Modèle (OpenModelDB) | Archi / Scale | Spécialité | Pertinence WC3 |
| :--- | :--- | :--- | :--- |
| **`4x-UltraSharpV2`** *(Kim2091)* | DAT2 `4x` | Successeur majeur de `4x-UltraSharp` (illustration, jeu, réaliste, cartoon) | **Priorité #1** — challenger direct de notre gagnant actuel. |
| **`4x-UltraSharpV2 Lite`** *(Kim2091)* | RealPLKSR `4x` | Version légère et rapide de `UltraSharpV2` | **Priorité #1** — idéal pour un re-batch de 5 558 textures sur M1. |
| **`NomosUni`** (`span_multijpg` / `compact` / `RGT`) | SPAN / Compact / RGT (`2x`/`4x`) | Upscalers universels multi-JPEG (restauration généraliste) | **Haute** — rapide et solide sur `ui\` et artefacts JPEG BLP1. |
| **`4x DigiPaint`** *(Rastrum)* | ESRGAN `4x` | **Peinture numérique / digital art** | **Très haute** — aligné avec le *hand-painted* Blizzard 2002. |
| **`ArtStation1337`** *(DinJerr)* | ESRGAN `4x` | Illustrations numériques & portraits | **Haute** — à comparer sur icônes/portraits/unités. |
| **`UniScale CartoonRestore Lite`** *(Kim2091)* | `4x` | Forte suppression de compression + reconstruction de traits | **Moyenne/Haute** pour icônes `64×64` et bordures `BTN`/`DISBTN`. |

---

## 4. Compatibilité Mac M1 Pro (16 Go RAM) & pile logicielle

Votre environnement actuel est prêt : **`torch 2.8.0`**, **`mps=True`**, **`spandrel 0.4.1`**.

| Architecture | Support Spandrel 0.4.1 | Comportement PyTorch MPS (M1 Pro 16 Go) | Recommandation |
| :--- | :---: | :--- | :--- |
| **ESRGAN / RRDB** (`4x-UltraSharp`, `Wood BC1`, `Ground`, `Realistic Misc`, `BCGone`, `Fabric`, `DigiPaint`) | ✅ Natif | **Rapide et stable** (référence : ~0,45 s/texture moyenne en batch). | Utilisation directe sans modification. |
| **SPAN / Compact** (`PBRify_UpscalerSPANV4`, `NomosUni SPAN`, `1xSkinContrast`) | ✅ Natif | **Très rapide**, faible empreinte mémoire. | Idéal pour passes `1x` ou re-batch complet de 5 558 textures. |
| **DAT / DAT2** (`UltraSharpV2`, `PBRify_UpscalerV4`, `4xTextureDAT2_otf`) | ✅ Natif | **Lent** + pics RAM sur grandes textures. Activer **tiling** (256/512 px) si texture ≥ 512 px. | Réserver à des sous-ensembles ciblés (`units\`, `buildings\`, `terrainart\`) ou tests qualité max. |
| **RealPLKSR + DySample** (`UltraSharpV2 Lite`, `4xArtFaces_realplksr_dysample`, `PBRify_RPLKSRd_V3`) | ✅ Natif (depuis 0.4.0) | Peut rencontrer des **fallbacks CPU** ou une lenteur sur MPS (grands kernels `17×17` + `grid_sample`). | Lancer avec `PYTORCH_ENABLE_MPS_FALLBACK=1` et tester la vitesse sur 1 texture avant tout batch. |
| **ONNX / CoreML** *(optionnel)* | — | Souvent plus rapide sur RealPLKSR / grands kernels via ANE/Metal. | À envisager uniquement si un modèle gagnant est trop lent en MPS pur. |
| **NCNN Vulkan** *(ex. Upscayl)* | — | Passe par MoltenVK sur macOS, support d'architectures limité (`.param/.bin`). | **Non recommandé** ici : votre stack `Spandrel + PyTorch MPS` est supérieure. |

> [!TIP]
> **Pour les outils graphiques :** **chaiNNer** (version macOS + backend PyTorch/MPS) utilise aussi **Spandrel** et permet de prototyper visuellement des chaînes (`Load → 1x BCGone → 4x UltraSharpV2 → Blend avec 4x Wood/Ground → Réinjection Alpha`) avant de les porter dans vos scripts batch Python (`m1_batch_*.py`).

---

## 5. Shortlist prioritaire (« Top 8 à tester en premier »)

Par ordre de **ROI (qualité attendue sur WC3 × compatibilité M1)** :

1. **`4x-UltraSharpV2` (DAT2)** — Successeur direct de votre gagnant actuel.
2. **`4x-UltraSharpV2 Lite` (RealPLKSR)** — Meilleur candidat pour un éventuel re-batch rapide complet.
3. **`4x-PBRify_UpscalerSPANV4`** — Spécialisé restauration textures de jeu années 2000, très rapide sur M1.
4. **`4xTextureDAT2_otf`** — Référence métal/pierre/armures et suppression de compression jeu.
5. **`4x DigiPaint`** — Aligné style *hand-painted* Warcraft III.
6. **`4x Ground`** — Spécialisé sol/herbe/roche (`terrainart\`).
7. **`4x Wood BC1`** — Spécialisé planches/écorce (`doodads\`), en surveillant la teinte rougeâtre.
8. **`1x_BCGone_Detailed_V2`** (ou **`1x_DEDXT`**) — Test de chaîne **`1x → 4x-UltraSharp`** pour voir si le déblocage pré-upscale améliore globalement la propreté.

*(Second rideau ciblé : `4xArtFaces_realplksr_dysample` et `ITF SkinDiffDetail Lite v1` pour les visages/peau d'unités, `Fabric` pour les capes/robes, `UniScale CartoonRestore Lite` pour les icônes `64×64`.)*

---

## 6. Protocole de test recommandé (benchmark sur vraies textures du projet)

### Échantillon de test représentatif (6 catégories)
| Catégorie | Fichiers réels du projet | Modèles à comparer vs `4x-UltraSharp` |
| :--- | :--- | :--- |
| **Herbe / Sol (*seamless*)** | `extracted_blp/terrainart/ashen_grass.blp`, `ashen_dirtgrass.blp`, `barrens_rock.blp` | `4x Ground`, `4x Realistic Misc`, `PBRify_UpscalerSPANV4`, `UltraSharpV2` |
| **Pierre / Brique / Bâtiment** | `extracted_blp/terrainart/cave_brick.blp`, `buildings/altarofkings.blp` | `4xTextureDAT2_otf`, `PBRify_UpscalerV4`, `ThiefGoldMod`, `UltraSharpV2` |
| **Bois / Écorce / Arbre** | `review/pairs/ashentree_orig.png` | `4x Wood BC1`, `4x Realistic Misc`, `PBRify_UpscalerSPANV4` |
| **Unités / Peau / Visages** | `review/pairs/footman_orig.png`, `grunt_orig.png`, `acolyte_orig.png` | `4xArtFaces_realplksr_dysample`, `Trixie`, `ITF SkinDiffDetail Lite v1` (→ `UltraSharp`), `1xSkinContrast` |
| **Tissu / Créatures / Alpha** | `review/pairs/sentinel_orig.png`, `units/abomination.blp` | `Fabric`, `UltraSharpV2`, `DigiPaint` |
| **UI / Icônes (`64×64`)** | Icônes `BTN` / `DISBTN` dans `extracted_blp/replaceabletextures/` | `NomosUni` (SPAN/Compact), `UniScale CartoonRestore Lite`, `DigiPaint` |

### Grille d'évaluation (dans l'app `AI_Upscale_Tools/review/`)
1. **Fidélité *hand-painted*** (pas de pores photo, pas d'aspect plastique, pas de détail halluciné).
2. **Respect de la colorimétrie** (critique pour `4x Wood BC1` sur l'écorce Ashenvale ou `ITF SkinDiffDDS`).
3. **Raccord *seamless*** : dupliquer la tuile `2×2` pour vérifier les coutures sur `terrainart\`.
4. **Alpha / *Team Color*** : réinjection bicubique propre de l'alpha original, jamais traité par le modèle.
5. **Temps d'inférence M1 Pro** : mesurer s/image pour estimer un éventuel re-batch par sous-dossier.
6. **Test de *blend*** : si un modèle spécialisé est trop photoréaliste, tester `0.5 * UltraSharp + 0.5 * Specialisé`.

---

## 7. Prochaine étape proposée

Si ce dossier te convient, on peut :
1. Télécharger les poids de la **Shortlist (Top 8)** dans `~/wc3_m1_venv/weights/`.
2. Créer un script `m1_bench_specialized.py` (compatible `spandrel 0.4.1` + `PYTORCH_ENABLE_MPS_FALLBACK=1` + *tiling* automatique pour DAT2/RealPLKSR) qui génère automatiquement les comparaisons dans `AI_Upscale_Tools/review/pairs/` (et chronomètre chaque modèle).
3. Vérifier dans `review/index.html` quels modèles surpassent `4x-UltraSharp` **par catégorie** (`terrainart`, `doodads`, `buildings`, `units`, `ui`) pour remplacer sélectivement dans `upscaled_m1ultrasharp/` avant la reconversion BLP1 sur Windows.

---

## 8. Résultats des tests V1 & V2 — Matrice gagnante (Mac M1 Pro)

Synthèse consolidée de [feedback.json](file:///Volumes/Dev/WC3_Work/AI_Upscale_Tools/review/feedback.json) après **2 vagues de tests** (14 nouveaux modèles/combos évalués face à `4x-UltraSharp` sur 8 textures représentatives) :

| Catégorie WC3 | Texture(s) testée(s) | Pipeline retenu | Vitesse M1 Pro | Commentaire clé |
| :--- | :--- | :--- | :---: | :--- |
| **Unités / Peau / Visages** (`units\`) | `grunt`, `sentinel`, `acolyte`, `footman` | **`m1sdusv2lite`** (`1x-ITF-SkinDiffDetail-Lite-v1` → `4x-UltraSharpV2_Lite`) | ~0.68 – 1.96 s | Surclasse `m1usv2lite` sur `grunt` et `sentinel`. Très solide aussi sur visages/barbe (`footman`). |
| **Bâtiments & Structures** (`buildings\`) | `altarofkings` | **`m1usv2lite`** (`4x-UltraSharpV2_Lite`) | ~0.46 s | Propre et équilibré, y compris sur les épées et armures de statues/détails. |
| **Terrain — Herbe / Sol** (`terrainart\`) | `ashengrass` | **`m1usv2lite`** (`4x-UltraSharpV2_Lite`) | ~1.48 s | Propre, lisible, sans bruit photoréaliste excessif. |
| **Terrain — Brique / Pierre** (`terrainart\`) | `cavebrick` | **`m1usv2lite`** *(texturé)* ou **`m1texdat2`** *(effet crayonné)* | ~1.50 s *(ou ~10.6 s)* | `m1usv2lite` est plus texturé et 7× plus rapide ; `m1texdat2` donne un rendu crayonné plus propre (également top sur l'armure du `footman`). |
| **Arbres / Écorce** (`doodads\`, `replaceabletextures\`) | `ashentree` | **`m1ultrasharp`** *(tronc)* / **`m1woodbc1`** *(feuilles)* | ~0.45 – 0.75 s | `4x-UltraSharp` déjà généré reste le meilleur sur l'écorce/tronc ; `4x-Wood-BC1` est intéressant sur le feuillage. |

### Modèles écartés en V1/V2
- `4x-PBRify_UpscalerSPANV4`, `4x-PBRify_UpscalerDAT2_V1`, `4xTextures_GTAV_rgt-s`, `4x-ClearRealityV1`, `UltraMix_Balanced_4x`, `4x-UltraSharpV2` (DAT2 plein), `4xArtFaces_realplksr_dysample` (fallback CPU), `1xSkinContrast+USv2Lite`, `m1blendtexusv2l`.

### Estimation de re-batch ciblé sur Mac M1 Pro (sans tout relancer !)
Grâce à `upscaled_m1ultrasharp/` déjà complet (`5 558` textures), un **re-batch sélectif** avec la matrice gagnante est très rapide :
- **`units\` (~315 textures)** avec `m1sdusv2lite` : **~4 à 6 min**
- **`buildings\` (~114 textures)** avec `m1usv2lite` : **~1 à 2 min**
- **`terrainart\` (~159 textures)** avec `m1usv2lite` : **~3 à 4 min** *(ou `m1texdat2` uniquement sur pierre/brique)*
- **`doodads\` (~344 textures)** : garder `m1ultrasharp` (ou tester un sous-ensemble ciblé)
- **Total estimé :** **~10 à 12 min** pour upgrader les 3 catégories prioritaires (`units`, `buildings`, `terrainart`) !

---

## 9. Mini-test Architecture (`Nomos8kDAT` / `Nomos2 HQ DAT2`) & Matrice complète finale

Résultats consolidés après la 3e passe dans [feedback.json](file:///Volumes/Dev/WC3_Work/AI_Upscale_Tools/review/feedback.json) :
- **`altarofkings` (`buildings\`)** : **`m1usv2lite`** gagnant (*les Nomos ajoutent des artefacts dans les zones blanches*).
- **`ashenrocks` (`textures\`)** : **`m1usv2lite`** gagnant (*trop d'artefacts sur les Nomos*).
- **`cavebrick` (`terrainart\`)** : **`m1nomos8kdat`** légèrement devant `m1usv2lite` (*petit lissage agréable*).
- **`cathedral` (`doodads\`)** : **`m1nomos8kdat`** gagnant (*les zones détaillées n'ont pas d'artefact*).

### Matrice finale recommandée pour `upscaled_hybrid_v2/` (5 558 textures)
| Dossier WC3 | Nb `.blp` | Pipeline retenu | Notes techniques |
| :--- | :---: | :--- | :--- |
| **`units\`** | 315 | **`m1sdusv2lite`** (`1x-ITF-SkinDiffDetail` → `4x-UltraSharpV2_Lite`) | Meilleur rendu peau/visages/unités. |
| **`buildings\`** | 114 | **`m1usv2lite`** (`4x-UltraSharpV2_Lite`) | Évite les artefacts Nomos sur les zones claires. |
| **`terrainart\`** | 159 | **`m1usv2lite`** *(option : `m1nomos8kdat` sur `*brick*`/`*stone*`)* | Rapide, propre sur herbe et sols. |
| **`textures\`** | 649 | **`m1usv2lite`** (`4x-UltraSharpV2_Lite`) | Meilleur sur roches et surfaces générales. |
| **`doodads\`** | 344 | **`m1ultrasharp`** *(arbres `*tree*`)* + **`m1nomos8kdat`** *(bâtiments/décors)* | Combine la force d'`UltraSharp` sur l'écorce et de `Nomos8kDAT` sur les détails architecturaux. |
| **`sharedmodels\`** | 10 | **`m1sdusv2lite`** | Netteté et texture sur `rootsbuild`. |
| **`environment\`** | 5 | **`m1sdusv2lite`** | Rapide et propre sur `lordaeronsky`. |
| **`replaceabletextures\`** | 2 784 | **`m1texdat2`** *(sur `btn*`/`disbtn*`/`pasbtn*`)* + **`m1usv2lite`** *(reste)* | `m1texdat2` est « parfait » et rapide (~0.87 s) sur les icônes `64×64`. |
| **`ui\`** | 1 430 | **`m1skindetail`** *(ou `m1usv2lite`)* | **Fix auto alpha** : si `alpha.max() == 0` (cas `alliance-gold.blp`), forcer `alpha = 255`. |

**Temps total estimé (Mac M1 Pro, staging SSD local) :** **~1 h 10 à 1 h 30** sans écraser `upscaled_m1ultrasharp/`.

---

## 10. Matrice finale « Qualité Max » validée (après Vague DRCT-L / IllustrationJaNai / SkinDetail)

Découverte majeure de la 4e passe ([feedback.json](file:///Volumes/Dev/WC3_Work/AI_Upscale_Tools/review/feedback.json)) : le pré-filtre **`1x-ITF-SkinDiffDetail-Lite-v1`** améliore nettement presque toutes les familles (`TextureDAT2_otf`, `UltraSharpV2`, `UltraSharpV2_Lite`, `Nomos8kDAT`) !

| Dossier WC3 | Nb `.blp` | Pipeline final retenu | Assets validés |
| :--- | :---: | :--- | :--- |
| **`units\`** | 315 | **`m1sdtexdat2`** *(par défaut)* / option `m1sdusv2lite` sur peau/poils/cheveux | `footman`, `acolyte` (`sdtexdat2`) ; `grunt`, `sentinel` (`sdusv2lite`) |
| **`buildings\`** | 114 | **`m1sdusv2`** (`1x-ITF-SkinDiffDetail` → `4x-UltraSharpV2` DAT2) | `altarofkings` *(mieux que `usv2lite`, sans artefacts blancs de `drctl`)* |
| **`terrainart\`** | 159 | **`m1sdtexdat2`** *(briques/pierre `*brick*`, `*stone*`, `*tile*`, `*cliff*`, `*rock*`)* + **`m1usv2lite`** *(herbe/sol)* | `cavebrick` (`sdtexdat2`), `ashengrass` (`usv2lite`) |
| **`textures\`** | 649 | **`m1usv2lite`** (`4x-UltraSharpV2_Lite`) | `ashenrocks` |
| **`doodads\`** | 344 | **`m1ultrasharp`** *(arbres `*tree*`)* + **`m1sdtexdat2`** *(structures/décors)* | `ashentree` (`ultrasharp`), `cathedral` (`sdtexdat2`) |
| **`sharedmodels\`** | 10 | **`m1sdusv2lite`** (`1x-ITF-SkinDiffDetail` → `4x-UltraSharpV2_Lite`) | `rootsbuild` |
| **`environment\`** | 5 | **`m1sdusv2lite`** (`1x-ITF-SkinDiffDetail` → `4x-UltraSharpV2_Lite`) | `lordaeronsky` |
| **`replaceabletextures\`** | 2 784 | **`m1sdtexdat2`** *(icônes `btn*`/`disbtn*`/`pasbtn*`)* + **`m1usv2lite`** *(reste)* | `btnacolyte` *(« parfait »)* |
| **`ui\`** | 1 430 | **`m1illustdat2`** (`4x_IllustrationJaNai_V1_DAT2_190k`) + **fix auto `alpha.max() == 0` → `255`** | `uigold` *(plus net)* |

### Points techniques pour `m1_batch_hybrid_v2.py`
- **Destination :** `AI_Upscale_Tools/upscaled_hybrid_v2/` *(garde `upscaled_m1ultrasharp/` intact)*.
- **Staging local :** `~/wc3_m1_staging/` puis copie vers le NAS.
- **Reprise sur incident :** ignore les fichiers déjà générés (`--resume` par défaut).
- **Alpha propre :** si `alpha.max() == 0` (cas `ui/alliance-gold.blp`), forcer `alpha = 255` ; sinon réinjection bicubique intacte de l'alpha original.
- **Temps estimé total (M1 Pro, sans limite de vitesse) :** **~2 h 30 à 4 h** (très raisonnable, majoritairement grâce aux modèles `DAT2` sur `buildings\`, `doodads\`, `ui\`, `units\` et les icônes `BTN` rapides).



