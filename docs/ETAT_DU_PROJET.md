# État du projet — Alliance Connect 2.0

_Mis à jour le 26/11/2026 — branches `v2/lot00-01-console`, `v2/lot02-administration`, `v2/lot02-vague2`, `v2/lot03-mobile`, `v2/lot04-communaute`, `v2/lot04-vague2` (backend `abmci` et application `alliance_connect`)._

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

## 3. Lot 02 — première vague livrée (non déployée)

**Socle commun des écrans de gestion** (ADM-01 à 10, 13, 14, 16) : listes paginées, triées et filtrées côté serveur
(état dans l'URL, taille de page mémorisée), export CSV compatible Excel (formules neutralisées, limité au
périmètre `module.export`, tracé), confirmations des actions sensibles, notifications, impression des fiches,
erreurs de validation affichées sous chaque champ, journal applicatif `console.audit`.

**Fidèles** (`/console/fideles`) — référentiel cloisonné par assemblée :
- recherche (nom, e-mail, téléphone, identifiant), filtres (assemblée, département, statut, sexe), tri, export ;
- fiche complète (identité, coordonnées, vie d'église, baptême, famille, profession), impression ;
- création (compte sans mot de passe : activation par « mot de passe oublié ») et modification, droits vérifiés
  par action et par assemblée ; liens familiaux limités au périmètre ;
- **transfert** historisé (règle métier extraite dans `fidele/transferts.py`, partagée avec l'ancien back-office) ;
- **corbeille** (suppression logique, restauration) — l'ancien back-office, lui, supprime encore définitivement ;
- **historique des modifications** lisible (auteur, date, champs avant / après, noms au lieu d'identifiants).

**Organisation** (`/console/organisation/assemblees`) : liste avec effectifs, modification (ville, pasteur,
coordonnées GPS) selon `organisation.update`, création réservée au niveau national.

**Paramètres** (`/console/parametres/…`) : rôles (matrice module × action, portée), attributions (recherche de
compte, portée contrôlée, activation / désactivation), fonctionnalités (activation globale ou assemblées pilotes),
journal d'audit (rôles, attributions, flags). Séparation des pouvoirs : personne ne modifie ses propres droits
(sauf super-utilisateur technique).

**Corrections trouvées pendant la recette**
- Attribution d'un rôle national impossible (validateur d'unicité DRF rendant l'assemblée obligatoire).
- Un échec d'envoi d'e-mail après un transfert renvoyait une erreur alors que le transfert était enregistré
  (risque de double transfert) : notifications désormais isolées et journalisées.

**Tests** : Django 4.2 — 98 tests OK (dont 13 du lot 02 : cloisonnement, droits par action, corbeille, transfert,
export, assemblées, paramètres, auto-attribution refusée) ; frontend — 9 tests Vitest OK ; recette navigateur en
local (liste, fiche, modification, transfert, historique, rôles, attribution).

### Lot 02 — vague 2 livrée (non déployée)

**Événements** (`/console/evenements`) : agenda en liste (à venir / passés, filtres, tri) ou **calendrier
mensuel** ; création / modification avec **récurrence** (quotidienne, hebdomadaire par jours, mensuelle,
annuelle — génération par la tâche existante, repli synchrone sans Celery) ; fiche avec **QR code de présence**
(téléchargement, impression, généré à la demande s'il manque), **inscriptions** (manuelles ou par scan mobile),
**présences** validables, retrait, export CSV ; suppression d'une occurrence seule.

**Formation** (`/console/formations`) : catalogue national (création / modification réservées au national),
sessions (dates, capacité, statut), inscriptions cloisonnées par l'assemblée du fidèle (capacité contrôlée,
doublons refusés), statut et note finale, **feuilles de présence** par module, taux de présence.

**Pastorale** : **modération des prières** (`/console/pastorale/prieres`) — masquage **réversible** avec motif
obligatoire des demandes et des commentaires (migration additive `fidele.0004`) ; l'API mobile ne sert plus un
contenu masqué qu'à son auteur ; l'auteur d'une prière anonyme n'est jamais affiché ; droit `pastorale.manage`.
**Eden** (`/console/pastorale/eden`) : fiançailles (création, suivi des sessions de conseil, statut) et registre
des mariages, cloisonnés par l'assemblée des conjoints.

**Rapports** (`/console/rapports`) : activité par assemblée sur une période (fidèles, nouveaux, transferts,
événements, participations, présences, inscriptions, prières, dons) — colonnes et lignes limitées aux droits,
totaux, export CSV (`rapports.export`).

**Corrections trouvées pendant la recette** : QR code absent des occurrences créées en masse (généré désormais
à la demande) ; paramètre `?format=` réservé par DRF (exports passés en `?export=csv`) ; retour à la page
demandée (avec ses filtres) après connexion.

**Tests** : Django 4.2 — 105 tests OK (dont 7 de la vague 2, contrôle de l'effet de la modération sur l'API
mobile) ; frontend — 13 tests Vitest OK ; recette navigateur locale (calendrier, fiche événement + QR,
inscription et présence, prières, rapport).

**À noter** : la modération exige le rôle Pasteur (ou tout rôle avec `pastorale.manage`) — l'accès transitoire
des comptes staff ne la donne pas. Les modules de formation se créent encore dans l'ancienne interface.

## 4. Lot 03 — application mobile 1.2.0 (build 20), non publiée

Base existante conservée : identifiant `com.allianceconnect.app`, signature de publication, Firebase, API v1.

| Exigence | Livré |
|---|---|
| MOB-01 Session persistante | Déjà en place (lot 1) — inchangé |
| MOB-02 Biométrie facultative | Verrouillage par empreinte / visage / code du téléphone, à l'ouverture et après 2 min d'absence ; activation confirmée par une authentification ; « Se déconnecter » toujours possible. Vérifié sur Samsung (invite système affichée, annulation sans effet) |
| MOB-05 / 06 Push | Déjà en place (premier plan, arrière-plan, rafraîchissement du jeton) — abonnements désormais pilotés par les préférences |
| MOB-14 Préférences de notification | Interrupteurs : verset du jour, prières, événements, annonces de mon église ; alerte si les notifications sont bloquées sur le téléphone |
| MOB-17 Mises à jour | Écran « Mise à jour nécessaire » (build < minimum) et proposition une fois par version (build < recommandé), réglés dans la console (Paramètres → Application mobile) |
| MOB-18 Paramétrage distant | `GET /api/v2/app/config/` (public, mis en cache 5 min) + flags `/api/v2/flags/` : l'onglet Prières suit le flag `prieres` ; mode maintenance ; dernier état connu hors ligne, rien de bloquant si le serveur ne répond pas |
| MOB-19 Accessibilité | Taille du texte (téléphone, 90 à 150 %), composants Material en français, bouton de déconnexion lisible |
| MOB-20 Suivi des plantages | Firebase Crashlytics en version publiée uniquement, sans donnée personnelle (activer Crashlytics dans la console Firebase) |
| Réglages | Thème clair / sombre / auto réellement appliqué (l'interrupteur précédent n'avait aucun effet), version réelle dans « À propos » |

**Tests** : 23 tests Flutter OK (dont paramétrage distant : obligation / proposition / cache hors ligne / ancien serveur ; barrière de mise à jour ; préférences) ; Django 106 tests OK ; recette sur Samsung S10+ (réglages, taille du texte, invite biométrique, version).

**Non traité dans ce lot** (dépend d'autres lots ou d'une décision) : navigation cible « Découvrir / Publier / Communauté »
(réseau social, lot 04 — aucun écran fictif), mode visiteur (MOB-04, API publiques à définir), audio en arrière-plan
et radio (MOB-11, lot 06), widgets (MOB-12), téléchargements (MOB-08), signalement / blocage (MOB-15, lot 04), iOS
(compte Apple Developer requis).

## 5. Lot 04 — vague 1 (non déployée) : Alliance ID et réseau social

**Alliance ID** (INN-16, cahier §8)
- Numéro permanent `ALC-000012845` (dérivé du compte, indépendant de l'assemblée) créé pour chaque compte ;
  attribution aux comptes existants par migration additive (`alliance_id.0002`).
- Carte digitale dans l'application (menu ⋮ → Ma carte Alliance ID) : QR **signé** (HMAC) contenant seulement
  le numéro et la version de la carte ; vérification depuis la console (Fidèles → Vérifier une carte, lecteur
  USB ou collage) ; **réémission** (révoque toutes les cartes précédentes), suspension, réactivation sur la fiche.
- **Rattachement** : demande depuis l'application, file dans la console (Fidèles → Rattachements), décision par
  les responsables de l'assemblée demandée (transfert historisé si déjà rattaché ailleurs), fidèle notifié.

**Réseau social** (INN-01 fil, INN-02 communautés, MOB-15 signalement / blocage) — derrière le flag
`reseau_social`, **désactivé** : rien ne change pour les utilisateurs tant qu'il n'est pas activé (globalement ou
pour des assemblées pilotes, Paramètres → Fonctionnalités).
- Fil : texte + 4 photos (5 Mo, formats contrôlés côté serveur), visibilité « toute la communauté » ou « mon
  assemblée », réactions (Amen, J'aime, Je prie), commentaires, suppression par l'auteur, limitation de débit.
- Groupes publics (adhésion libre) ou privés (adhésion validée), nationaux ou d'assemblée, responsables.
- Signalement (publication, commentaire, compte) et blocage réciproque (contenus invisibles dans les deux sens).
- Console : Communauté → Signalements (une décision clôt tous les signalements d'une même cible, motif
  obligatoire), Publications (masquage réversible), Groupes (création, membres, validation des demandes).
- Application : onglet **Communauté** (fil, groupes, publication avec photos) qui remplace l'onglet Agenda
  quand le flag est actif (l'agenda reste accessible depuis l'accueil) ; application 1.3.0+21.

**Tests** : Django 4.2 — 115 tests OK (dont 9 du lot 04 : carte signée, falsification, révocation, suspension,
rattachement et transfert, visibilité assemblée / groupe privé / masquage, blocage, signalements cloisonnés,
images invalides) ; console — 15 tests Vitest ; Flutter — 26 tests (fil, carte, erreurs serveur).

**Vague 1 — non fait** (traité en vague 2 ci-dessous) : messagerie (INN-03) et stories (INN-04) ;
recette sur téléphone des écrans sociaux (nécessite le serveur de staging : l'appareil de test ne peut pas
joindre le serveur local sans perdre la session de production) ; notifications push des réactions / commentaires.

### Lot 04 — vague 2 (non déployée) : messagerie, stories, doublons

**Messagerie** (INN-03, flag `messagerie`, désactivé)
- Conversations privées (une seule par paire) et collectives (administrateurs, 50 participants au plus) :
  texte, photos, messages vocaux, PDF (10 Mo), accusés de lecture (« Lu »), non-lus, suppression pour tous par
  l'auteur, sourdine, départ. Contact limité aux personnes de la même assemblée ou d'un groupe commun ; blocages
  respectés.
- **Temps réel** : WebSocket `wss://…/ws/messagerie/` (jeton JWT envoyé dans le premier message, jamais dans
  l'URL ; refus en 4401 sinon), couche Channels **Redis** en production (`CHANNELS_REDIS_URL`, base 2 par
  défaut) ; repli automatique de l'application sur un rafraîchissement toutes les 8 s ; push FCM **sans le
  contenu** des messages pour les participants hors ligne.
- Un participant peut signaler un message ; la modération le supprime pour tous. L'administration Django
  n'expose pas le contenu des messages privés.

**Stories** (INN-04, flag `stories`, désactivé) : photo (avec légende) ou texte sur fond coloré, 24 h, audience
communauté ou assemblée, réactions, liste des spectateurs pour l'auteur, signalement ; purge quotidienne
(03:30) des stories expirées depuis 7 jours, sauf celles visées par un signalement ouvert.

**Doublons Alliance ID** (Fidèles → Doublons) : détection par téléphone, nom + date de naissance, nom + assemblée,
identifiant d'e-mail ; décision « personnes distinctes » ou « même personne » (le compte en double est
désactivé et sa carte suspendue — **aucune donnée supprimée**), annulable ; cloisonné par périmètre.

**Application 1.4.0+22** : écran Messages (liste, nouvelle conversation, conversation en direct avec photo et
vocal), bandeau de stories en tête du fil, création et lecture des stories ; accès visibles seulement si les
flags sont actifs. Signaler / bloquer restent possibles dès qu'un espace (fil, messagerie ou stories) est ouvert.

**Tests** : Django 4.2 — 121 tests OK (dont WebSocket authentifié de bout en bout) ; console — 16 Vitest ;
Flutter — 27 tests.

**Déploiement** : nécessite de redémarrer les workers web (WebSocket) ; Traefik relaie les WebSocket sans
réglage particulier. Recette sur téléphone à faire sur staging.

## 5 bis. Lot 05 — vague 1 (non déployée) : portail communautaire web

**Portail public** (`portail-web/`, React PWA servie par Django sous `/portail/`, flag `portail`, **désactivé**)
- Accueil (verset du jour, prochains événements publiés, formations ouvertes, pages, liens vers les stores
  issus des paramètres mobiles), événements (à venir / passés, recherche, fiche, ajout à l'agenda .ics),
  assemblées (carte OpenStreetMap, recherche, « près de moi » par distance PostGIS, itinéraire), formations et
  sessions ouvertes (places restantes), lecteur Bible (versions, livres, chapitres, reprise de lecture),
  « Découvrir » (pages éditoriales), espace membre.
- **Données exposées** : uniquement le public — événements **publiés explicitement** (case « Publier sur le
  portail » de la console ; une série publiée publie toutes ses dates), assemblées (nom, ville, pasteur,
  position), formations actives, pages publiées. Aucune donnée de fidèle.
- **Référencement** : Django injecte pour chaque route titre, description, URL canonique, balises Open Graph /
  Twitter, données structurées `schema.org/Event` et un pré-rendu HTML lisible sans JavaScript ; `sitemap.xml`
  (`/portail/sitemap.xml`) et `/robots.txt`. **Non indexés** : espace membre, connexion, invitations, console
  (`X-Robots-Tag` + `noindex`), API. Portail fermé ⇒ `robots.txt` interdit tout.
- **Espace membre (vague 1)** : connexion par session avec le compte de l'application, carte Alliance ID (QR
  signé), invitations. Réponses privées jamais mises en cache ; le service worker ne garde hors ligne que l'API
  publique.
- **Invitation digitale (INN-27)** : lien `/portail/i/<jeton>` (non devinable), créé depuis le portail ou
  l'application (`POST /api/v2/portail/invitations/`, JWT accepté) ; seul le prénom de l'invitant est affiché ;
  compteur d'ouvertures ; désactivable par l'auteur. Partage natif, copie et WhatsApp.
- **Console** : module Communication → « Pages du portail » (création / publication réservées à la portée
  nationale `communication.*`), case de publication des événements, badge « Publié sur le portail ».
- **Avant ouverture** : les responsables Communication voient le portail en aperçu (bandeau, `noindex`, sans
  cache). Rollback : désactiver le flag `portail` (404 immédiat, `robots.txt` fermé).

**Migrations** (additives) : `event.0004_evenement_public` (défaut : non publié), `portail.0001` (pages,
invitations, historique), `portail.0002` (flag `portail`, désactivé).

**Tests** : Django 4.2 — 144 tests OK (dont 23 portail : exposition, SEO, échappement, noindex, sitemap,
invitations, RBAC des pages) ; console — 17 Vitest ; portail — 9 Vitest ; Flutter — 27 tests.
Application 1.4.0+22 installée sur le Samsung : fonctionne avec la production actuelle (flags inactifs).

**Vague 2 prévue** : espace membre complet (fil, prières, dons, messagerie web), prédications et médiathèque,
solidarité, partage depuis l'application vers le portail.

### Lot 05 — vague 2 (non déployée) : espace membre complet, prédications, invitation depuis l'application

**Espace membre web** (`/portail/espace/…`, session Django + CSRF, réponses privées jamais mises en cache ni
indexées) — onglets affichés selon les mêmes flags que l'application :
- **Communauté** (flag `reseau_social`) : fil, publication avec photos, réactions, commentaires, signalement,
  blocage, groupes. Les vues de l'API mobile sont **réutilisées telles quelles** sous des routes
  `/api/v2/portail/communaute/…` en version « session » : mêmes règles et mêmes flags ; les routes mobiles ne
  changent pas (le JWT est refusé côté portail, la session côté mobile — testé).
- **Prières** (flag `prieres`) : mur, demande (anonyme possible), « Je prie pour toi », encouragements, retrait de
  sa demande ; modération réversible respectée ; aucune adresse e-mail exposée.
- **Messages** (flag `messagerie`) : conversations, recherche de contacts, envoi texte / photo / vocal / PDF,
  accusés de lecture, suppression. Temps réel par WebSocket authentifié avec un **ticket signé de 60 s** délivré à
  la session (le cookie n'est pas utilisé par le WebSocket) ; repli automatique sur un rafraîchissement de 10 s.
- **Dons** (Paystack, comme l'application) : catégories et bornes, franc CFA par défaut, redirection **vers
  paystack.com uniquement** (contrôle serveur et navigateur), vérification serveur au retour (montant contrôlé),
  historique personnel ; un don anonyme n'est pas rattaché au compte.
- **Entraide** (signalements d'assistance) : demande transmise aux responsables de l'assemblée (circuit et
  notifications existants), suivi de ses seules demandes et de la réponse une fois résolue.

**Prédications** (`/portail/predications`, public, indexable) : dernières vidéos de la chaîne YouTube officielle,
lues côté serveur dans son flux public (aucune clé d'API, cache 30 min, copie de secours 7 jours), lecteur
intégré `youtube-nocookie`, bouton « Regarder le direct ». Chaîne, réseaux et contact se règlent dans la console
(Communication → Paramètres du portail, portée nationale). Identifiant de la chaîne @EGLISEABMCI relevé sur sa
page publique : `UCi2WIBsPCQycQK2NYwKA61Q` (vérifié : 15 vidéos lues).

**Application 1.5.0+23** : le bouton Partager de la fiche événement (jusqu'ici « à implémenter ») partage titre,
date et lieu et, si le portail est ouvert, un lien d'invitation personnel ; « Inviter un proche » dans le menu de
l'accueil (flag `portail`). Testée sur le Samsung avec la production actuelle (partage sans lien, portail fermé).

**Correctif** : une notification Firebase en échec ne bloque plus la publication d'une demande de prière
(application et portail).

**Tests** : Django 4.2 — 165 tests OK (dont 24 vague 2 : session / CSRF, cloisonnement mobile-web, flags,
prières, dons Paystack simulés, entraide, flux YouTube, WebSocket par ticket) ; console — 18 Vitest ; portail —
17 Vitest ; Flutter — 30 tests. Recette dans le navigateur sur données locales (publication, réaction,
suppression, lecture vidéo sans violation CSP).

**Non couvert dans cette vague** : stories et appels sur le web (application seulement), dons récurrents, reçus
numériques (cahier §12), médiathèque éditorialisée (lot 06).

## 5 ter. Lot 06 — vague 1 (non déployée) : rendez-vous pastoral, médiathèque, témoignages

**Rendez-vous pastoral** (INN-10, app `pastorale`, flag `rendez_vous`, désactivé)
- Console (Pastorale → Disponibilités) : le pasteur publie des créneaux (sur place, téléphone, visio), avec
  répétition hebdomadaire jusqu'à 12 semaines et sans chevauchement ; suppression impossible si un rendez-vous y
  est réservé.
- Membre (application 1.6.0 et portail → Mon espace → Rendez-vous) : réservation d'un créneau (confirmée
  d'emblée, sans double réservation : verrou + contrainte d'unicité) ou demande libre que le pasteur planifie ;
  motif, précisions confidentielles, téléphone, lien de visio ; annulation jusqu'à l'heure du rendez-vous ;
  3 rendez-vous actifs au plus.
- Console (Pastorale → Rendez-vous) : demandes, à venir, historique ; confirmer avec date / durée / mode / lien,
  décliner, annuler, honoré / absence. **Confidentialité** : réservé à `pastorale.*` (rôle Pasteur) sur
  l'assemblée — refusé aux administrateurs national et local, au super administrateur et au secrétariat (testé) ;
  les listes n'exposent pas les précisions ; chaque ouverture de fiche est tracée (sans le contenu).
- Notifications in-app + push **sans contenu confidentiel** (nouvelle demande, confirmation, refus, annulation,
  lien de visio) ; rappels la veille et une heure avant (tâche Celery toutes les 15 min).

**Médiathèque** (INN-13, INN-28, app `mediatheque`, flag `mediatheque`, désactivé)
- Contenus : vidéo YouTube (adresse ou identifiant accepté, lecteur sans cookie), audio / podcast (MP3, M4A,
  AAC, OGG ≤ 150 Mo), document PDF (≤ 25 Mo) ; orateur, date, série, références bibliques, description,
  téléchargement autorisé ou non ; national ou par assemblée (portée RBAC `mediatheque.*`), brouillon / publié,
  historique.
- Console (Médiathèque → Contenus) : création / modification / suppression, **import des vidéos de la chaîne
  officielle en brouillon** (vérifié sur la vraie chaîne : 15 vidéos importées), flux podcast.
- Diffusion : API publique `/api/v2/mediatheque/` (un jeton mobile expiré ne bloque pas la lecture), portail
  `/portail/mediatheque` (recherche, types, séries, fiche avec lecteur, audio, PDF ; données structurées
  VideoObject / AudioObject, sitemap), flux podcast RSS `/mediatheque/podcast.xml`, écran Médiathèque de
  l'application (lecteur YouTube, audio, PDF).

**Témoignages d'exaucement** (INN-09) : l'auteur marque sa demande « exaucée » et témoigne (application,
portail) ; ceux qui ont prié reçoivent une notification (titre seulement) ; filtre « Témoignages » sur le portail,
badge en modération. Champs ajoutés à l'API mobile (`exaucee`, `temoignage`, `is_mine`) sans rupture : les
anciennes versions de l'application les ignorent.

**Application 1.6.0+24** : Médiathèque et Rendez-vous pastoral (menu de l'accueil, selon les flags), témoignage
sur le mur de prières, notifications RENDEZ_VOUS et PRAYER_ANSWERED. Installée sur le Samsung (écran verrouillé :
recette visuelle à faire).

**Migrations** (additives) : `fidele.0005` (témoignages), `pastorale.0001-0002`, `mediatheque.0001-0002`.

**Tests** : Django 4.2 — 191 tests OK (dont 14 rendez-vous, 12 médiathèque / témoignages) ; console — 20 Vitest ;
portail — 20 Vitest ; Flutter — 35 tests. Recette locale : import YouTube réel, publication, fiche portail
(VideoObject), pages console Disponibilités / Rendez-vous.

**Vague 2 prévue** : parcours spirituel (plans de lecture, rappels — INN-07), journal spirituel privé (INN-11),
événements intelligents (programme, intervenants, attestations — INN-14), salons de prière programmés (INN-12).

### Lot 06 — vague 2 (non déployée) : parcours spirituel, journal privé, salons de prière, événements intelligents

**Parcours spirituel** (INN-07, app `spiritualite`, flag `parcours`) : plans de lecture **générés à partir des
livres et chapitres de la Bible enregistrée** (aucun contenu inventé), méditation quotidienne facultative rédigée
par l'équipe (Médiathèque → Plans de lecture, portée nationale ou par assemblée) ; le membre s'inscrit, lit le
jour (lien direct vers le lecteur Bible de l'application ou du portail), marque ses lectures, voit son retard ;
rappel quotidien à l'heure choisie, une fois par jour, seulement si la lecture n'est pas faite. **Suivi privé** : la
console ne voit que le nombre d'inscrits ; se désinscrire efface la progression.

**Journal spirituel** (INN-11, flag `journal`) : notes, références bibliques, favoris, recherche, export personnel
(texte ou JSON). **Strictement privé** : aucune vue console, aucune administration Django, aucun historique ;
chaque requête est limitée à son auteur (testé).

**Salons de prière** (INN-12, flag `salons_priere`) : rencontres d'intercession programmées (avec répétition
hebdomadaire), sujets d'intercession, modérateurs, ouverture à la communauté ou à l'assemblée, inscription
« Je participe » et rappel 20 min avant ; le **lien du salon audio** (Jitsi, Meet, Zoom… https uniquement) n'est
communiqué qu'aux inscrits, 15 min avant le début. Gestion : Événements → Salons de prière (`evenements.*`).

**Événements intelligents** (INN-14) : programme (séquences, intervenants, fonctions, salles) saisi dans la fiche
événement de la console et affiché sur le portail et dans l'application ; **attestation de présence PDF** (présence
enregistrée, événement terminé) téléchargeable par le participant (application, portail) et par l'équipe
(console), avec code signé et QR menant à la page publique de vérification `/attestations/<code>` (non indexée ;
invalide si la présence est retirée ou le code altéré).

**Application 1.7.0+25** : Parcours, Journal, Salons de prière (menu de l'accueil selon les flags), programme et
« Mon attestation de présence » sur la fiche événement, notifications PARCOURS et SALON_PRIERE. Correctif : les
rechargements d'écran de la 1.6.0 (rendez-vous, médiathèque) appelaient `setState` avec une `Future`
(assertion en mode debug) — corrigé partout. Installée sur le Samsung.

**Migrations** (additives) : `spiritualite.0001-0002` (flags `parcours`, `journal`, `salons_priere` désactivés),
`event.0005_programmeitem`.

**Tests** : Django 4.2 — 204 tests OK (dont 13 vie spirituelle / événements) ; console — 22 Vitest ; portail —
24 Vitest ; Flutter — 39 tests. Rendu de l'attestation PDF vérifié visuellement.

**Non couvert** : billetterie payante (lot 07 avec les finances), salons audio intégrés (WebRTC) — le salon reste
un service externe choisi par l'équipe.

## 5 quater. Lot 07 — vague 1 (non déployée) : solidarité, financement participatif, bénévolat

**Alliance Solidarité** (INN-17, app `solidarite`, flag `solidarite`) : demande d'aide (alimentaire, scolaire,
santé, logement, soutien familial, insertion) déposée par le membre (application, portail) ou par l'accueil pour
un fidèle ; **instruction** (prise en charge, avis interne), **décision** (aide accordée, montant, message) réservée
à `solidarite.manage`, **remises** successives (date, nature, montant), clôture ; journal du dossier. Identité
protégée : accès `solidarite.*` de l'assemblée seulement (refusé au secrétariat, au pasteur, au trésorier — testé),
consultation tracée, notifications sans détail, avis interne jamais montré au bénéficiaire, **statistiques et
export anonymisés** (numéro de dossier SOL-AAAA-NNNNN, aucun nom) ; consentement explicite à un témoignage.

**Financement participatif** (INN-21, app `financement`, flag `financement`) : campagnes (objectif, dates, image,
assemblée ou national) gérées par les finances (`finances.*`, rôle Trésorier) ; dons Paystack rattachés à la
campagne (application en JWT avec retour vers l'application, portail en session) — même initialisation et
vérification que les dons existants, catégorie dédiée « Financement participatif » retirée des listes de dons
généraux ; **progression** sur les seuls paiements confirmés ; **justificatifs** publiés (texte, montant utilisé,
pièce PDF / image) ; rapport mensuel et liste des dons en CSV (`finances.export`). Aucun nom de donateur public.
Pages publiques `/portail/campagnes` (référencées, sitemap) et bloc « Soutenir un projet » sur l'accueil.

**Bénévolat** (INN-20, app `benevolat`, flag `benevolat`) : missions (accueil, visites, don de sang, logistique,
enseignement, distribution solidaire, technique) avec places, compétences souhaitées, assemblée ; engagement /
désistement des membres (places garanties sous verrou), profil bénévole (compétences, jours, accepte d'être
sollicité) ; console (`solidarite.*`) : engagés et téléphones, confirmation, présence / absence, annulation
(bénévoles prévenus), **mobilisation** ciblée (profils de l'assemblée, compétence) une fois par 24 h ; rappel la
veille.

**Application 1.8.0+26** : Soutenir un projet (campagnes, justificatifs, don Paystack — redirection vers
paystack.com seulement), Alliance Solidarité (demande, suivi), Bénévolat (missions, engagement) ; menu de l'accueil
selon les flags ; notifications SOLIDARITE et BENEVOLAT. Installée sur le Samsung.

**Migrations** (additives) : `solidarite.0001`, `financement.0001-0002` (catégorie de don), `benevolat.0001-0002`
(flag `benevolat`), `fidele.0006_donation_campagne` (lien facultatif don → campagne).

**Tests** : Django 4.2 — 217 tests OK (dont 13 lot 07) ; console — 24 Vitest ; portail — 28 Vitest ; Flutter —
43 tests.

### Lot 07 — vague 2 (non déployée) : Alliance Emploi, Alliance Business, billetterie

Branches vérifiées : `v2/lot07-vague2` (backend, console, portail) et `v2/lot07-vague2` (Flutter) contiennent
tous les lots précédents. Ouvert aux fidèles et aux non-fidèles (compte sans assemblée : modération nationale).

**Alliance Emploi** (INN-18, app `emploi`, flag `emploi`) : profils recruteur (lien facultatif vers une fiche de
l'annuaire) et candidat ; offres (emploi, stage, alternance, mission, intérim, bénévolat) **modérées avant
publication** (`emploi_business.manage` de l'assemblée du recruteur, national sinon ; un contenu modifié repasse en
modération ; refus et retrait motivés) ; recherche par métier, mots-clés, lieu, contrat et expérience ; favoris ;
**alertes** (5 par compte) notifiées à la première publication ; candidatures et suivi des statuts (envoyée,
consultée, présélectionnée, entretien, retenue / non retenue, retrait), note privée du recruteur, message au
candidat. **CV PDF privés** : stockage `PRIVATE_MEDIA_ROOT` hors `/media/`, sans URL, contrôle de l'en-tête PDF
(5 Mo), téléchargement réservé au candidat et au recruteur de l'offre (jamais à la modération). Pages publiques
`/portail/emploi` (données structurées JobPosting, sitemap).

**Alliance Business** (INN-19, app `business`, flag `business`) : fiches entreprise / entrepreneur / artisan /
profession libérale / association (3 par compte) : présentation, logo, 6 photos, catalogue de services, contacts
(affichage public au choix), adresse et position ; **vérification administrative** (vérifier, refuser, suspendre ;
un changement de nom impose une nouvelle vérification) ; annuaire public des seules fiches vérifiées : recherche,
types, catégories, ville, **proximité** (PostGIS) ; favoris ; **mise en relation** (message et téléphone transmis
au seul titulaire, une demande par jour et par fiche). Les activités et compétences réutilisent le référentiel
existant `fidele.Competence` (libellé retrouvé sans tenir compte de la casse, aucun doublon ; **fusion** des
doublons en console). Pages publiques `/portail/annuaire`.

**Billetterie** (INN-14, app `billetterie`, flag `billetterie`) : catégories par événement (gratuit ou payant,
tarif, quota, maximum par commande, fenêtre de vente) ; **quotas** sous verrou de ligne (aucun dépassement, testé
avec 12 achats simultanés) ; **réservation temporaire** de 15 minutes, 2 commandes non payées au plus par personne
et par événement ; paiement **Paystack existant** (référence `BIL-…`, webhook signé existant étendu, vérification
serveur au retour, montant et devise contrôlés, traitements **idempotents**) ; échec et abandon libèrent les places ;
**expiration** (tâche toutes les 5 min) ; paiement tardif : places réattribuées si libres, sinon commande « à
rembourser » ; **remboursement** Paystack (`finances.update`) ; **rapprochement** quotidien (et à la demande en
console) ; billets **PDF** et **QR signés** (clé serveur) ; contrôle d'entrée en console (QR, caméra, code saisi)
**anti-double scan** par mise à jour atomique (testé avec 8 contrôleurs simultanés), chaque tentative journalisée,
présence enregistrée pour les fidèles (attestation) ; portefeuille « Mes billets » (à venir, historique),
notifications (billets prêts, paiement confirmé, remboursement).

**Console** : Emploi et Business (offres à modérer, fiches à vérifier, compétences et activités), Événements →
Billetterie (catégories, ventes, commandes, export des participants, remboursements, rapprochement, contrôle).
**Portail** : Emploi, Annuaire (menu affiché si ouverts), billets sur la page événement ; espace membre « Mes
billets », « Emploi » (candidatures, profil et CV, alertes, favoris, « Je recrute »), « Business » (fiches, photos,
services, demandes reçues).

**Application 1.9.0+27** : Alliance Emploi (offres, candidature avec dépôt du CV PDF, suivi), Annuaire Business
(fiche, contacts, mise en relation), Billets (achat depuis l'événement, Paystack puis « J'ai payé : vérifier »,
« Mes billets » avec QR) ; menu et notifications EMPLOI, BUSINESS, BILLETTERIE selon les flags. Installée sur le
Samsung (démarrage vérifié ; nouveaux écrans masqués tant que les flags de production sont fermés).

**Migrations** (additives, aucune table existante modifiée) : `emploi.0001`, `business.0001`, `billetterie.0001`,
`billetterie.0002` (flag `billetterie`, fermé) ; flags `emploi` et `business` déjà présents (fermés).

**Tests** : Django 4.2 — 238 tests OK (21 nouveaux, dont concurrence réelle quotas / scans) ; console — 26 Vitest ;
portail — 32 Vitest ; Flutter — 47 tests (seul `test/widget_test.dart`, vide depuis 1.1.0, ne compile pas).
Recette navigateur locale : offres, fiche, billet gratuit → QR → contrôle (2e passage refusé), modération.

**Reste** (lot suivant) : CVthèque consultable par les recruteurs (consentement), carte de l'annuaire, billets
nominatifs transférables, scan depuis l'application des équipes.

## 5 quinquies. Lot 08 (non déployé) : Academy, quiz bibliques, Kids, mentorat

Préalable : intégration cumulative vérifiée (toutes les branches `v2/*` sont ancêtres de `v2/lot08`, backend et
Flutter) ; `test/widget_test.dart` remplacé par un vrai test de fumée (application complète, écran de connexion
sans session, routes des modules) ; dernier avertissement de l'analyse Flutter (code mort) supprimé.

**Vague 1 — Alliance Academy** (INN-22, app `academy`, flag `academy`) : réutilise le catalogue `formation` (aucune
table formation modifiée) — un parcours devient un cours en ligne : chapitres, ressources texte / vidéo YouTube
(lecture sans cookie) / audio / PDF, évaluations (questions à choix, tentatives limitées, bonnes réponses dévoilées
après réussite ou dernière tentative), inscriptions individuelles (cours ouvert à tous ou réservé aux fidèles de
l'assemblée), progression, **certificat PDF à QR** vérifiable sur `/certificats/<code>`. **Espace formateur**
(portail) : contenus et suivi des apprenants ; même éditeur dans la console (`formation.update`) ; publication
réservée aux responsables. Pages publiques `/portail/academy` (SEO, plan du site).

**Vague 1 — Quiz bibliques** (INN-23, app `quiz`, flag `quiz`) : banque administrable (référence biblique sur les
66 livres LSG, niveau, thème) ; rédaction `formation.update`, **validation** `formation.manage`, toute modification
repasse en relecture ; 37 questions initiales aux références vérifiées, **importées « à valider »** ; quiz du jour
(5 questions validées les moins récemment utilisées, tirage unique), entraînement par niveau (dont Enfants),
challenges par assemblée ou nationaux avec classement, corrections avec référence et texte du verset (si la Bible
est en base), séries et 7 badges (podium attribué chaque nuit).

**Vague 2 — Alliance Kids** (INN-24, app `kids`, flag `kids`) : profils enfants dans le compte du parent (prénom,
année, avatar ; 3 à 12 ans ; jamais publics), **code parent** haché (blocage 15 min après 5 essais) exigé pour
modifier les profils et quitter le mode enfant ; contrôle parental : minutes par jour, plage horaire, types
autorisés ; contenus par tranche d'âge (histoires, chants, vidéos, jeux) **validés** par `formation.manage` ; jeux :
quiz junior (questions « Enfants » validées) et verset à remettre dans l'ordre ; journal de 14 jours pour le
parent. Ni messagerie, ni commentaire, ni publicité, ni lien sortant ; console : statistiques agrégées seulement.
Mode enfant plein écran (portail) / retour bloqué sans code (application).

**Vague 2 — Mentorat et discipulat** (INN-25, app `mentorat`, flag `mentorat`) : candidatures de mentors (fidèles)
validées par la pastorale (`pastorale.manage`), demandes (fidèles et non-fidèles, assemblée choisie ; message
confidentiel jamais notifié), attribution avec capacité du mentor, **parcours** (modèles « Préparation au
baptême » et « Premiers pas de disciple » importés **désactivés**, cours Academy recommandé), objectifs, notes
privées ou partagées, **rencontres = rendez-vous de la pastorale existante** (rappels, liste « mes rendez-vous »).

**Console** : Formation → Alliance Academy, Quiz bibliques, Alliance Kids ; Pastorale → Mentorat et discipulat.
**Portail** : Academy, espace « Mes cours » (dont espace formateur), « Quiz », « Kids », « Mentorat ».
**Application 1.10.0+28** : Academy, Quiz, Kids (espace parent, mode enfant), Mentorat ; installée sur le Samsung
(démarrage vérifié).

**Migrations** (additives) : `academy.0001`, `quiz.0001-0002` (banque, badges, flag `quiz`), `kids.0001`,
`mentorat.0001-0002` (flag `mentorat`, modèles) ; flags `academy` et `kids` déjà présents ; tous fermés.

**Tests** : Django 4.2 — 252 tests OK (14 nouveaux) ; console — 30 Vitest ; portail — 36 Vitest ; Flutter — 55 tests
(tous verts, test de fumée compris). Recette navigateur locale : inscription → leçon → évaluation → certificat,
quiz du jour, code parent → profil → mode enfant plein écran, modèles de parcours en console.

**À valider avant ouverture** : relecture des 37 questions et des modèles de parcours ; contenus Kids à produire
(aucun contenu fictif livré) ; un rôle « pastorale nationale » pour gérer les modèles nationaux ; avis juridique
sur les comptes enfants.

## 5 sexies. Lot 09 (non déployé) : IA spirituelle, prédications, traduction, copilote

Socle (app `ia`) : SDK officiel Anthropic (`anthropic>=1.17`, Python 3.11 en production), modèle
`claude-opus-5-5` (raisonnement adaptatif, effort réglé par fonction), **repli serveur** en cas de refus du modèle
(`fallbacks: "default"`), mise en cache du préfixe stable (consignes + outils), erreurs typées traduites en messages
clairs, **quotas quotidiens** par personne (assistant 30, copilote 60), **journal de consommation sans contenu**
(jetons, cache, coût estimé). Clé `ANTHROPIC_API_KEY` lue dans l'environnement, jamais journalisée ; sans clé, les
fonctions IA affichent « non configuré ». Boucle d'outils hébergée dans Django (API Messages) : les outils lisent
directement la base avec les droits de la personne ; aucun appel réel n'est fait par les tests (client simulé).

**INN-05 Assistant spirituel** (flag `ia`) : outils sur la Bible en base (recherche, passage exact Louis Segond),
enseignements publiés de la médiathèque et orientation vers un pasteur ; citations exactes affichées avec leur
texte, mention « généré par IA », jamais présenté comme une révélation ni comme un substitut au pasteur ; détresse
détectée (et consigne au modèle) → numéros d'urgence (`IA_URGENCES`, à confirmer) et rendez-vous pastoral proposé ;
historique **strictement privé**, supprimable, purgé après 90 jours d'inactivité ; le nom du membre n'est jamais
transmis. Portail (dictée vocale du navigateur si disponible) et application (lecture à voix haute, dictée par le
clavier).

**INN-30 Copilote administratif** (console, `ia.view`) : outils en lecture seule exécutés avec les droits RBAC
(tableau de bord, rapport par assemblée, événements à venir, éléments à traiter), **agrégats seulement**, aucune
modification ni envoi ; brouillons de communication ; page Consommation (`ia.manage`).

**INN-06 Prédications intelligentes** : import de la transcription (WebVTT / SRT horodatés — par exemple exportés de
YouTube Studio — ou texte ; aucune transcription automatique de l'audio), analyse en sortie structurée : résumé,
chapitres horodatés, versets cités complétés avec le texte LSG en base, fiche de méditation, thèmes ; **relecture
humaine** (`mediatheque.update`) puis publication (`mediatheque.manage`) ; portail : synthèse sous la prédication
(chapitres qui relancent la vidéo au bon moment), recherche plein texte française dans les transcriptions,
sous-titres .vtt ; application : synthèse sous la prédication.

**INN-08 Traduction** : anglais, dioula et baoulé (ces deux derniers expérimentaux) du résumé, de la fiche et des
sous-titres, par lots alignés (alignement vérifié) ; relecture et publication ; .vtt / .srt téléchargeables.

**Application 1.11.0+29** construite (assistant, synthèses) ; non installée : Samsung déconnecté.

**Migrations** (additives) : `ia.0001-0002`. **Tests** : Django 4.2 — 263 OK (11 IA, client simulé) ; console 33 ;
portail 38 ; Flutter 57. Recette navigateur locale sans clé : import VTT (3 sous-titres horodatés), états « non
configuré » du copilote, de la consommation et de l'assistant.

**À valider avant ouverture** : contrat et conditions de traitement des données avec Anthropic (données
spirituelles, CNIL / ARTCI), budget et quotas, numéros d'urgence, rôle `ia.*` à attribuer, relecture par locuteurs
pour le dioula et le baoulé, outil de transcription automatique (prestataire à choisir).

## 5 septies. Lot 10 (non déployé) : finalisation, recette, préparation production, refonte UX Flutter

Décision : **NO-GO production, GO staging** — détail et conditions dans `docs/GO_NO_GO_PRODUCTION.md`, procédure dans
`docs/DEPLOIEMENT_V2.md`.

- **Consolidation** : balayage automatique de toutes les routes GET de l'API sous 7 profils (anonyme → national) ;
  6 erreurs 500 corrigées (vue de vérification e-mail dj-rest-auth sans gabarit, vues de détail héritant d'un GET de
  liste : challenges, compétences, rôles, modèles de mentorat, décisions de doublons). Migrations vérifiées sur base
  vierge et sur une base à l'état de `origin/main` peuplée (formation bloquée en 0001 en production) : données
  conservées, slugs complétés. Demande de prière **privée** (INN-09) : visible de l'auteur et des pasteurs de
  l'assemblée, notification sans contenu, jamais diffusée.
- **Staging et sécurité** : commande `anonymiser_base` (refus hors `DJANGO_ENV=dev/staging` et sur la base de
  production), `docker-compose.staging.yml` + `.env.staging.example` (projet, volumes, Redis, Celery, Firebase de test
  distincts), `scripts/sauvegarde.sh` / `restauration.sh` testés, `/healthz/profond`, `EXTRA_ALLOWED_HOSTS`,
  `check --deploy` sans avertissement, aucun secret serveur suivi.
- **IA** : plus aucun repli vers un autre modèle (garde-fous intacts) ; fournisseur configurable (API Claude, Claude
  Platform on AWS, Bedrock, Google Cloud, Vertex, Foundry) ; modèle, effort, quota et activation **par fonction** et
  numéros d'urgence modifiables dans la console (national, `ia.manage`) ; **plafond de dépense mensuel global**
  (modèle sans tarif compté au plus cher) ; références bibliques des réponses vérifiées dans la Bible en base et
  signalées sinon ; **transcription automatique** de l'audio des prédications (Whisper HTTP auto-hébergé, tâche
  Celery) ; **dictée vocale native** dans l'application. Essai réel impossible : aucune clé de test disponible.
- **Refonte UX/UI Flutter 1.12.0+30** : design system Material 3 (Plus Jakarta Sans + Inter, indigo/or, clair et
  sombre, composants réutilisables, animations, squelettes) ; navigation **Accueil | Découvrir | Publier (+) |
  Communauté | Profil** ; accueil en réseau social (stories, publication rapide, méditation du jour avec lecture
  audio, raccourcis, fil avec réactions/commentaires, vidéos et événements intercalés) ; **Découvrir** regroupe les
  innovations en 7 univers avec recherche et accès rapides (fin du menu de 20 entrées) ; **Publier** ouvre
  publication, témoignage, story, prière, offre d'emploi, entreprise, demande d'aide ; écrans refaits : connexion,
  inscription (2 étapes), profil (en-tête, carte, espaces, apparence), Bible (chapitre complet — un seul verset
  s'affichait —, verset défilé), prières (cartes, option privée), messagerie, agenda, médiathèque, assistant (bulles,
  citations tapables, audio, dictée, historique), emploi/business, dons, notifications. Écrans hérités repris :
  onboarding (17 → 6 écrans, identité ABMCI + présentation 2.0), signalements (onglets en pastilles, bouton
  « Signaler »), formations, campagnes, solidarité, bénévolat, assemblées (carte, liste, détail), annonces, paramètres,
  sécurité ; couleurs figées et police Poppins remplacées par le thème (mode sombre cohérent). Captures avant/après et
  recette sur Samsung (backend local, flags activés) : publication réelle depuis « Publier » vérifiée de bout en bout.
- **Recette E2E finale (27 novembre 2026)**, ordre mobile → backend → console → portail → transversal, sur le
  backend local servi en ASGI (Uvicorn), données de recette, capture SMTP locale, aucun appel extérieur :
  - *Mobile (Samsung)* : les 28 fonctionnalités du catalogue s'ouvrent sans erreur ni réponse HTTP ≥ 400 ; réaction,
    commentaire, story et prière privée créés depuis l'appareil ; hors ligne : cache conservé, reprise au retour du
    réseau ; expiration de session → retour propre à la connexion. Corrigé : options Anonyme / Privée de la demande de
    prière masquées par le bouton fixe (une prière « privée » partait publique) ; « Mes dons » + reçu PDF ajoutés et
    vérifiés sur l'appareil (téléchargement, partage, contenu du reçu) ; **centre de notifications** : seuls 5 types
    étaient reconnus (« Notification » générique, appui sans effet pour dons, emploi, solidarité, billets,
    rendez-vous, mentorat…) — règles uniques pour la liste et les push, libellé et icône par famille, ouverture de
    l'écran précis (offre, « Mes candidatures », fiche pro, cours, signalement, verset) ; 28 fonctionnalités
    reparcourues sans erreur sur la build finale.
  - *Backend* : 263 → 231 tests expliqué (40 tests `api` plus découverts faute de `api/__init__.py`) et corrigé ;
    test WebSocket stabilisé (drapeaux effacés par un `TransactionTestCase`) ; WebSockets réellement servis par
    Uvicorn (`websockets` ajouté aux dépendances, la messagerie temps réel renvoyait 404 sous WSGI).
  - *Console* : 37 pages SPA (13 modules) + pages IA + 28 pages en accès transitoire parcourues sans erreur ni appel en
    échec ; nouvelle page **Dons** (filtres, totaux par statut, « à vérifier », rapprochement, export réservé) ;
    intitulés « (ancienne interface) » ; barres d'actions qui débordaient à 375 px corrigées.
  - *Portail* : 13 pages publiques + 404 et 20 pages de l'espace membre parcourues (titres, SEO, 375 px sans
    débordement, PWA vérifiée côté serveur). Ajoutés : **inscription web** et **mot de passe oublié** (mêmes règles que
    l'application, sans énumération), **reçu PDF** des dons, notification à la confirmation d'un don, onglet courant
    toujours visible sur mobile ; page de confirmation d'e-mail habillée.
  - *Transversal* : 8 chaînes, 43 étapes vertes (`scripts/recette/chaines_e2e.py`, rejouable sur le staging) —
    inscription → validation → accès ; publication → modération → diffusion → interactions ; RDV → confirmation →
    rappel ; événement → billet QR → contrôle → attestation ; aide → décision → notification ; formation →
    évaluation → certificat ; emploi → candidature → suivi ; paiement → webhook signé → reçu → rapprochement
    (**simulé** : pas de sandbox Paystack).
  - *Anomalies corrigées en plus* : une adresse non vérifiée pouvait être réinscrite (**second compte avec le même
    e-mail**, application comprise) ; lien de réinitialisation et page de retour Paystack **codés en dur vers la
    production** (un staging y renvoyait ses utilisateurs) et liens de stores fictifs ; commentaire non notifié à
    l'auteur ; vérification manuelle d'un don sans notification ; noms accessibles erronés ; définitions en double
    dans `api/views.py`.
  - *Nettoyage* : 20 fichiers Dart jamais importés, 4 dépendances qu'ils étaient seuls à utiliser (`dio`,
    `jwt_decoder`, `workmanager`, `flutter_background_service`), la déclaration de service Workmanager (classe
    inexistante) et la permission `FOREGROUND_SERVICE_DATA_SYNC` (aucun service de premier plan), 6 images et une
    base SQLite sans référence, 3 utilitaires du portail ; avertissements d'analyse Flutter ramenés à zéro.
- **Tests** : backend 278/278 ; console 35 (12 fichiers) + build ; portail 42 (9 fichiers) + build ; Flutter
  64/64 (dont chaque type de notification émis par le backend), `flutter analyze` sans erreur ni avertissement ; APK profil compilé (AAB reporté, à la demande).

## 6. Déploiement de la console (quand validé)

Le code est monté dans le conteneur (`.:/app`) : la build doit exister sur l'hôte.
```bash
docker run --rm -v "$PWD/console-web":/w -w /w node:22-alpine sh -c "npm ci && npm run build"
docker compose exec -T abmciweb python manage.py migrate rbac  # aucune migration nouvelle au lot 02
```
La console est alors disponible sur `https://<domaine>/console/`. Attribuer les rôles dans Django Admin → « Rôles et fonctionnalités ».

Portail (lot 05), même principe :
```bash
docker run --rm -v "$PWD/portail-web":/w -w /w node:22-alpine sh -c "npm ci && npm run build"
docker compose exec -T abmciweb python manage.py migrate event portail
```
Puis rédiger les pages, publier des événements, renseigner la chaîne YouTube (Communication → Paramètres du
portail) et activer le flag `portail` (Paramètres → Fonctionnalités). La vague 2 modifie le consommateur
WebSocket de la messagerie (ticket du portail) : redémarrer les workers web.

Lot 06 : `python manage.py migrate fidele pastorale mediatheque spiritualite event`, redémarrer **Celery beat**
(rappels des rendez-vous, des lectures et des salons), publier créneaux, contenus et plans, puis activer les
flags `rendez_vous`, `mediatheque`, `parcours`, `journal` et `salons_priere`.

Lot 07 : `python manage.py migrate fidele solidarite financement benevolat`, redémarrer Celery beat (rappels des
missions), attribuer les rôles (Trésorier pour les campagnes, `solidarite.manage` pour les décisions d'aide), puis
activer les flags `solidarite`, `financement` et `benevolat`.

Lot 07, vague 2 : `python manage.py migrate emploi business billetterie` ; **monter `PRIVATE_MEDIA_ROOT`** (CV) sur
un volume persistant **non servi** par le serveur web (par défaut `<projet>/private_media`, exclu de Git et de
l'image) ; redémarrer Celery beat (expiration des réservations toutes les 5 min, rapprochement quotidien) ;
vérifier que le webhook Paystack pointe toujours sur `/api/paystack/webhook/` ; attribuer `emploi_business.*`
(modération, vérification) ; tester un paiement en mode sandbox ; puis activer `emploi`, `business`, `billetterie`.

Lot 08 : `python manage.py migrate academy quiz kids mentorat` ; redémarrer Celery beat (quiz du jour à 00:05,
badges « Podium » à 00:20) ; faire valider les questions (`formation.manage`), produire et valider les contenus
Kids, relire et activer les modèles de parcours ; mettre des parcours en ligne et désigner les formateurs ; puis
activer `academy`, `quiz`, `kids`, `mentorat`.

Lot 09 : reconstruire l'image (dépendance `anthropic`), `python manage.py migrate ia` ; renseigner
`ANTHROPIC_API_KEY` (secret, jamais dans Git) et, au besoin, `IA_MODELE`, `IA_QUOTA_ASSISTANT`, `IA_QUOTA_COPILOTE`,
`IA_URGENCES` ; redémarrer Celery (analyses et traductions de fond) et Celery beat (purge des conversations à
03:10) ; attribuer `ia.view` / `ia.manage` ; tester sur quelques prédications ; puis activer le flag `ia`.


## Contrôle final GO / NO-GO (28/11/2026)

Rapport complet : [`PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md) (scores par composant, vulnérabilités restantes,
matrice validé / simulé / bloqué, checklist stores et déploiement). Décision : **NO-GO production, GO staging**.

- Dépendances : Django 4.2 (fin de support) → **5.2.19 LTS**, DRF 3.18, allauth 65.14, dj-rest-auth 7.2, PyJWT 2.15,
  Pillow 13, cryptography 50… ; pip-audit 201 → 0 vulnérabilité connue.
- Corrigé : WebSocket générique anonyme retiré (+ contrôle d'origine), suppression de compte complète (acheteurs de
  billets, fichiers, historique), limitation de débit partagée (Redis) et non contournable (`NUM_PROXIES`), révocation
  des JWT au changement de mot de passe, noms imprévisibles pour les fichiers privés, clés de service exclues de
  `collectstatic`, `assetlinks.json` ; mobile : mot de passe plus mémorisé, sauvegarde cloud désactivée.
- Paystack en mode test réel (initialisation, vérification) ; paiement complet et webhook à rejouer sur le staging.
- Tests : backend 286/286, console 35, portail 42, Flutter 64/64 ; test de charge local sans erreur 5xx.

## 7. Matrice des 30 innovations

Légende : **Existant** (en production) · **Partiel** (base présente, à compléter) · **À développer** · colonne « Testé » = tests automatisés ou recette appareil existants · colonne « Recette finale » : **Recetté** (parcours réel : appareil, navigateur ou HTTP de bout en bout), **Simulé** (service externe remplacé : paiement par webhook signé, IA simulée), **Bloqué** (dépend d'un accès externe absent).

| ID | Module | Statut | Existant réutilisable | Testé | Recette finale (27/11) |
|---|---|---|---|---|---|
| INN-01 | Fil d'actualité | Livré (non déployé) | Fil communautaire (texte, photos, réactions, commentaires) — lot 04 ; accueil de l'application en réseau social, publication rapide (lot 10) ; reste : vidéos et partages dans les publications | Oui (API + console + Flutter) | Recetté (appareil, chaîne B, portail) |
| INN-02 | Communautés | Partiel | Groupes publics / privés, adhésions, responsables — lot 04 | Oui (API + console) | Recetté (écrans app, console) |
| INN-03 | Messagerie | Partiel | Conversations privées / collectives, temps réel, vocaux, lecture (lot 04 v2), messagerie web du portail (lot 05 v2) ; reste : appels | Oui (API + WebSocket + Flutter + Vitest) | Recetté (WebSocket ASGI, app, portail) ; push bloqué (Firebase) |
| INN-04 | Stories | Existant (non activé) | Stories 24 h, audience, vues, réactions (lot 04 v2) ; en tête de l'accueil et dans « Publier » (lot 10) | Oui (API + Flutter) | Recetté (story créée depuis l'appareil) |
| INN-05 | Assistant spirituel | Livré (non déployé) | Réponses fondées sur la Bible en base et les enseignements publiés, citations exactes, historique privé, orientation pastorale et urgences, voix (lot 09) ; dictée vocale native, citations vérifiées, paramètres et plafond console (lot 10) | Oui (API simulée + portail + Flutter) — essai réel en attente d'une clé | Bloqué (aucune clé IA) ; écrans recettés, réponses simulées en tests |
| INN-06 | Prédications intelligentes | Livré (non déployé) | Transcription importée (VTT/SRT), résumé, chapitres, versets, fiche de méditation, relecture, recherche plein texte (lot 09) ; transcription automatique de l'audio (lot 10, service Whisper à fournir) | Oui (API simulée + console + portail + Flutter) | Simulé (IA simulée) ; transcription bloquée (service Whisper) |
| INN-07 | Parcours spirituel | Livré (non déployé) | Plans de lecture, méditations, rappel quotidien, suivi privé (lot 06 v2) ; **guide de prière refondu** (28/11/2026) : couvertures par catégorie, frise du programme, journée en temps guidé Lire → Méditer → Prier (minuteur) → Réfléchir → Appliquer → Noter puis célébration, vue complète, application et portail ; catalogue officiel de 18 plans complets, validation pastorale des enseignements, publication programmée, campagnes, groupes de lecture, notes privées, rattrapage, statistiques agrégées, onglets Bible / Plans / Mes lectures et widget Android (INN-32) | Oui (API + console + portail + Flutter) | Recetté (HTTP de bout en bout console/pastorale/portail ; Samsung : onglets et accès sans compte) ; recette connectée sur l'appareil à faire ; méditations du catalogue à rédiger et valider ; widget iOS non livré |
| INN-08 | Traduction | Livré (non déployé) | Sous-titres, résumé et fiche en anglais, dioula et baoulé (expérimentaux), relecture humaine, .vtt / .srt (lot 09) | Oui (API simulée + console + portail) | Simulé (IA simulée) |
| INN-09 | Mur de prières | Livré (non déployé) | Demandes publiques / anonymes, « Je prie pour toi », commentaires, audio, modération réversible (lot 02), mur web (lot 05 v2), témoignages d'exaucement (lot 06) ; demandes privées réservées aux pasteurs (lot 10) | Oui (API + appareil + Vitest + Flutter) | Recetté (prière privée depuis l'appareil) |
| INN-10 | Rendez-vous pastoral | Existant (non activé) | Disponibilités, réservation, demande libre, confirmation, rappels, annulation, sur place / téléphone / visio, confidentialité tracée (lot 06) | Oui (API + console + portail + Flutter) | Recetté (chaîne C : confirmation, rappel) |
| INN-11 | Journal spirituel | Existant (non activé) | Notes privées, références, favoris, recherche, export texte / JSON (lot 06 v2) | Oui (API + portail + Flutter) | Recetté (app, portail) |
| INN-12 | Salons de prière 2.0 + Live Bible | Livré (non déployé) | Salle intégrée LiveKit (SFU WebRTC) : jetons temporaires délivrés par Django, audio d'abord, vidéo facultative, organisation par tout membre (immédiat, programmé, récurrent ; public, assemblée, groupe, privé), invitations sans énumération, rappels J-1/H-1/15/5 min/début idempotents, annonce console, modération sans activation à distance, webhooks signés idempotents, protection des mineurs, anti-spam et limitation de débit, aucun enregistrement ; Live Bible collaborative (Channels : état versionné, pilotage vérifié, confier/reprendre, retour automatique, propositions, préparation, carnet, projection signée) ; console (supervision, journal, statistiques) ; portail ; application ; liens externes et format de liste conservés pour l'application publiée ; **interface immersive** (28/11/2026) : salle plein écran sombre/clair, en-tête direct/chrono/participants/qualité réseau, cartes avec photo de profil, rôle et état micro/caméra, halo et indicateur vocal pilotés par les événements LiveKit, grille adaptative et modes galerie/intervenant/conférence, barre de commandes à libellés, Bible collaborative permanente (miniatures, lecteur désigné, affichage automatique), panneaux participants/modération/discussion, réactions animées, bandeau de reconnexion, économie de données, séance persistante avec mini-lecteur (application et portail), promotion co-organisateur visible immédiatement | Oui (API + WebSocket + console + portail + Flutter) | Recetté localement avec un vrai serveur LiveKit : navigateur + Samsung dans la même salle (micro réel publié, coupure à distance, parole donnée sans réactivation, discussion dans les deux sens, Live Bible suivie, délégation acceptée, surlignage, retour automatique, projection, fin de séance, webhooks et présences) ; charge Django locale 500 puis 2 500 participants sans erreur (28/11 soir : diffusion Live Bible p95 0,84 s à 500, p95 6,3 s à 2 500 sur un seul processus en mémoire — à remesurer avec Redis et plusieurs workers) ; serveur LiveKit v1.9.1 requis (v1.8.4 boucle avec livekit-client web 2.25). **Non validé** : serveur LiveKit de production, TURN/TLS et UDP mobile réels (essai mobile en TCP via USB), test de charge du serveur média (`lk load-test`), multi-nœuds, iOS (non compilé), notifications FCM réelles |
| INN-13 | Église en ligne | Partiel | Hub YouTube, prédications du portail (lot 05 v2), médiathèque éditorialisée avec références bibliques et podcasts (lot 06) ; reste : commentaires des replays | Oui (flux réel + tests) | Recetté (pages prédications, médiathèque) |
| INN-14 | Événements intelligents | Livré (non déployé) | Événements, récurrence, QR de présence, inscriptions et présences (lot 02), programme et intervenants, attestations PDF vérifiables (lot 06 v2), billetterie gratuite / Paystack, quotas, PDF et QR signés, contrôle anti-double scan, remboursements et rapprochement (lot 07 v2) | Oui (API + console + portail + Flutter) | Recetté (chaîne D : billet QR, contrôle, attestation) ; billet payant simulé |
| INN-15 | Cartographie | Livré (non déployé) | Assemblées géolocalisées (PostGIS), carte OpenStreetMap publique et « près de moi » (lot 05) ; carte, liste et détail dans l'application (lot 10) | Oui (API portail) | Recetté (carte portail et application) |
| INN-16 | Alliance ID | Existant (non déployé) | Numéro permanent, carte à QR signé révocable, rattachements, doublons (lot 04) | Oui (API + console + Flutter) | Recetté (chaîne A, carte du portail) |
| INN-17 | Alliance Solidarité | Existant (non activé) | Demandes d'aide, instruction, décision, remises, suivi, statistiques anonymisées (lot 07) ; signalements d'assistance (lot 05 v2) | Oui (API + console + portail + Flutter) | Recetté (chaîne E : décision, notification) |
| INN-18 | Alliance Emploi | Livré (non déployé) | Offres modérées, profils, CV privés, candidatures et suivi, favoris, alertes, recherche (lot 07 v2) | Oui (API + console + portail + Flutter) | Recetté (chaîne G : modération, candidature, suivi) |
| INN-19 | Alliance Business | Livré (non déployé) | Annuaire vérifié, fiches (photos, services, contacts, position), recherche et proximité, favoris, mise en relation, référentiel commun des compétences (lot 07 v2) | Oui (API + console + portail + Flutter) | Recetté (écrans app, portail, console) |
| INN-20 | Bénévolat | Existant (non activé) | Missions, engagements, profil (compétences, disponibilités), mobilisation ciblée, présences, rappels (lot 07) | Oui (API + console + portail + Flutter) | Recetté (écrans app, portail, console) |
| INN-21 | Financement participatif | Existant (non activé) | Campagnes, objectifs, dons Paystack, progression, justificatifs, rapports (lot 07) ; reçu PDF de chaque don confirmé (application, portail, lot 10) ; reste : mentions fiscales à valider | Oui (API + console + portail + Flutter) | Simulé (webhook signé, pas de sandbox Paystack) ; reçus recettés |
| INN-22 | Alliance Academy | Livré (non déployé) | Formations, sessions, présences (lot 02) ; cours en ligne (chapitres, vidéo, audio, PDF), évaluations, progression, certificats PDF à QR, espace formateur (lot 08) | Oui (API + console + portail + Flutter) | Recetté (chaîne F : évaluation, certificat) |
| INN-23 | Quiz bibliques | Livré (non déployé) | Banque validée à références bibliques, quiz du jour, entraînement, challenges, corrections, séries et badges (lot 08) | Oui (API + console + portail + Flutter) | Recetté (écrans app, portail) |
| INN-24 | Alliance Kids | Livré (non déployé) | Profils supervisés, code et contrôle parental, contenus validés par âge, jeux, journal ; contenus à produire (lot 08) | Oui (API + console + portail + Flutter) | Recetté (écrans) ; contenus à produire |
| INN-25 | Mentorat | Livré (non déployé) | Mentors validés, demandes, affectations, parcours (baptême), objectifs, notes, rencontres via la pastorale (lot 08) | Oui (API + console + portail + Flutter) | Recetté (écrans app, portail, console) |
| INN-26 | Découverte | Livré (non déployé) | Portail public : assemblées sur carte, événements publiés, formations, Bible, pages « Découvrir », SEO (lot 05) ; onglet Découvrir de l'application : 7 univers, recherche, accès rapides ; inscription et mot de passe oublié sur le web (lot 10) | Oui (API + SEO + Vitest + Flutter) | Recetté (portail public, inscription web, Découvrir) |
| INN-27 | Invitation digitale | Existant (non activé) | Liens d'invitation personnels (prénom seul), événement joint, compteur, WhatsApp / partage natif, partage et « Inviter un proche » dans l'application 1.5.0 (lot 05) | Oui (API + Vitest + Flutter + appareil) | Recetté (tests + appareil, lots 05-06) |
| INN-28 | Radio et médiathèque | Partiel | Médiathèque (vidéo, audio, PDF, séries, téléchargement autorisé), flux podcast RSS (lot 06) ; reste : radio, Bible audio, playlists | Oui (API + console + portail + Flutter) | Recetté (médiathèque) ; radio absente |
| INN-29 | Observatoire | Partiel | Tableau de bord (lot 01), rapports périodiques par assemblée et exports cloisonnés (lot 02) | Oui (lots 01-02) | Recetté (tableau de bord console) |
| INN-30 | Copilote administratif IA | Livré (non déployé) | Questions sur les données autorisées (outils RBAC, agrégats), synthèses, brouillons, consommation (lot 09) | Oui (API simulée + console) | Bloqué (aucune clé IA) ; simulé en tests |
| INN-31 | Connais ton Église | Livré (non déployé) | CMS éditorial (rubriques, articles, dirigeants, ministères, médias), validation par une autre personne, version publiée figée, import idempotent des contenus officiels d'abmci.com, console, portail, application sans compte et hors ligne | Oui (API + console + portail + Flutter) | Recetté (Samsung, navigateur) ; flag `connais_eglise` désactivé par défaut |
| INN-32 | Bible 2.0 multiversion | Livré (non déployé) | 7 éditions libres de droits importées (LSG, JND, OST, KJV, ASV, WEB, DBY) et intégrité vérifiée ; éditions sous licence au catalogue sans texte ; correspondances de versification, recherche plein texte (sans accents, racinisation, expression exacte d'abord), comparaison alignée, références croisées (OpenBible CC BY), téléchargement SQLite, données personnelles synchronisées, verset du jour programmé, statistiques agrégées ; lecteur Flutter (édition, parallèle, recherche texte/voix, hors ligne, audio TTS, surlignages, notes, favoris, historique, partage illustré) ; console et portail | Oui (API + console + portail + Flutter) | Recetté (Samsung : édition, comparaison, recherche, téléchargement, hors ligne, audio ; navigateur : publication, comparaison, synchronisation portail) ; synchro compte sur l'appareil à refaire après connexion ; David Martin sans source libre ; dictionnaire biblique non livré (aucune source sous licence) ; licences NIV/ESV/NKJV/NLT/S21/NBS/BDS/BFC/PDV/NEG à négocier |
