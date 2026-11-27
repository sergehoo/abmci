# Décision GO / NO-GO — mise en production d'Alliance Connect 2.0

Date de l'évaluation : 27 novembre 2026 (fin du lot 10). Périmètre : lots 00 à 10 (backend Django, console React,
portail web, application Flutter 1.12.0+30). Rien n'a été déployé ni publié ; aucune donnée de production n'a été lue
ni modifiée.

## Décision

**NO-GO pour la production à ce jour. GO pour un staging isolé**, puis réévaluation après levée des blocages
ci-dessous. Le code est prêt (tests verts, migrations vérifiées) ; ce sont les validations en conditions réelles qui
manquent.

## Critères et état

| Critère | État | Preuve / commentaire |
|---|---|---|
| Tests backend | ✅ 230/231 | Suite complète séquentielle ; seul échec `WebSocketTests` (délai de 3 s sous charge), vert en isolé — instabilité préexistante à stabiliser |
| Tests console / portail | ✅ | Console : 12 fichiers, 34 tests, build Vite OK ; portail : suites des lots 05-09 |
| Tests Flutter | ✅ 60/60 | `flutter analyze` sans erreur, `flutter test` vert (dont couverture des 28 innovations accessibles + routes) |
| Balayage des routes GET | ✅ | 7 profils (anonyme → national), > 250 routes, aucune erreur 500 (`api/test_lot10.py`) |
| Migrations | ✅ | Base vierge (`migrate --check`) et base à l'état de production (`origin/main`, formation en 0001) migrées sans perte |
| Anonymisation staging | ✅ | `anonymiser_base` testée sur copie ; refus hors `DJANGO_ENV=dev/staging` et sur la base de production |
| Sauvegarde / restauration | ✅ | `scripts/sauvegarde.sh` + `restauration.sh` testés en local (comptes identiques, refus de la base de production) |
| `check --deploy` (réglages prod) | ✅ | Aucun avertissement |
| Secrets dans le dépôt | ✅ | Aucun secret serveur suivi ; `static/google-services.json` (clé client Firebase publique) à restreindre côté Google |
| IA : garde-fous | ✅ | Plus de repli vers un autre modèle ; refus traités ; urgences configurables ; citations vérifiées ; plafond mensuel |
| IA : essai réel | ❌ **Bloquant** | Aucune clé de test disponible (environnement, `.env`, CLI) : aucune requête réelle n'a pu être faite |
| Staging HTTPS isolé | ❌ **Bloquant** | Fichiers prêts (`docker-compose.staging.yml`, `.env.staging.example`) ; serveur, DNS et certificat à fournir |
| Paystack sandbox | ❌ **Bloquant** | Webhooks, remboursements et concurrence à rejouer sur le staging avec clés `sk_test_` (checklist dans `DEPLOIEMENT_V2.md`) |
| Firebase de test | ❌ **Bloquant** | Projet de test et fichier `firebase-staging.json` à créer ; push app fermée / arrière-plan à valider sur appareil |
| Recette appareil | ⚠️ Partielle | Samsung : connexion, accueil social, Découvrir, Publier, Communauté, Profil, Bible, prières, messagerie, agenda, médiathèque, clair/sombre ✅ ; publication réelle depuis l'appareil interrompue (câble USB) |
| Build Android | ⏳ | APK profil 1.12.0 compilé et installé sur le Samsung ; AAB de publication reporté à la fin des corrections (à la demande) |
| Build iOS | ❌ **Bloquant iOS** | Identifiant de bundle = `com.example.allianceConnect` (valeur par défaut) : fournir l'identifiant App Store réel avant toute build iOS |
| Fiches stores | ⏳ | Captures 1.12.0, textes et déclarations de confidentialité (micro / reconnaissance vocale) à mettre à jour |
| Production | ⏳ Validation | Toute action sur le serveur passe par `DEPLOIEMENT_V2.md` étape par étape, après accord écrit |

## Conditions pour passer à GO

1. Staging provisionné (HTTPS, base anonymisée via `anonymiser_base`, stockage privé persistant, Redis, Celery,
   Firebase de test) et `/healthz/profond` vert pendant 48 h.
2. Recette staging signée : parcours visiteur / non-fidèle / fidèle / responsable, Paystack sandbox (dons, campagnes,
   billets, webhook, remboursement, double clic), notifications push (app ouverte, arrière-plan, fermée), deep links.
3. Essai IA réel avec une clé de test et un plafond bas : assistant (citations, urgence, orientation), copilote,
   analyse et traduction d'une prédication ; vérification du journal de consommation.
4. Identifiant iOS confirmé, build iOS signée et testée sur appareil ; AAB testé en piste interne Play.
5. Test WebSocket stabilisé ; sauvegarde de production vérifiée la veille ; plan de retour arrière relu.
