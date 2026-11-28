# Salons de prière 2.0 — infrastructure LiveKit (INN-12)

**État : préparé, non déployé, non testé en charge.** Aucune de ces étapes n'a été exécutée sur un serveur.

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

## Mise en service (à faire valider avant exécution)

1. DNS : `salons.abmci.com` et `turn.abmci.com` → IP publique du serveur.
2. Pare-feu : ouvrir 7881/tcp, 3478/udp, 7882/udp (médias multiplexés sur un seul port ; tampons UDP du noyau à
   relever : `net.core.rmem_max=5000000`, avertissement « UDP receive buffer is too small » sinon).
3. Générer clé et secret, les placer dans `.env` (Django et LiveKit lisent les mêmes valeurs).
4. `docker compose -f docker-compose.yml -f deploy/livekit/docker-compose.livekit.yml up -d abmcilivekit`
5. Ajouter la cible Prometheus (le fichier `monitoring/prometheus.yml` du dépôt est vide aujourd'hui) :
   ```yaml
   scrape_configs:
     - job_name: livekit
       static_configs: [ { targets: [ "abmcilivekit:6789" ] } ]
   ```
6. Contrôles : `GET /api/v2/console/spiritualite/salons/statistiques/` doit indiquer `salle_integree_configuree: true` ;
   créer un salon intégré, rejoindre depuis deux appareils, vérifier l'audio, la coupure de micro et la fin de séance.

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
