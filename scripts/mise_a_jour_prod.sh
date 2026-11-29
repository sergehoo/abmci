#!/usr/bin/env bash
# Mise à jour courante de la production vers une branche (par défaut : main).
# À lancer SUR LE SERVEUR, depuis le dossier du dépôt (monté en /app) :
#   bash scripts/mise_a_jour_prod.sh            # branche main
#   bash scripts/mise_a_jour_prod.sh v2/lot10   # autre branche
# Étapes : point de retour + sauvegarde de la base, mise à jour git (avance rapide uniquement), fronts, reconstruction
# et redémarrage (migrations et collectstatic par l'entrypoint), contrôles. Aucun secret affiché ; arrêt au moindre
# conflit, sans rien écraser.
set -euo pipefail

CIBLE="${1:-main}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/backups/abmci}"
DOMAINE="${DOMAINE:-https://administration.abmci.com}"
STAMP="$(date +%F_%H%M%S)"

etape() { printf '\n\033[1;34m== %s\033[0m\n' "$*"; }
ok() { printf '\033[1;32m[OK]\033[0m %s\n' "$*"; }
ko() { printf '\033[1;31m[ÉCHEC]\033[0m %s\n' "$*"; exit 1; }

[ -f .env ] && [ -f docker-compose.yml ] || ko "Lancer depuis le dossier du dépôt (avec .env et docker-compose.yml)."

etape "1. Point de retour et sauvegarde de la base"
mkdir -p "$BACKUP_DIR" && chmod 700 "$BACKUP_DIR"
git rev-parse HEAD > "$BACKUP_DIR/commit_avant_$STAMP.txt"
ok "Commit actuel : $(git rev-parse --short HEAD) (noté dans $BACKUP_DIR)"
docker exec abmcidb sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > "$BACKUP_DIR/abmci_$STAMP.dump"
docker exec -i abmcidb pg_restore --list < "$BACKUP_DIR/abmci_$STAMP.dump" > /dev/null
ok "Dump vérifié : $BACKUP_DIR/abmci_$STAMP.dump ($(du -h "$BACKUP_DIR/abmci_$STAMP.dump" | cut -f1))"

etape "2. Code : $CIBLE (avance rapide uniquement)"
git fetch origin --prune
if git show-ref --verify --quiet "refs/heads/$CIBLE"; then
  git checkout "$CIBLE" || ko "Changement de branche refusé (fichiers modifiés sur le serveur) : voir « git status »."
else
  git checkout -b "$CIBLE" "origin/$CIBLE" || ko "Changement de branche refusé (fichiers modifiés sur le serveur) : voir « git status »."
fi
git merge --ff-only "origin/$CIBLE" || ko "Avance rapide impossible : la copie du serveur a divergé. Rien n'a été écrasé."
ok "Déployé : $(git log --oneline -1)"

etape "3. Fronts (console et portail) : compilation Vite"
# Le Dockerfile ne compile pas les fronts : Django sert console-web/dist et portail-web/dist (relus à chaque requête)
for app in console-web portail-web; do
  docker run --rm -v "$PWD/$app":/app -w /app node:22-alpine sh -c "npm ci --no-audit --no-fund --loglevel=error && npm run build" \
    > "/tmp/build_$app.log" 2>&1 || ko "Compilation de $app en échec : voir /tmp/build_$app.log"
  ok "$app compilé : $(grep -oE 'assets/index-[^\"]+\.js' "$app/dist/index.html" | head -1)"
done

etape "4. Reconstruction et redémarrage"
docker compose up -d --build
ok "Conteneurs relancés"

etape "5. Contrôles"
for i in $(seq 1 30); do
  curl -fsS -o /dev/null "$DOMAINE/healthz/profond" && break
  sleep 4
done
curl -fsS "$DOMAINE/healthz/profond" > /dev/null && ok "healthz/profond" || ko "healthz/profond ne répond pas (docker compose logs --tail 80 abmciweb)"
[ "$(curl -s -o /dev/null -w '%{redirect_url}' "$DOMAINE/")" = "$DOMAINE/console/" ] && ok "Racine → console" \
  || echo "[ATTENTION] la racine ne redirige pas vers /console/"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$DOMAINE/api/v2/bible/versions/")" = "200" ] && ok "API publique (Bible)" \
  || echo "[ATTENTION] /api/v2/bible/versions/ ne répond pas 200"
echo
echo "Retour arrière : git checkout $(cat "$BACKUP_DIR/commit_avant_$STAMP.txt") && docker compose up -d --build"
