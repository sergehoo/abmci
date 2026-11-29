#!/usr/bin/env bash
# Mise en service de la salle intégrée (LiveKit) en production — idempotent, rejouable.
# À lancer SUR LE SERVEUR (root), depuis le dossier du dépôt (monté en /app), APRÈS avoir créé chez l'hébergeur DNS
# deux enregistrements A vers l'IP publique du serveur : salons.abmci.com et turn.abmci.com.
#   bash scripts/deploy_livekit_prod.sh
# Secrets générés sur le serveur et écrits dans .env, jamais affichés. Rien n'est modifié si une vérification échoue.
set -euo pipefail

DOMAINE="${DOMAINE:-https://administration.abmci.com}"
OVERLAY="deploy/livekit/docker-compose.livekit.yml"

etape() { printf '\n\033[1;34m== %s\033[0m\n' "$*"; }
ok() { printf '\033[1;32m[OK]\033[0m %s\n' "$*"; }
ko() { printf '\033[1;31m[ÉCHEC]\033[0m %s\n' "$*"; exit 1; }
a_valeur() { grep -qE "^$1=.+" .env; }  # présence d'une variable sans afficher sa valeur

[ -f .env ] && [ -f docker-compose.yml ] && [ -f "$OVERLAY" ] || ko "Lancer depuis le dossier du dépôt à jour (branche main)."

etape "1. DNS"
IP_SERVEUR="$(curl -4 -fsS https://api.ipify.org || true)"
for h in salons.abmci.com turn.abmci.com; do
  ip="$(getent ahostsv4 "$h" | awk 'NR==1 {print $1}')"
  [ -n "$ip" ] || ko "$h ne se résout pas : créer l'enregistrement A vers ${IP_SERVEUR:-l’IP du serveur}, attendre la propagation, relancer."
  [ -z "$IP_SERVEUR" ] || [ "$ip" = "$IP_SERVEUR" ] || ko "$h pointe vers $ip au lieu de $IP_SERVEUR."
  ok "$h → $ip"
done

etape "2. Secrets et variables (.env)"
cp -p .env ".env.avant_livekit_$(date +%F_%H%M%S)"
sed -i -E '/^(LIVEKIT_URL|LIVEKIT_API_KEY|LIVEKIT_API_SECRET|COMPOSE_FILE)=$/d' .env  # définitions vides seulement
a_valeur LIVEKIT_API_KEY || echo "LIVEKIT_API_KEY=API$(openssl rand -hex 6)" >> .env
a_valeur LIVEKIT_API_SECRET || echo "LIVEKIT_API_SECRET=$(openssl rand -hex 24)" >> .env
a_valeur LIVEKIT_URL || echo "LIVEKIT_URL=wss://salons.abmci.com" >> .env
# Toutes les commandes « docker compose » incluent désormais LiveKit (mises à jour courantes comprises)
a_valeur COMPOSE_FILE || echo "COMPOSE_FILE=docker-compose.yml:$OVERLAY" >> .env
ok "LIVEKIT_API_KEY, LIVEKIT_API_SECRET, LIVEKIT_URL et COMPOSE_FILE présents (valeurs non affichées ; copie de .env gardée)"

etape "3. Noyau : tampons UDP"
echo "net.core.rmem_max=5000000" > /etc/sysctl.d/99-livekit.conf
echo "net.core.wmem_max=5000000" >> /etc/sysctl.d/99-livekit.conf
sysctl -q -p /etc/sysctl.d/99-livekit.conf && ok "rmem_max / wmem_max = 5 000 000"

etape "4. Pare-feu"
if command -v ufw >/dev/null && ufw status | grep -q "Status: active"; then
  ufw allow 7881/tcp >/dev/null && ufw allow 7882/udp >/dev/null && ufw allow 3478/udp >/dev/null \
    && ufw allow 30000:30099/udp >/dev/null && ok "ufw : 7881/tcp, 7882/udp, 3478/udp, 30000-30099/udp ouverts"
else
  echo "ufw inactif : vérifier aussi le pare-feu du panneau de l'hébergeur (mêmes ports)."
fi

etape "5. Démarrage de LiveKit et rechargement de Django / Celery"
docker compose -f docker-compose.yml -f "$OVERLAY" up -d abmcilivekit
docker compose -f docker-compose.yml -f "$OVERLAY" up -d --force-recreate abmciweb celery celery-beat
ok "LiveKit démarré ; web et Celery relancés avec les variables LIVEKIT_*"

etape "6. Contrôles"
sleep 8
docker ps --filter name=abmcilivekit --format '{{.Status}}' | grep -q "^Up" || ko "abmcilivekit ne tourne pas : docker logs --tail 50 abmcilivekit"
for i in $(seq 1 30); do curl -fsS -o /dev/null https://salons.abmci.com/ && break; sleep 4; done
curl -fsS https://salons.abmci.com/ >/dev/null && ok "wss://salons.abmci.com joignable (certificat valide)" \
  || ko "salons.abmci.com injoignable en HTTPS (certificat Let's Encrypt, routeur Traefik) : docker logs traefik"
for i in $(seq 1 30); do curl -fsS -o /dev/null "$DOMAINE/healthz/profond" && break; sleep 4; done
docker compose exec -T abmciweb python manage.py shell -c '
from spiritualite import livekit
print("Django : salle intégrée configurée" if livekit.configure() else "Django : configuration LIVEKIT incomplète")
try:
    livekit.service("ListParticipants", "controle-deploiement", {"room": "controle-deploiement"})
    print("API LiveKit : OK")
except livekit.ServiceIndisponible as e:
    code = getattr(e.__cause__, "code", None)
    print("API LiveKit : joignable et authentifiée" if code == 404 else f"API LiveKit : ÉCHEC ({e} ; code {code})")
'
echo
echo "Dans la console : Événements → Salons de prière ; le message « Salle intégrée non configurée » doit disparaître."
echo "Retour arrière : docker compose -f docker-compose.yml -f $OVERLAY stop abmcilivekit (et retirer LIVEKIT_URL de .env)."
