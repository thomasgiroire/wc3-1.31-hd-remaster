#!/usr/bin/env python3
"""Guided one-command setup & full build script for Warcraft III (1.31.1) HD Remaster.

Zero external dependencies (Python stdlib only) so it can be run before creating the venv.
Lets the user select the game directory, working directory, mods output directory, Python
virtualenv and AI weights directory, prepares all folders, guides CascView extraction,
checks prerequisites, runs the full texture pipeline (BLP -> PNG -> HybridV2 -> V3 Relief
-> Terrain V3 -> BLP1), and guides activation up to the first HD launch.

Usage:
    python3 AI_Upscale_Tools/setup_and_build.py
    python3 AI_Upscale_Tools/setup_and_build.py --dry-run
    python3 AI_Upscale_Tools/setup_and_build.py --init-only
    python3 AI_Upscale_Tools/setup_and_build.py --work-dir /path/to/work --wc3-dir "/path/to/Warcraft III"
    python3 AI_Upscale_Tools/setup_and_build.py --yes --skip-terrain-v3
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
from pathlib import Path

AI_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_DIR.parent

DEFAULT_WORK_DIR = REPO_ROOT / "AI_Upscale_Tools"
DEFAULT_MODS_DIR = REPO_ROOT / "HD_Mods"
DEFAULT_VENV = REPO_ROOT / ".venv"


def default_wc3_dir() -> Path:
    if platform.system() == "Darwin":
        return Path("/Applications/Warcraft III")
    if platform.system() == "Windows":
        return Path(r"C:\Games\Warcraft III")
    return Path.home() / "Warcraft III"


REQUIRED_BLP_CATEGORIES = (
    "buildings",
    "doodads",
    "environment",
    "replaceabletextures",
    "sharedmodels",
    "terrainart",
    "textures",
    "ui",
    "units",
)

REQUIRED_PACKAGES = (
    ("torch", "torch"),
    ("spandrel", "spandrel"),
    ("diffusers", "diffusers"),
    ("transformers", "transformers"),
    ("accelerate", "accelerate"),
    ("cv2", "opencv-python"),
    ("PIL", "Pillow"),
    ("numpy", "numpy"),
)

REQUIRED_WEIGHTS_BASE = (
    "4x-UltraSharp.pth",
    "4x-UltraSharpV2_Lite.safetensors",
    "4x-UltraSharpV2.safetensors",
    "1x-ITF-SkinDiffDetail-Lite-v1.pth",
    "4xTextureDAT2_otf.safetensors",
    "4x_IllustrationJaNai_V1_DAT2_190k.pth",
)

REQUIRED_WEIGHTS_TERRAIN = ("4x-PBRify_UpscalerV4.pth",)


def venv_python(venv_dir: Path) -> Path:
    if platform.system() == "Windows":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def banner(step: int, total: int, title: str) -> None:
    line = "=" * 68
    print(f"\n{line}\n[{step}/{total}] {title}\n{line}")


def prompt_path(label: str, default: Path, interactive: bool) -> Path:
    if not interactive:
        return default.expanduser().resolve()
    try:
        raw = input(f"  {label} [{default}] : ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nInterrompu.")
        raise SystemExit(130)
    chosen = Path(raw).expanduser() if raw else default
    return chosen.resolve()


def prompt_continue(msg: str, auto_yes: bool, dry_run: bool) -> bool:
    if dry_run or auto_yes:
        return True
    try:
        ans = input(f"\n{msg} [Entrée = continuer / q = quitter] : ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        print("\nInterrompu.")
        return False
    return ans not in ("q", "quit", "n", "no")


def run_cmd(cmd: list[str], dry_run: bool, label: str, extra_env: dict[str, str] | None = None) -> int:
    printable = " ".join(f'"{c}"' if " " in c else c for c in cmd)
    print(f"\n>>> {label}\n    $ {printable}", flush=True)
    if dry_run:
        return 0
    env = os.environ.copy()
    env.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    if extra_env:
        env.update(extra_env)
    res = subprocess.run(cmd, cwd=str(REPO_ROOT), env=env)
    if res.returncode != 0:
        print(f"\n[ERREUR] Commande échouée (code {res.returncode}).")
    return res.returncode


def count_blp_files(extracted_dir: Path) -> tuple[int, dict[str, int]]:
    if not extracted_dir.is_dir():
        return 0, {}
    per_cat: dict[str, int] = {}
    total = 0
    for cat in REQUIRED_BLP_CATEGORIES:
        d = extracted_dir / cat
        if d.is_dir():
            cnt = sum(1 for p in d.rglob("*") if p.is_file() and p.suffix.lower() == ".blp")
            per_cat[cat] = cnt
            total += cnt
    if total == 0:
        total = sum(1 for p in extracted_dir.rglob("*") if p.is_file() and p.suffix.lower() == ".blp")
    return total, per_cat


def check_packages(py_exe: Path) -> list[str]:
    if not py_exe.is_file():
        return [pip_name for _, pip_name in REQUIRED_PACKAGES]
    check_code = (
        "import importlib, json; "
        f"mods = {[m for m, _ in REQUIRED_PACKAGES]!r}; "
        "missing = []; "
        "\nfor m in mods:\n"
        "    try: importlib.import_module(m)\n"
        "    except Exception: missing.append(m)\n"
        "print(json.dumps(missing))"
    )
    res = subprocess.run([str(py_exe), "-c", check_code], capture_output=True, text=True)
    if res.returncode != 0:
        return [pip_name for _, pip_name in REQUIRED_PACKAGES]
    missing_mods = set(json.loads(res.stdout.strip() or "[]"))
    return [pip_name for mod, pip_name in REQUIRED_PACKAGES if mod in missing_mods]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Assistant guidé : choix des dossiers, extraction CascView, upscale complet et activation HD."
    )
    parser.add_argument("--work-dir", type=Path, default=None, help="Répertoire de travail (défaut: ./AI_Upscale_Tools)")
    parser.add_argument("--mods-dir", type=Path, default=None, help="Répertoire de sortie des packs HD (défaut: ./HD_Mods)")
    parser.add_argument("--venv", type=Path, default=None, help="Chemin du virtualenv Python (défaut: ./.venv)")
    parser.add_argument("--weights-dir", type=Path, default=None, help="Répertoire des poids IA (défaut: <work-dir>/weights)")
    parser.add_argument("--wc3-dir", type=Path, default=None, help="Répertoire d'installation Warcraft III 1.31.1")
    parser.add_argument("--v3-preset", choices=["soft", "med"], default="med", help="Preset relief/cavité V3 (défaut: med)")
    parser.add_argument("--skip-terrain-v3", action="store_true", help="Ignorer la passe diffusion Terrain V3")
    parser.add_argument("--init-only", action="store_true", help="Créer les dossiers + vérifier prérequis puis s'arrêter")
    parser.add_argument("--dry-run", action="store_true", help="Afficher le plan complet sans créer ni exécuter")
    parser.add_argument("--yes", action="store_true", help="Ne pas demander de confirmation entre les étapes")
    args = parser.parse_args()

    total_steps = 8 if not args.skip_terrain_v3 else 7
    interactive = not args.yes and not args.dry_run
    is_mac = platform.system() == "Darwin"
    is_win = platform.system() == "Windows"

    print("Warcraft III (1.31.1) — Assistant de génération du pack HD complet")
    print(f"Dépôt : {REPO_ROOT}")
    print(f"OS    : {platform.system()} ({platform.machine()})")
    if args.dry_run:
        print("Mode  : DRY-RUN (aucune modification, aucune exécution)")

    # ------------------------------------------------------------------
    # Interactive directory selection (skipped if CLI flag passed or --yes / --dry-run)
    # ------------------------------------------------------------------
    if interactive:
        print("\nConfiguration des répertoires (appuyez sur Entrée pour accepter la valeur par défaut) :")

    work_dir = args.work_dir.expanduser().resolve() if args.work_dir else prompt_path(
        "Répertoire de travail", DEFAULT_WORK_DIR, interactive
    )
    mods_dir = args.mods_dir.expanduser().resolve() if args.mods_dir else prompt_path(
        "Répertoire des packs HD", DEFAULT_MODS_DIR, interactive
    )
    venv_dir = args.venv.expanduser().resolve() if args.venv else prompt_path(
        "Virtualenv Python", DEFAULT_VENV, interactive
    )
    weights_dir = args.weights_dir.expanduser().resolve() if args.weights_dir else prompt_path(
        "Répertoire des poids IA", work_dir / "weights", interactive
    )
    wc3_dir = args.wc3_dir.expanduser().resolve() if args.wc3_dir else prompt_path(
        "Installation Warcraft III 1.31.1", default_wc3_dir(), interactive
    )

    py_exe = venv_python(venv_dir)
    extracted_dir = work_dir / "extracted_blp"
    staging_dir = work_dir / "staging"
    extracted_png_dir = staging_dir / "extracted_png"
    stage_v2_dir = staging_dir / "upscaled_hybrid_v2"
    out_v2_dir = work_dir / "upscaled_hybrid_v2"
    out_v3_dir = work_dir / "upscaled_hybrid_v3_relief"
    blp_v2_dir = mods_dir / "Custom_AI_HybridV2"
    blp_v3_dir = mods_dir / "Custom_AI_HybridV3_Relief"
    listfile = work_dir / "wc3_paths.txt"
    extra_env = {"WC3_WEIGHTS_DIR": str(weights_dir)}

    print("\nRépertoires sélectionnés :")
    print(f"  - Travail  : {work_dir}")
    print(f"  - Mods HD  : {mods_dir}")
    print(f"  - Venv     : {venv_dir}")
    print(f"  - Poids IA : {weights_dir}")
    print(f"  - Jeu WC3  : {wc3_dir}")

    # ------------------------------------------------------------------
    # Step 1: Prepare working directories
    # ------------------------------------------------------------------
    banner(1, total_steps, "Préparation des dossiers de travail")
    all_dirs = [
        extracted_dir,
        extracted_png_dir,
        stage_v2_dir,
        out_v2_dir,
        out_v3_dir,
        blp_v2_dir,
        blp_v3_dir,
        mods_dir / "Custom_3D_HybridV2",
        mods_dir / "Custom_FX_Particles",
        mods_dir / "Custom_HD_Movies" / "movies",
        weights_dir,
    ]
    for d in all_dirs:
        if args.dry_run:
            state = "existe déjà" if d.is_dir() else "à créer"
        else:
            existed = d.is_dir()
            d.mkdir(parents=True, exist_ok=True)
            state = "OK (existant)" if existed else "créé"
        print(f"  - {d}  [{state}]")

    # ------------------------------------------------------------------
    # Step 2: Guide CascView extraction
    # ------------------------------------------------------------------
    banner(2, total_steps, "Guide d'extraction des textures originales (CascView)")
    blp_total, per_cat = count_blp_files(extracted_dir)
    print(f"Fichiers .blp détectés dans {extracted_dir} : {blp_total}")
    if per_cat:
        print("  Détail :", ", ".join(f"{k}={v}" for k, v in per_cat.items()))

    if blp_total < 100:
        print(
            "\nAction requise (une seule fois, ~2 min) :\n"
            f"  1. Ouvrez **CascView** et chargez votre installation **Warcraft III 1.31.1**\n"
            f"     (Open Storage -> {wc3_dir}, préfixe `war3.w3mod`).\n"
            "  2. Extrayez les dossiers suivants dans :\n"
            f"     {extracted_dir}\n"
            f"     Dossiers : {', '.join(REQUIRED_BLP_CATEGORIES)}\n"
            "  3. (Recommandé pour le remapping imbriqué) Exportez la liste des chemins CASC\n"
            f"     dans : {listfile}\n"
            "     (Sans ce fichier, le script utilisera l'option `--no-remap`.)\n"
            "  Note : ~5 810 fichiers .blp (~186 Mo) sont attendus pour une installation 1.31.1 complète."
        )
        if not args.init_only and interactive:
            if not prompt_continue("Une fois l'extraction CascView terminée", False, False):
                print("Relancez simplement cette commande lorsque l'extraction sera prête.")
                return 0
            blp_total, _ = count_blp_files(extracted_dir)
            print(f"Re-vérification : {blp_total} fichiers .blp détectés.")
            if blp_total == 0:
                print("[ARRÊT] Aucun fichier .blp trouvé. Extrayez d'abord les assets avec CascView.")
                return 1
    else:
        print("  Extraction CascView déjà présente, étape validée.")

    # ------------------------------------------------------------------
    # Step 3: Check Python venv & AI model weights
    # ------------------------------------------------------------------
    banner(3, total_steps, "Vérification du virtualenv Python & des poids IA")
    missing_pkgs = check_packages(py_exe)
    req_weights = list(REQUIRED_WEIGHTS_BASE) + ([] if args.skip_terrain_v3 else list(REQUIRED_WEIGHTS_TERRAIN))
    missing_weights = [w for w in req_weights if not (weights_dir / w).is_file()]

    if not py_exe.is_file():
        print(f"  [MANQUANT] Virtualenv introuvable : {venv_dir}")
        print(f"    -> python3 -m venv \"{venv_dir}\"")
    else:
        print(f"  [OK] Python : {py_exe}")

    if missing_pkgs:
        print(f"  [MANQUANT] Paquets Python : {', '.join(missing_pkgs)}")
        pip_exe = venv_dir / ("Scripts/pip.exe" if is_win else "bin/pip")
        print(f"    -> \"{pip_exe}\" install {' '.join(missing_pkgs)}")
    else:
        print("  [OK] Tous les paquets Python requis sont installés.")

    if missing_weights:
        print(f"  [MANQUANT] Poids IA dans {weights_dir} :")
        for w in missing_weights:
            print(f"    - {w}")
        print("    (Téléchargeables depuis OpenModelDB / GitHub Kim2091-Models)")
    else:
        print(f"  [OK] Tous les poids IA requis sont présents dans {weights_dir}.")

    if not args.skip_terrain_v3:
        print("  [INFO] Les poids Diffusion (Lykon/dreamshaper-8 & control_v11f1e_sd15_tile) seront")
        print("         téléchargés automatiquement depuis HuggingFace Hub au lancement de Terrain V3.")

    if args.init_only:
        print("\n--init-only terminé. Relancez sans --init-only une fois les prérequis prêts.")
        return 0

    if not args.dry_run and (not py_exe.is_file() or missing_pkgs or missing_weights):
        print("\n[ARRÊT] Installez les prérequis manquants ci-dessus, puis relancez la commande.")
        return 1

    # ------------------------------------------------------------------
    # Step 4: Decode BLP -> PNG
    # ------------------------------------------------------------------
    banner(4, total_steps, "Décodage des textures .blp → .png")
    cmd_extract = [
        str(py_exe),
        str(AI_DIR / "extract_blp_to_png.py"),
        "--src", str(extracted_dir),
        "--dst", str(extracted_png_dir),
    ]
    if run_cmd(cmd_extract, args.dry_run, "Extraction BLP → PNG", extra_env) != 0:
        return 1

    # ------------------------------------------------------------------
    # Step 5: HybridV2 upscale + BLP1 V2 conversion
    # ------------------------------------------------------------------
    banner(5, total_steps, "Upscale IA Hybride V2 + Reconversion BLP1 V2")
    print("  Reprise automatique activée (les fichiers déjà générés sont ignorés).")
    if not prompt_continue("Lancer l'upscale IA Hybride V2 ?", args.yes, args.dry_run):
        return 0

    cmd_v2 = [
        str(py_exe),
        str(AI_DIR / "m1_batch_hybrid_v2.py"),
        "--in-dir", str(extracted_png_dir),
        "--stage-dir", str(stage_v2_dir),
        "--out-dir", str(out_v2_dir),
    ]
    if run_cmd(cmd_v2, args.dry_run, "Upscale IA HybridV2", extra_env) != 0:
        return 1

    cmd_blp_v2 = [
        str(py_exe),
        str(AI_DIR / "batch_png_to_blp1.py"),
        "--src", str(out_v2_dir),
        "--dst", str(blp_v2_dir),
        "--orig-blp-dir", str(extracted_dir),
    ]
    if listfile.is_file():
        cmd_blp_v2 += ["--listfile", str(listfile)]
    else:
        print(f"  [INFO] {listfile.name} absent -> utilisation de --no-remap.")
        cmd_blp_v2.append("--no-remap")
    if run_cmd(cmd_blp_v2, args.dry_run, "Conversion PNG → BLP1 (HybridV2)", extra_env) != 0:
        return 1

    # ------------------------------------------------------------------
    # Step 6: V3 Cavity / Relief pass + BLP1 V3 pack
    # ------------------------------------------------------------------
    banner(6, total_steps, f"Passe Relief / Cavité V3 (preset={args.v3_preset}) + Pack BLP1 V3")
    cmd_v3 = [
        str(py_exe),
        str(AI_DIR / "v3_cavity_relief.py"),
        "--src", str(out_v2_dir),
        "--dst", str(out_v3_dir),
        "--preset", args.v3_preset,
    ]
    if run_cmd(cmd_v3, args.dry_run, "Relief / Cavité V3", extra_env) != 0:
        return 1

    cmd_blp_v3 = [
        str(py_exe),
        str(AI_DIR / "build_v3_blp1_pack.py"),
        "--v3-png", str(out_v3_dir),
        "--v2-blp", str(blp_v2_dir),
        "--v3-blp", str(blp_v3_dir),
        "--orig-blp", str(extracted_dir),
    ]
    if run_cmd(cmd_blp_v3, args.dry_run, "Construction du pack BLP1 V3", extra_env) != 0:
        return 1

    # ------------------------------------------------------------------
    # Step 7 (optional): Terrain V3 (PBRify V4 + DreamShaper-8 Tile)
    # ------------------------------------------------------------------
    last_step = total_steps
    if not args.skip_terrain_v3:
        banner(7, total_steps, "Passe Terrain V3 (PBRify V4 + DreamShaper-8 ControlNet Tile)")
        cmd_terrain = [
            str(py_exe),
            str(AI_DIR / "m1_batch_terrain_v3.py"),
            "--phase", "all",
            "--in-dir", str(extracted_png_dir),
            "--sr-dir", str(staging_dir / "upscaled_terrain_v3_sr"),
            "--final-dir", str(staging_dir / "upscaled_terrain_v3_final"),
            "--deploy-on-finish",
        ]
        if run_cmd(cmd_terrain, args.dry_run, "Terrain V3 (167 textures)", extra_env) != 0:
            return 1

    # ------------------------------------------------------------------
    # Final Step: Activate HD mode & first game launch checklist
    # ------------------------------------------------------------------
    banner(last_step, total_steps, "Activation du mode HD & 1er lancement du jeu")
    if not wc3_dir.is_dir():
        print(f"  [INFO] Dossier du jeu non trouvé à l'emplacement indiqué : {wc3_dir}")
    if is_mac:
        print("1. (Recommandé sur macOS) Corriger le gel à la fermeture :")
        print("     python3 mac_quit_fix/patch_libclientsdk.py")
        print("2. Activer le mode HD Full :")
        switcher = REPO_ROOT / "HD_Mods" / "switch_mods_mac.sh"
        print(f'     WC3_DIR="{wc3_dir}" ./HD_Mods/switch_mods_mac.sh hd')
        if not args.dry_run and switcher.is_file() and wc3_dir.is_dir() and prompt_continue("Activer le mode HD maintenant ?", args.yes, False):
            env = os.environ.copy()
            env["WC3_DIR"] = str(wc3_dir)
            subprocess.run(["bash", str(switcher), "hd"], cwd=str(REPO_ROOT), env=env)
    elif is_win:
        print("1. Activer le mode HD Full (PowerShell) :")
        print(r"     .\HD_Mods\Switch-Mode.ps1 -Mode hd")
        print("2. (Pour revenir au jeu original SD) :")
        print(r"     .\HD_Mods\Switch-Mode.ps1 -Mode sd")
    else:
        print(f"Activez les packs générés dans `{blp_v3_dir}` vers `{wc3_dir / 'war3.w3mod'}`.")

    print(
        "\nBonus optionnels :\n"
        "  - Cinématiques HD : voir AI_Upscale_Tools/UPSCALING_MOVIES_GUIDE.md\n"
        "  - Revue visuelle  : REVIEW_DIR=./AI_Upscale_Tools/review PORT=8787 python3 AI_Upscale_Tools/review_docker/server.py\n"
        "\nBon jeu sur Warcraft III 1.31.1 Remaster HD !"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
