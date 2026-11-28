# Décision GO / NO-GO — mise en production d'Alliance Connect 2.0

Date de l'évaluation : 28 novembre 2026, mise à jour le soir après la refonte du Salon de prière et du guide de prière et la recette E2E associée (contrôle final GO / NO-GO, détail et scores par composant dans [`PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md)). Périmètre : lots 00 à 10 et innovations INN-01 à INN-32 (backend Django, console React, portail web, application Flutter 1.12.0+30). Rien n'a été déployé ni publié ; aucune donnée de production n'a été lue ni modifiée.

## Décision

**NO-GO pour la production à ce jour. GO pour un staging isolé**, puis réévaluation après levée des blocages
ci-dessous. Le code est prêt (tests verts, migrations vérifiées) ; ce sont les validations en conditions réelles qui
manquent.

## Critères et état

| Critère | État | Preuve / commentaire |
|---|---|---|
| Tests backend | ✅ 327/327 | Suite complète séquentielle sous **Django 5.2.19 LTS** ; 14 erreurs de tests corrigées le 28/11 au soir (tests IA et quiz recréant l'édition LSG déjà fournie par la migration `bible 0003`, aucun défaut applicatif) (Django 4.2 en fin de support depuis avril 2026) ; 8 tests de non-régression des correctifs du contrôle final (`api/test_go_no_go.py`) |
| Tests console / portail | ✅ | Console : 16 fichiers, 41 tests ; portail : 13 fichiers, 52 tests ; builds Vite OK (délais de test adaptés à l'exécution parallèle) |
| Tests Flutter | ✅ 87/87 | `flutter analyze` sans erreur ni avertissement, `flutter test` vert ; mot de passe plus mémorisé, sauvegarde cloud désactivée |
| Recette E2E finale | ✅ | Mobile, backend, console (37 pages SPA + IA + transitoires), portail (13 pages publiques, 20 pages membre, inscription, mot de passe oublié) ; **8 chaînes / 43 étapes** par HTTP réel (`scripts/recette/chaines_e2e.py`, rejouable sur le staging) ; paiement **simulé** par webhook signé |
| Balayage des routes GET | ✅ | 7 profils (anonyme → national), > 250 routes, aucune erreur 500 (`api/test_lot10.py`) |
| Migrations | ✅ | Base vierge (`migrate --check`) et base à l'état de production (`origin/main`, formation en 0001) migrées sans perte |
| Anonymisation staging | ✅ | `anonymiser_base` testée sur copie ; refus hors `DJANGO_ENV=dev/staging` et sur la base de production |
| Sauvegarde / restauration | ✅ | `scripts/sauvegarde.sh` + `restauration.sh` testés en local (comptes identiques, refus de la base de production) |
| `check --deploy` (réglages prod) | ✅ | Aucun avertissement (nouvelle pile) ; anti brute-force en cache Redis partagé, `NUM_PROXIES=1` |
| Secrets dans le dépôt | ✅ / ⚠️ | Gitleaks (historique + arbre) : aucun secret serveur suivi, clés client Google à restreindre. `collectstatic` ignore désormais les clés de service ; **[VALIDATION]** vérifier qu'aucune clé n'est déjà dans `staticfiles` en production et que les anciennes clés Firebase sont révoquées (`PRODUCTION_READINESS.md` § 3) |
| IA : garde-fous | ✅ | Plus de repli vers un autre modèle ; refus traités ; urgences configurables ; citations vérifiées ; plafond mensuel |
| IA : essai réel | ❌ **Bloquant** | Aucune clé de test disponible (environnement, `.env`, CLI) : aucune requête réelle n'a pu être faite |
| Staging HTTPS isolé | ❌ **Bloquant** | Fichiers prêts (`docker-compose.staging.yml`, `.env.staging.example`) ; serveur, DNS et certificat à fournir |
| Paystack sandbox | ⚠️ Partiel | Mode test **réel** : initialisation et vérification OK (domaine test, XOF, montants) ; paiement complet, webhook et remboursement à rejouer sur le staging une fois l'URL de webhook du mode test pointée vers lui |
| Firebase de test | ❌ **Bloquant** | Projet de test et fichier `firebase-staging.json` à créer ; push app fermée / arrière-plan à valider sur appareil |
| Recette appareil | ✅ Samsung | 28 fonctionnalités ouvertes sans erreur sur la build finale ; réaction, commentaire, story, prière privée créés depuis l'appareil ; hors ligne et reprise ; « Mes dons » + reçu PDF (téléchargement, partage, contenu) ; centre de notifications : chaque type présenté et ouvert au bon écran. Appui sur une **push** réelle non testable sans Firebase de test (même code, couvert par les tests) |
| WebSockets (messagerie temps réel) | ✅ | Servis par Uvicorn : `websockets` ajouté à `requirements.txt` (sous WSGI la connexion renvoyait 404) — reconstruire l'image (`up -d --build`, déjà prévu) |
| Liens des e-mails (domaine) | ⚠️ À vérifier | Confirmation et réinitialisation utilisent l'enregistrement `Site` (`example.com` en local) : vérifier qu'il vaut `administration.abmci.com` en production (lecture seule, **[VALIDATION]**) : `docker compose exec abmciweb python manage.py shell -c "from django.contrib.sites.models import Site; print(Site.objects.get_current().domain)"` ; les liens codés en dur vers la production ont été supprimés (staging isolé) |
| Build Android | ⏳ | APK profil 1.12.0 compilé et installé sur le Samsung ; AAB de publication reporté à la fin des corrections (à la demande) |
| Build iOS | ❌ **Bloquant iOS** | Identifiant de bundle = `com.example.allianceConnect` (valeur par défaut) : fournir l'identifiant App Store réel avant toute build iOS |
| Fiches stores | ⏳ | Captures 1.12.0, textes et déclarations de confidentialité (micro / reconnaissance vocale) à mettre à jour ; déclaration de service de premier plan « synchronisation » à retirer (permission supprimée, aucun service de premier plan) |
| Sécurité (contrôle final) | ✅ | 6 failles P1 et 4 P2 corrigées et testées : WebSocket anonyme, suppression de compte, dépendances vulnérables (pip-audit 201 → 0), limitation de débit, révocation JWT, fichiers privés devinables… (`PRODUCTION_READINESS.md` § 2) |
| Reconnexion à la mise en production | ⚠️ À annoncer | Les jetons émis avant le contrôle de révocation sont refusés : chaque utilisateur se reconnecte une fois (vérifié sur appareil : retour propre à la connexion) |
| Salon de prière (INN-12) — interface | ✅ | Refonte immersive validée en réel (serveur LiveKit local, 4 participants : Samsung + navigateur organisateur + 2 navigateurs) : photos, rôles, halo vocal sur événements LiveKit réels, modes galerie/intervenant/conférence, thème clair, panneaux, réactions, discussion dans les deux sens, mini-lecteur (application et portail), reconnexion après coupure du serveur (web ≈ 10 s, Samsung ≈ 60 s), promotion co-organisateur immédiate ; captures `docs/captures/refonte-salon/` |
| Live Bible (INN-12) | ✅ | Affichage automatique (y compris arrivée en cours), navigation et surlignage synchronisés web ↔ Samsung, confier → accepter → surligner depuis le Samsung → reprendre, action non autorisée refusée par le serveur, projection |
| Serveur LiveKit | ⚠️ | **v1.8.4 incompatible** avec livekit-client web 2.25 (boucle « negotiation timed out » toutes les 15 s) : épingle passée à **v1.9.1** dans `deploy/livekit` (validée localement, non déployée). TURN/TLS, UDP mobile et `lk load-test` du serveur média : **BLOQUÉ** (pas de staging ; local en TCP via USB) |
| Charge Django des salons | ✅ 500 / ⚠️ 2 500 | 10 salons × 50 : 500/500 jetons (p95 1,7 s), 500 WebSockets, 2 500 diffusions Live Bible (p95 0,84 s), 0 erreur au 2e passage (5 authentifications hors délai à froid au 1er). 50 × 50 : 2 500/2 500 jetons (p95 1,1 s), 2 500 WebSockets (ouverture p95 10,7 s), 7 500 diffusions sans erreur mais **p95 6,3 s, max 12,8 s** ; Uvicorn CPU max 75 %, mémoire max 261 Mo. Mesuré sur un seul processus avec la couche de canaux en mémoire (Mac de développement) : à remesurer avec Redis (`channels_redis`, prévu en production) et plusieurs workers — **NO-GO à 2 500 simultanés tant que non remesuré** |
| Guide de prière (INN-07) | ✅ | Temps guidé Lire → Méditer → Prier (minuteur) → Réfléchir → Appliquer → Noter, célébration, couvertures et frise : testé sur Samsung (jour marqué lu puis rétabli) et navigateur (desktop et 390 px) |
| Second participant Flutter (émulateur) | ⏳ Non fait | Les participants supplémentaires étaient des navigateurs (portail) ; un 2e appareil Flutter réel ou émulé reste à faire sur le staging |
| Production | ⏳ Validation | Toute action sur le serveur passe par `DEPLOIEMENT_V2.md` étape par étape, après accord écrit |

## Conditions pour passer à GO

1. Staging provisionné (HTTPS, base anonymisée via `anonymiser_base`, stockage privé persistant, Redis, Celery,
   Firebase de test) et `/healthz/profond` vert pendant 48 h.
2. Recette staging signée : parcours visiteur / non-fidèle / fidèle / responsable, Paystack sandbox (dons, campagnes,
   billets, webhook, remboursement, double clic), notifications push (app ouverte, arrière-plan, fermée), deep links.
3. Essai IA réel avec une clé de test et un plafond bas : assistant (citations, urgence, orientation), copilote,
   analyse et traduction d'une prédication ; vérification du journal de consommation.
4. Identifiant iOS confirmé, build iOS signée et testée sur appareil ; AAB testé en piste interne Play.
5. Domaine `Site` de production vérifié ; sauvegarde de production vérifiée la veille ; plan de retour arrière relu.
6. Vérifications **[VALIDATION]** du contrôle final faites (aucune clé dans `staticfiles`, anciennes clés Firebase révoquées,
   rotation des secrets confirmée), rôles RBAC attribués puis `RBAC_LEGACY_STAFF_FALLBACK=False`, utilisateurs prévenus de la
   reconnexion unique.

## Verdict par composant (28 novembre 2026, soir)

| Composant | Verdict | Motif |
|---|---|---|
| Backend Django (API, WebSocket, migrations, RBAC) | GO staging | 327/327 tests, balayage des routes, migrations vérifiées |
| Portail web (PWA) | GO staging | 52/52 tests, recette réelle salle + guide (desktop et mobile), fragments périmés rechargés après publication |
| Console | GO staging | 41/41 tests, « Terminer pour tous » confirmé |
| Application Android | GO staging | 87/87 tests, recette Samsung (salle, Bible, guide, reconnexion) ; AAB non construit (à la demande) |
| Application iOS | NO-GO | Identifiant de bundle par défaut, non compilée |
| Salons LiveKit | NO-GO production | Serveur v1.9.1 requis ; TURN/TLS, UDP mobile, charge média et multi-nœuds **BLOQUÉ** sans staging |
| Notifications Firebase réelles | BLOQUÉ | Projet de test à créer ; jamais validé par simulation seule |
| IA réelle | BLOQUÉ | Aucune clé de test |
| Paystack sandbox | Partiel | Initialisation/vérification réelles OK ; paiement complet, webhook et remboursement à rejouer sur le staging |
| **Production** | **NO-GO** | Conditions ci-dessus ; aucune action sans accord écrit |
