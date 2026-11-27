#!/usr/bin/env bash
# Sauvegarde vérifiée : base (pg_dump format custom), médias publics et privés.
#   PGHOST=… PGPORT=… PGUSER=… DB_NAME=… MEDIA_DIR=… PRIVATE_DIR=… bash scripts/sauvegarde.sh [dossier]
# Aucun secret affiché (mot de passe via PGPASSWORD ou ~/.pgpass). Conserve les 14 dernières sauvegardes.
set -euo pipefail
DEST="${1:-$HOME/backups/abmci}"
STAMP="$(date +%F_%H%M%S)"
: "${DB_NAME:?DB_NAME requis}"
mkdir -p "$DEST" && chmod 700 "$DEST"
pg_dump -Fc -d "$DB_NAME" -f "$DEST/base_$STAMP.dump"
pg_restore --list "$DEST/base_$STAMP.dump" > /dev/null           # vérification de lisibilité
[ -n "${MEDIA_DIR:-}" ] && [ -d "$MEDIA_DIR" ] && tar czf "$DEST/media_$STAMP.tgz" -C "$(dirname "$MEDIA_DIR")" "$(basename "$MEDIA_DIR")"
[ -n "${PRIVATE_DIR:-}" ] && [ -d "$PRIVATE_DIR" ] && tar czf "$DEST/prive_$STAMP.tgz" -C "$(dirname "$PRIVATE_DIR")" "$(basename "$PRIVATE_DIR")"
( cd "$DEST" && shasum -a 256 ./*_"$STAMP".* > "sommes_$STAMP.sha256" )
ls -1t "$DEST"/base_*.dump | tail -n +15 | while read -r ancien; do
  s="${ancien##*/base_}"; s="${s%.dump}"; rm -f "$DEST"/*_"$s".* ; done
echo "Sauvegarde $STAMP vérifiée dans $DEST"
