# Salons de prière 2.0 — infrastructure LiveKit (INN-12)

**État : prêt à déployer (configuration vérifiée au démarrage, 29/11/2026), non testé en charge sur le serveur cible.**
Mise en service : `bash scripts/deploy_livekit_prod.sh` sur le serveur, après création des deux enregistrements DNS.

## Architecture

| Élément | Rôle |
|---|---|
| Django | Droits (RBAC, visibilité, invitations, exclusions, mineurs), **jetons d'accès temporaires** (10 min, signés HS256 avec `LIVEKIT_API_SECRET`), modération via l'API RoomService, vérification des webhooks signés, Live Bible (Channels + Redis) |
| LiveKit (SFU) | Transport audio/vidéo WebRTC, salles créées à la volée, TURN intégré (UDP 3478, TLS 5349 derrière Traefik 443) |
| Traefik | TLS (Let's Encrypt) pour `wss://salons.abmci.com` ; passthrough SNI pour `turn.abmci.com` |
| Prometheus / Grafana | Métriques LiveKit sur le port 6789 (réseau interne) |

Les clients (application, portail) ne reçoivent jamais de secret : uniquement l'URL `wss://` et un jeton éphémère.

## Variables d'environnement (`.env`, hors dépôt)

```
LIVEKIT_URL=wss://salons.abmci.com
LIVEKIT_API_KEY=<identifiant généré>
LIVEKIT_API_SECRET=<secret de 32 caractères ou plus>
```

## Mise en service

1. **DNS** (panneau de l'hébergeur, zone `abmci.com`) : enregistrements A `salons` et `turn` → IP publique du serveur.
2. Sur le serveur, dans le dossier du dépôt à jour : `bash scripts/deploy_livekit_prod.sh`. Le script vérifie le DNS,
   génère clé et secret dans `.env` (jamais affichés, copie de `.env` gardée), ajoute `LIVEKIT_URL` et
   `COMPOSE_FILE` (toutes les commandes `docker compose` incluent alors LiveKit), relève les tampons UDP du noyau,
   ouvre les ports si `ufw` est actif, démarre LiveKit, relance le web et Celery puis contrôle HTTPS, Django et l'API.
3. Ports à ouvrir aussi dans le pare-feu du panneau de l'hébergeur s'il existe : 7881/tcp, 7882/udp, 3478/udp,
   30000-30099/udp (relais TURN, plage bornée et publiée).
4. Prometheus (facultatif) : cible `abmcilivekit:6789` dans `monitoring/prometheus.yml`.
5. Recette : console → Événements → Salons de prière (le message « Salle intégrée non configurée » disparaît), créer
   un salon intégré, rejoindre depuis deux appareils (Wi-Fi et 4G), vérifier audio, coupure de micro et fin de séance.

**Configuration** : elle est passée par la variable `LIVEKIT_CONFIG` dans `docker-compose.livekit.yml`, et non par un
fichier. LiveKit n'interprète pas les variables d'environnement dans son YAML : la référence `${LIVEKIT_API_KEY}` du
webhook restait littérale et le serveur s'arrêtait au démarrage (« api_key is required to use webhooks »). Docker
compose la remplace désormais à partir de `.env`. TURN/TLS : Traefik termine le TLS de `turn.abmci.com`
(`external_tls: true`), le relais utilise la plage UDP 30000-30099.

## Tests de charge (à exécuter sur l'infrastructure cible — **non exécutés**)

Outil officiel `lk` (livekit-cli), depuis une machine distincte :

```
# Palier 1 : 10 salons × 50 participants (500 utilisateurs), audio seul, 5 orateurs par salon
lk load-test --url $LIVEKIT_URL --api-key $LIVEKIT_API_KEY --api-secret $LIVEKIT_API_SECRET \
  --room salon-charge --rooms 10 --audio-publishers 5 --subscribers 45 --duration 10m
# Palier 2 : 50 salons × 50 participants (2 500 utilisateurs) — seulement si le palier 1 est satisfaisant
lk load-test ... --rooms 50 --audio-publishers 5 --subscribers 45 --duration 15m
```

Critères : perte de paquets < 2 %, gigue < 30 ms, CPU < 70 %, aucune déconnexion en masse. Côté Django, le
script `scripts/charge/jetons_salons.py` mesure la délivrance des jetons et la Live Bible (voir le rapport de
recette) ; il ne remplace pas le test du serveur média.

Dimensionnement indicatif (audio Opus ~32 kbit/s par flux, SFU) : un salon de 50 personnes dont 5 orateurs
représente ~250 flux descendants ; 2 500 utilisateurs ≈ 12 500 flux ≈ 400 Mbit/s sortants. Un seul nœud 4 vCPU
ne suffira probablement pas au palier 2 : prévoir plusieurs nœuds LiveKit reliés par Redis.

## Sécurité et confidentialité

- Aucun enregistrement (pas d'Egress) ; aucun micro ni caméra activé à distance (l'API n'est appelée que pour
  couper ou pour autoriser une prise de parole que le participant active lui-même).
- Jetons limités à une salle, 10 minutes, sans droit d'administration ; identité `u<id>` (jamais l'e-mail).
- Webhooks : signature JWT + empreinte SHA-256 du corps vérifiées, traitement idempotent.
