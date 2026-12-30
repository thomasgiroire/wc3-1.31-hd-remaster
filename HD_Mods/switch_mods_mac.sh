#!/usr/bin/env bash
set -euo pipefail

# Bascule macOS entre le mode Normal/SD (historique) et HD Full
# Usage: ./HD_Mods/switch_mods_mac.sh [sd|hd]

MODE="${1:-}"
WC3_DIR="${WC3_DIR:-/Applications/Warcraft III}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MANIFEST="${HOME}/.wc3_active_mods_manifest.txt"

# Packs inclus dans le mode HD Full (ordre d'application)
HD_PACKS=(
  "Custom_AI_HybridV3_Relief"
  "Custom_3D_HybridV2"
  "Custom_FX_Particles"
)

usage() {
  echo "Usage: $0 [sd|hd]"
  echo "  sd  : Mode normal / historique (retire tous les mods HD/3D/FX)"
  echo "  hd  : Mode HD Full (active textures HD + modèles 3D + particules FX)"
  exit 1
}

disable_mods() {
  if [[ ! -f "$MANIFEST" ]]; then
    echo "Aucun mod actif (manifeste absent : $MANIFEST)."
    return 0
  fi

  local removed=0
  while IFS= read -r rel_path; do
    [[ -z "$rel_path" ]] && continue
    local target="$WC3_DIR/$rel_path"
    if [[ -f "$target" ]]; then
      rm -f "$target"
      ((removed++)) || true
    fi
  done < "$MANIFEST"

  find "$WC3_DIR/war3.w3mod" -depth -type d -empty -delete 2>/dev/null || true
  rm -f "$MANIFEST"
  echo "Mode SD/Normal activé ($removed fichiers de mod retirés)."
}

enable_hd() {
  if [[ ! -d "$WC3_DIR" ]]; then
    echo "Erreur : dossier du jeu introuvable ($WC3_DIR)."
    echo "Définissez WC3_DIR=/chemin/vers/Warcraft III si nécessaire."
    exit 1
  fi

  disable_mods
  : > "$MANIFEST"

  local installed=0
  for pack in "${HD_PACKS[@]}"; do
    local pack_dir="$SCRIPT_DIR/$pack"
    if [[ ! -d "$pack_dir" ]]; then
      echo "Pack ignoré (absent) : $pack"
      continue
    fi
    echo "Installation de $pack..."
    while IFS= read -r -d '' src_file; do
      local rel_in_pack="${src_file#"$pack_dir"/}"
      # Ignore les masques d'ombre projetée au sol (le réencodage BLP1 JPEG assombrit tout le terrain)
      local rel_lower
      rel_lower="$(printf '%s' "$rel_in_pack" | tr '[:upper:]' '[:lower:]')"
      if [[ "$rel_lower" == replaceabletextures/shadows/* ]]; then
        continue
      fi
      local rel_target="war3.w3mod/$rel_in_pack"
      local dst_file="$WC3_DIR/$rel_target"
      mkdir -p "$(dirname "$dst_file")"
      cp -f "$src_file" "$dst_file"
      echo "$rel_target" >> "$MANIFEST"
      ((installed++)) || true
    done < <(find "$pack_dir" -type f -print0)
  done

  echo "Mode HD Full activé ($installed fichiers installés dans $WC3_DIR/war3.w3mod)."
}

case "$MODE" in
  sd|normal)
    disable_mods
    ;;
  hd|full)
    enable_hd
    ;;
  *)
    usage
    ;;
esac
