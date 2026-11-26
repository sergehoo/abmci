# État du projet — Alliance Connect 2.0

_Mis à jour le 26/11/2026 — branche `v2/lot00-01-console` (backend `abmci`)._

## 1. Situation de départ (lot 00 — vérifications)

| Point | État |
|---|---|
| Corrections P0/P1 | Commit `4784890` (`securite/remediation-p0-p1`), incluses dans `modernisation/lot1-fondations` puis dans cette branche. |
| Production | Serveur sur `modernisation/lot1-fondations` @ `08a2def` (déployé et validé par l'exploitant, migration `fidele.0003` appliquée). |
| Divergence Django 5.1.3 / 4.2 (cahier §13) | **Levée** : la suite tourne sous Django 4.2.30 (version de l'image Docker) — 85 tests OK. |
| Contrats API mobiles | Couverts par `api/test_contrats_mobile.py` ; API v1 (`/api/…`, JWT) **inchangée** — les nouvelles API sont versionnées sous `/api/v2/`. |
| Application Flutter | 1.1.0+19 prête (AAB signé, même identifiant et même signature) — publication Play Store par l'exploitant. |
| ⚠️ Django 4.2 | Fin de support LTS en avril 2026 : migration vers **Django 5.2 LTS** à planifier en priorité (lot 02, sur staging). |
| ⚠️ Secrets exposés | Rotation à faire par l'exploitant (dépôt public, historique Git) — voir `DEPLOIEMENT_SECURISE.md`. |
| Staging | Inexistant : nécessite un sous-domaine (ex. `staging.administration.abmci.com`), une base copie anonymisée et un accès serveur. |

## 2. Lot 01 — livré (non déployé)

**Coexistence ancien web / React**
- L'ancien back-office (Django Templates) reste servi tel quel ; la console React est servie par Django sous **`/console/`** (même origine, même session).
- Les modules non encore migrés apparaissent dans la console comme liens vers l'interface actuelle (icône ↗), réservés aux comptes staff qui y ont déjà accès : aucun écran fictif.
- API mobile JWT inchangée ; la console utilise la session Django + CSRF (aucun jeton en `localStorage`).

**Backend (Django)**
- App `rbac` : `AccessRole` (permissions « module.action »), `RoleAssignment` (utilisateur × rôle × assemblée ou national), `FeatureFlag` (global ou par assemblée), historique (simple-history), administration Django.
- 9 rôles du cahier (§9) créés par migration ; 12 feature flags (modules à venir désactivés, `prieres` activé car déjà en production).
- Confidentialité : le rôle technique « Super administrateur » n'a aucun accès pastoral ni financier.
- Accès transitoire : un compte staff sans rôle garde l'accès de l'ancien back-office (bandeau d'avertissement) ; désactivable par `RBAC_LEGACY_STAFF_FALLBACK=False`.
- App `console` (API v2) : `auth/csrf`, `auth/login` (limité à 10/min, CSRF), `auth/logout`, `session` (droits, périmètres, flags, navigation calculée côté serveur), `dashboard` (indicateurs réels cloisonnés par permission et par assemblée), `/api/v2/flags/` (paramétrage distant, aussi pour le mobile).
- Service de la PWA : CSP stricte, `X-Frame-Options: DENY`, coquille non mise en cache, fichiers versionnés en cache long, protection contre la traversée de chemin.

**Frontend (`console-web/`, React 19 + TypeScript 7 + Vite 8 + Tailwind 4)**
- Design system ABMCI (indigo / or, clair et sombre), composants type shadcn/ui (Radix), polices auto-hébergées.
- Layout : sidebar rétractable (préférence mémorisée), tiroir mobile, accès rapide Ctrl/⌘ K, sélecteur de périmètre (assemblée), menu compte (thème, ancienne interface, déconnexion), bandeau hors connexion.
- Authentification : formulaire React Hook Form + Zod (mode sans `eval`, compatible CSP), erreurs serveur affichées, retour à la page demandée.
- Tableau de bord connecté : période (7 j / 30 j / 90 j / 12 mois), assemblée, département ; indicateurs avec variation vs période précédente ; alertes ; évolution sur 12 mois (petits multiples, info-bulles, tableau de données) ; activités récentes ; états chargement / erreur / vide.
- PWA : manifeste, icônes (dont maskable), service worker (coquille uniquement : **aucune réponse d'API mise en cache**), invitation à mettre à jour.

**Tests**
- Django 4.2 : 85 tests OK (dont 23 nouveaux : résolution RBAC, cloisonnement inter-assemblées du tableau de bord, CSRF obligatoire à la connexion, compte sans accès, service de la PWA).
- Frontend : `tsc` OK, 5 tests Vitest (droits, connexion + CSRF, navigation et tableau de bord, erreur, déconnexion).
- Recette manuelle en local (navigateur) : connexion admin local (données limitées à son assemblée, pas d'accès ancien web) et staff (accès transitoire, liens existants, toutes assemblées), déconnexion, thème sombre.

**Limites connues**
- Service worker non vérifiable dans le navigateur intégré utilisé pour la recette : à valider sous Chrome sur staging (installation, mise à jour).
- Paquet JS initial : 163 Ko gzip (React, routeur, Radix) — à surveiller (objectif LCP < 2,5 s).
- Régions et districts absents du modèle : périmètre limité à l'assemblée (structure organisationnelle à valider, cahier §21).
- Recherche globale serveur (ADM-12), notifications temps réel (ADM-15), MFA administrateurs : prévus aux lots suivants.

## 3. Déploiement de la console (quand validé)

Le code est monté dans le conteneur (`.:/app`) : la build doit exister sur l'hôte.
```bash
docker run --rm -v "$PWD/console-web":/w -w /w node:22-alpine sh -c "npm ci && npm run build"
docker compose exec -T abmciweb python manage.py migrate rbac
```
La console est alors disponible sur `https://<domaine>/console/`. Attribuer les rôles dans Django Admin → « Rôles et fonctionnalités ».

## 4. Matrice des 30 innovations

Légende : **Existant** (en production) · **Partiel** (base présente, à compléter) · **À développer** · colonne « Testé » = tests automatisés ou recette appareil existants.

| ID | Module | Statut | Existant réutilisable | Testé |
|---|---|---|---|---|
| INN-01 | Fil d'actualité | À développer | Fil de prières (modèle de publication) | — |
| INN-02 | Communautés | À développer | Départements, familles | — |
| INN-03 | Messagerie | À développer | — | — |
| INN-04 | Stories | À développer | — | — |
| INN-05 | Assistant spirituel | À développer | Bible hors ligne (sources) | — |
| INN-06 | Prédications intelligentes | À développer | — | — |
| INN-07 | Parcours spirituel | Partiel | Verset du jour par assemblée, lecteur Bible | Oui (verset du jour) |
| INN-08 | Traduction | À développer | — | — |
| INN-09 | Mur de prières | Partiel | Demandes publiques / anonymes, « J'aime », commentaires, audio | Oui (API + appareil) |
| INN-10 | Rendez-vous pastoral | Partiel | Entretiens pastoraux, rendez-vous et visites (web) | Oui (accès web) |
| INN-11 | Journal spirituel | À développer | — | — |
| INN-12 | Salons de prière | À développer | — | — |
| INN-13 | Église en ligne | Partiel | Hub YouTube (directs / replays) dans l'app | — |
| INN-14 | Événements intelligents | Partiel | Événements, récurrence, QR de participation, calendrier | Oui (API + appareil) |
| INN-15 | Cartographie | Partiel | Assemblées géolocalisées (PostGIS), « églises proches » | — |
| INN-16 | Alliance ID | À développer | Fiche fidèle (référentiel) | — |
| INN-17 | Alliance Solidarité | Partiel | Signalements d'assistance (affectation, statut, échéance) | Oui (back-office) |
| INN-18 | Alliance Emploi | À développer | — | — |
| INN-19 | Alliance Business | À développer | Profession / entreprise du fidèle | — |
| INN-20 | Bénévolat | Partiel | Services, compétences, permanences | — |
| INN-21 | Financement participatif | Partiel | Catégories de dons, paiements Paystack signés | Oui (webhook Paystack) |
| INN-22 | Alliance Academy | Partiel | Formations, sessions, modules, inscriptions, présences | Oui (API + appareil) |
| INN-23 | Quiz bibliques | À développer | — | — |
| INN-24 | Alliance Kids | À développer | — | — |
| INN-25 | Mentorat | À développer | Sacrements (suivi) | — |
| INN-26 | Découverte | À développer | — | — |
| INN-27 | Invitation digitale | À développer | Partage du verset du jour | — |
| INN-28 | Radio et médiathèque | À développer | — | — |
| INN-29 | Observatoire | Partiel | Tableau de bord React (lot 01), indicateurs cloisonnés | Oui (lot 01) |
| INN-30 | Copilote administratif IA | À développer | Périmètres RBAC prêts | — |
