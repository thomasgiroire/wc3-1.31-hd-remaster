#!/usr/bin/env bash
set -euo pipefail

WC3_DIR="/Applications/Warcraft III"
MANIFEST="${HOME}/.wc3_active_mods_manifest.txt"

if [[ ! -f "$MANIFEST" ]]; then
  echo "Manifeste introuvable : $MANIFEST"
  exit 1
fi

removed=0
while IFS= read -r rel_path; do
  [[ -z "$rel_path" ]] && continue
  target="$WC3_DIR/$rel_path"
  if [[ -f "$target" ]]; then
    rm -f "$target"
    ((removed++)) || true
  fi
done < "$MANIFEST"

# Nettoie uniquement les dossiers devenus vides dans le répertoire du jeu
find "$WC3_DIR" -depth -type d -empty -delete 2>/dev/null || true

rm -f "$MANIFEST"
echo "Désinstallation terminée : $removed fichiers supprimés."
