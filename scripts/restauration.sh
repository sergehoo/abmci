#!/usr/bin/env bash
# Restauration d'une sauvegarde dans une base CIBLE (jamais la production sans validation écrite).
#   bash scripts/restauration.sh <fichier.dump> <base_cible> --confirmer
# Refuse si la cible porte le nom de PRODUCTION_DB_NAME. Vérifie les sommes de contrôle si présentes.
set -euo pipefail
DUMP="${1:?fichier .dump requis}"; CIBLE="${2:?base cible requise}"
[ "${3:-}" = "--confirmer" ] || { echo "Ajoutez --confirmer : la base $CIBLE sera recréée."; exit 1; }
[ -n "${PRODUCTION_DB_NAME:-}" ] && [ "$CIBLE" = "$PRODUCTION_DB_NAME" ] && { echo "Refusé : cible = base de production."; exit 1; }
SOMMES="$(dirname "$DUMP")/sommes_$(basename "$DUMP" .dump | sed 's/^base_//').sha256"
[ -f "$SOMMES" ] && ( cd "$(dirname "$DUMP")" && shasum -a 256 -c "$(basename "$SOMMES")" --ignore-missing )
dropdb --if-exists "$CIBLE"
createdb "$CIBLE"
psql -q -d "$CIBLE" -c "CREATE EXTENSION IF NOT EXISTS postgis" >/dev/null
pg_restore --no-owner --no-privileges -d "$CIBLE" "$DUMP"
echo "Restauration terminée dans $CIBLE ($(psql -Atq -d "$CIBLE" -c 'select count(*) from django_migrations') migrations)"
