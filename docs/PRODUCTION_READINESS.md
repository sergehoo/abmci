# Production readiness — Alliance Connect 2.0

Contrôle final GO / NO-GO du 28 novembre 2026. Périmètre : backend Django, console React (PWA d'administration),
portail web, application Flutter 1.12.0+30. Tout a été vérifié **en local** (base de recette, Samsung R58M325DX6M,
Paystack en mode test). Rien n'a été déployé, poussé ni publié ; aucune donnée ni aucun secret de production n'a été
lu ou modifié. Les commandes de production sont fournies marquées **[VALIDATION]** et n'ont pas été exécutées.

## 1. Décision

| Composant | Score | Décision |
|---|---:|---|
| Backend Django | **82/100** | GO staging · NO-GO production tant que la recette staging et la rotation des secrets ne sont pas vérifiées |
| Administration (console PWA) | **80/100** | GO staging · production avec le backend, après attribution des rôles RBAC |
| Portail web | **82/100** | GO staging · production avec le backend |
| Mobile Android | **70/100** | NO-GO store : piste interne Play (mise à jour depuis la 1.0.0+5), FCM réel, Data Safety, App Links |
| Mobile iOS | **25/100** | NO-GO : identifiant de bundle par défaut, ni entitlements ni manifeste de confidentialité |
| Sécurité | **76/100** | NO-GO production tant que les 3 vérifications [VALIDATION] du § 3 ne sont pas faites |
| Infrastructure | **48/100** | NO-GO : pas de staging, monitoring et restauration jamais éprouvés en conditions réelles |

**Décision globale : NO-GO production, GO staging isolé.** Le code est prêt et les failles P0/P1 trouvées pendant ce
contrôle sont corrigées et testées. Ce qui manque, ce sont les validations en conditions réelles (staging, FCM,
paiement complet, IA, store) et trois vérifications côté serveur qui demandent un accès à la production.

### Justification des scores

- **Backend (82)** : 286 tests verts, dépendances à jour (Django 5.2 LTS), `check --deploy` sans avertissement,
  migrations additives, test de charge local sans erreur. Points retirés : paiement complet et webhook Paystack
  non rejoués, IA réelle non testée, fichiers `/media/` servis sans contrôle d'accès, aucun staging.
- **Administration (80)** : 35 tests Vitest et 37 pages recettées, droits contrôlés côté serveur par rôle et par
  assemblée. Points retirés : repli transitoire des comptes staff sans rôle (`RBAC_LEGACY_STAFF_FALLBACK=True`),
  dépendances de build modérées (npm).
- **Portail (82)** : 42 tests Vitest, 13 pages publiques et 20 pages membre recettées, inscription et mot de passe
  oublié vérifiés de bout en bout. Points retirés : aucun essai en HTTPS réel.
- **Mobile Android (70)** : 64 tests Flutter, 28 fonctionnalités recettées sur appareil, permissions minimales,
  jetons en stockage sécurisé, aucune adresse locale embarquée. Points retirés : FCM réel, mise à jour depuis la
  build publiée et App Links non vérifiables sans Play Console ni Firebase de test ; clé YouTube embarquée.
- **Sécurité (76)** : 6 failles P1 et 4 P2 corrigées pendant ce contrôle (§ 2). Points retirés : rotation des anciens
  secrets non vérifiable sans la production, clé de compte de service Firebase peut-être exposée sous `/static/`
  (à vérifier), fichiers privés sans contrôle d'accès, refresh non révocable à la déconnexion, Redis sans mot de passe.
- **Infrastructure (48)** : sauvegarde et restauration testées en local, plan de retour arrière écrit, sondes
  `/healthz` et `/healthz/profond`. Points retirés : pas de staging, monitoring (Prometheus / Grafana) jamais
  déployé, configuration Traefik hors dépôt, une seule instance applicative.

## 2. Corrections apportées pendant le contrôle

| # | Sévérité | Constat | Correction | Preuve |
|---|---|---|---|---|
| 1 | **P1** | WebSocket : la route générique de django-notifications (`/<room_name>`) acceptait toute connexion **anonyme** et laissait rejoindre et alimenter n'importe quel groupe, y compris `messagerie_<id>` (reproduit en local) | Seule la messagerie (authentifiée par jeton ou ticket) est montée ; les origines de navigateur étrangères sont refusées, les clients sans en-tête Origin (application mobile) restent acceptés | `api/test_go_no_go.py` (échoue sans la correction) |
| 2 | **P1** | Suppression de compte : **échec** pour tout acheteur de billets (`Commande.user` en PROTECT) ; fichiers jamais effacés ; l'historique conservait une copie complète de la fiche (nom, téléphone, naissance) | Service `supprimer_compte` : cascade, fichiers effacés après validation, historique purgé (y compris l'instantané « suppression ») ; commandes et dons conservés sans lien personnel (SET_NULL) | Test de bout en bout (photo, audio de prière, commande, don) |
| 3 | **P1** | Django 4.2 en **fin de support** depuis avril 2026 (8 CVE sans correctif 4.2) ; 201 vulnérabilités connues dans 22 paquets, dont Pillow (55, images envoyées par les utilisateurs), PyJWT (17), DRF (5), cryptography (7), urllib3 (6) | Django 5.2.19 LTS, DRF 3.18.3, allauth 65.14.3, dj-rest-auth 7.2.0, PyJWT 2.15.1, Pillow 13.0.0, cryptography 50.0.2… Adaptations : `timezone.utc`, envoi de l'e-mail de vérification, réglages allauth, champ `username` | pip-audit : 201 → **0** ; suite complète verte ; aucune migration générée pour nos applications ; aucune nouvelle migration tierce |
| 4 | **P1** | Anti brute-force inopérant en production : compteurs de limitation **en mémoire par worker** (2 workers Gunicorn recyclés toutes les ~600 requêtes) | Cache Redis partagé en production (`CACHES`, base 1) | Écriture / lecture vérifiées sur Redis avec les réglages de production |
| 5 | **P1** | Limitation de débit contournable : sans `NUM_PROXIES`, DRF identifie le client par l'en-tête `X-Forwarded-For` **entier**, falsifiable | `NUM_PROXIES=1` (Traefik seul devant Django, sans CDN d'après le DNS public) | Test : 20 en-têtes forgés → une seule identité |
| 6 | **P1** | Jetons JWT valides jusqu'à 7 jours **après un changement de mot de passe** | `CHECK_REVOKE_TOKEN` + refresh refusé pour un jeton révoqué + même contrôle sur le WebSocket. Trouvé sur l'appareil : sans le refresh adapté, l'application bouclait sur « The user's password has been changed. » | Test REST + WebSocket ; Samsung : retour propre à l'écran de connexion |
| 7 | P2 | Fichiers privés servis par `/media/` sous leur nom d'origine, donc devinables (`vocal_<horodatage>.m4a`, `IMG_…jpg`, `contrat.pdf`) | Nom aléatoire de 128 bits (messagerie, audios et pièces jointes de prière, sacrements, Eden, visites) ; les fichiers existants gardent leur nom | Test ; 4 migrations sans changement de schéma |
| 8 | P2 | `static/` contient en local la clé privée du compte de service Firebase (fichier ignoré par git) : `collectstatic` la publierait sous `/static/` | `collectstatic` ignore les clés de service, `.pem`, `.key`, `.env*`, dumps | Test (la vérification côté serveur reste à faire, § 3) |
| 9 | P2 | Mobile : « Se souvenir de moi » conservait le **mot de passe en clair** dans le stockage sécurisé | Seule l'adresse e-mail est mémorisée ; un mot de passe déjà enregistré est effacé | Samsung : e-mail prérempli, mot de passe vide |
| 10 | P2 | Mobile : sauvegarde Google Drive des données de l'application (jetons, caches) | `android:allowBackup="false"` | Manifeste fusionné vérifié |
| 11 | P2 | Liens https de l'application (`/app/reset-password`, `/donations/thanks`) jamais vérifiés par Android : aucun `assetlinks.json` | `/.well-known/assetlinks.json` produit à partir de `ANDROID_CERT_SHA256` (404 tant que l'empreinte n'est pas fournie) | Test |

Conséquence à annoncer : à la mise en production, **chaque utilisateur se reconnecte une fois**, car les jetons émis
avant le contrôle de révocation sont refusés. La rotation prévue de `SECRET_KEY` a de toute façon le même effet. Le
Samsung de recette est donc déconnecté : il faudra s'y reconnecter avec le compte de test.

## 3. Vulnérabilités restantes

**Critiques : aucune connue dans le code.** Une exposition critique est possible côté serveur et doit être vérifiée
(ligne 1 ci-dessous).

| Sévérité | Constat | Action |
|---|---|---|
| Élevée (à vérifier) | La clé privée du compte de service Firebase a pu être copiée dans `staticfiles` de la production par un ancien `collectstatic`, donc servie publiquement | **[VALIDATION]** `docker compose exec abmciweb sh -c 'ls /app/staticfiles \| grep -iE "firebase\|service-account\|\.pem$" \|\| echo aucun'` ; si un fichier apparaît : le supprimer, révoquer la clé dans GCP |
| Élevée | Rotation effective des anciens secrets non vérifiable sans la production. En local, `.env` (bloc commenté) et `static/` contiennent encore deux clés privées de compte de service Firebase (empreintes différentes) | **[VALIDATION]** GCP IAM → comptes de service → clés : seule la clé active doit subsister. Puis supprimer les copies locales. Contrôle de `SECRET_KEY`, mot de passe Postgres, SMTP et Paystack selon `DEPLOIEMENT_SECURISE.md` § 3 |
| Élevée | Domaine `Site` de production à confirmer (liens des e-mails) | **[VALIDATION]** commande dans `GO_NO_GO_PRODUCTION.md` |
| Moyenne | Fichiers privés servis sans contrôle d'accès : la protection repose sur des URL imprévisibles, et les fichiers déjà en production gardent leur nom d'origine | Servir messagerie et audios de prière par une vue authentifiée (le client Flutter doit envoyer l'en-tête d'autorisation aux lecteurs audio / image) |
| Moyenne | Refresh valable 7 jours, sans rotation ni liste noire : la déconnexion ne révoque pas le jeton côté serveur. La rotation est impossible tant que la 1.0.0+5 circule, car elle ignore le refresh renvoyé | Après adoption de la 1.12 : `ROTATE_REFRESH_TOKENS` + `token_blacklist`, refresh envoyé à `/auth/logout/` |
| Moyenne | `RBAC_LEGACY_STAFF_FALLBACK=True` : un compte staff sans rôle garde l'accès large de l'ancien back-office | Attribuer les rôles puis passer à `False` (checklist § 5) |
| Moyenne | Clé YouTube Data API embarquée dans l'application (et dans l'historique git de la version publiée) ; clés client Firebase publiques par conception | Restreindre dans GCP (applications Android / iOS + API autorisées) ; rotation de la clé YouTube à la prochaine version |
| Moyenne | Redis sans mot de passe, sur le réseau Docker interne uniquement (aucun port publié) | `requirepass` + URL `redis://:…@abmciredis` (broker, cache, canaux) |
| Moyenne | Build release signée avec la clé debug si `key.properties` est absent (le refus du Play Store sert de garde-fou) | Faire échouer la tâche `bundleRelease` sans keystore |
| Faible | npm : 4 vulnérabilités modérées (glob / minimatch via workbox-build, au **build** uniquement), console et portail | Mettre à jour vite-plugin-pwa quand un correctif compatible avec la v2 sera publié |
| Faible | MD5 / SHA-1 pour des ETag et graines de verset (sans usage de sécurité) ; `random` pour des codes non secrets ; corps d'erreur Orange SMS journalisé | Aucune action bloquante |

Outils : Gitleaks (historique + arbre, 2 dépôts : clés client Firebase / Google et faux positifs, aucun secret
serveur suivi), pip-audit, npm audit, Bandit (4 « élevés » = hachages hors sécurité), Semgrep (Django, Python, JWT,
React, TypeScript : 8 alertes CSRF, toutes des faux positifs car le jeton est présent), Trivy (dépendances et
Dockerfile : aucune mauvaise configuration élevée ; aucune donnée exploitable pour Dart), `check --deploy`.

## 4. Matrice des fonctionnalités

**Validé** : réel, en local. **Simulé** : dépendance externe remplacée par un double. **Bloqué** : accès manquant.

| Domaine | Validé | Simulé | Bloqué |
|---|---|---|---|
| Innovations (30) | 25 recettées : INN-01 à 04, 07, 09 à 20, 22 à 29 | INN-06, INN-08 (IA simulée), INN-21 (paiement simulé) | INN-05, INN-30 (aucune clé IA) |
| Authentification | JWT, refresh, révocation, limitation de débit, inscription, mot de passe oublié, sessions du portail | — | — |
| Rôles et périmètres | Création, modification et suppression par rôle et par assemblée (suites console / RBAC) ; balayage GET de 7 profils sur plus de 250 routes | — | Recette staging signée par rôle |
| Paiements | Paystack **sandbox réel** : initialisation (domaine test, XOF, montants en centimes) et vérification (« abandoned » non comptée) ; reçus PDF ; rapprochement billetterie | Webhook signé, remboursement | Paiement complet, webhook et remboursement Paystack : l'URL de webhook du mode test (tableau de bord) est inconnue et pourrait viser la production |
| Notifications | Notifications in-app, centre de notifications (tous les types), tâches Celery (tests) | Envoi FCM (journalisé) | Push réelle (app ouverte, arrière-plan, fermée) : aucun projet Firebase de test |
| Temps réel | WebSocket messagerie (jeton, ticket, origine, révocation) | — | Couche Redis multi-instance (staging) |
| PWA, exports, QR | Builds Vite, exports CSV cloisonnés, QR de présence, billets et Alliance ID, attestations | — | — |
| Mobile | 28 fonctionnalités sur Samsung, mode hors ligne, mise à jour sans désinstallation (build sur build), retour à la connexion sur révocation | — | Mise à jour depuis la 1.0.0+5 du Play Store (clé Play), deep links https vérifiés (empreinte Play), iOS |
| Infrastructure | Migrations sur base vierge et sur base à l'état de production, sauvegarde / restauration locales, test de charge local (2 100 requêtes, 0 erreur 5xx, 429 sur le portail public au-delà de 120/min) | — | Staging, monitoring, restauration sur serveur, charge en conditions réelles |

Le test de charge est indicatif : 2 workers sur un poste de développement, p95 entre 0,4 et 1,2 s à 20 requêtes
simultanées. La production tourne sur 0,8 CPU.

## 5. Checklist stores et déploiement

### Google Play
- [ ] AAB 1.12.0+30 signé avec la clé d'upload (`key.properties`), envoyé en **piste interne** — *après accord*
- [ ] Mise à jour depuis la 1.0.0+5 installée par le store : session conservée (`flutter_secure_storage` 9 → 10 migre le chiffrement), sinon reconnexion unique attendue
- [ ] Empreinte SHA-256 « Play App Signing » dans `ANDROID_CERT_SHA256`, puis vérifier `/.well-known/assetlinks.json` et `adb shell pm get-app-links com.allianceconnect.app`
- [ ] Data Safety : identifiants, nom, e-mail, téléphone, date de naissance, photos, audio (notes vocales, dictée), localisation approximative et précise (assemblées proches), contenus (prières, messages), données de paiement traitées par Paystack ; chiffrement en transit ; suppression de compte (dans l'application + `/account/delete/`)
- [ ] Permissions : caméra (QR), micro, localisation, notifications, biométrie ; aucune permission de service de premier plan (retirer la déclaration « synchronisation »)
- [ ] Captures 1.12, textes, politique de confidentialité à jour (IA, micro, reconnaissance vocale)
- [ ] Restreindre les clés Google (Firebase Android, YouTube) au paquet et à l'empreinte de signature

### App Store
- [ ] Identifiant de bundle réel (actuellement `com.example.allianceConnect`)
- [ ] Entitlements : `aps-environment` (push), Associated Domains (liens universels) + `apple-app-site-association`
- [ ] `PrivacyInfo.xcprivacy` (API à justification requise, données collectées) et étiquettes de confidentialité App Store Connect
- [ ] Build signée testée sur appareil (FCM via APNs, micro, caméra, Face ID)

### Déploiement (chaque étape **[VALIDATION]**)
- [ ] Staging : `docker-compose.staging.yml`, base anonymisée (`anonymiser_base`), Firebase de test, clés `sk_test_`, webhook Paystack du mode test pointé vers le staging, `/healthz/profond` vert 48 h
- [ ] Recette staging signée : 8 chaînes (`scripts/recette/chaines_e2e.py`), paiement complet + webhook + remboursement, push, deep links, IA à plafond bas
- [ ] Sauvegarde de production la veille (`scripts/sauvegarde.sh`) et restauration testée sur le staging
- [ ] Les 3 vérifications du § 3 (staticfiles, rotation, `Site`)
- [ ] Image reconstruite (`docker compose build`) : Django 5.2, nouvelles dépendances ; `migrate --plan` : billetterie 0003, eden 0003, event 0006, fidele 0008, messagerie 0002 (sans perte de données)
- [ ] Variables : `CACHE_REDIS_URL` (facultative, défaut `redis://abmciredis:6379/1`), `NUM_PROXIES=1`, `ANDROID_CERT_SHA256`, `JWT_CHECK_REVOKE_TOKEN` (défaut actif)
- [ ] Prévenir les utilisateurs : reconnexion unique après la mise à jour
- [ ] Rôles RBAC attribués, puis `RBAC_LEGACY_STAFF_FALLBACK=False`
- [ ] Retour arrière : commit noté, image précédente. Les migrations sont additives et l'ancien code les tolère. Ne pas redescendre de Django 5.2 vers 4.2 après la mise en service sans restaurer la sauvegarde
