# Recette finale E2E — Alliance Connect 1.14.0 (32)

Dernière mise à jour : **9 décembre 2026**. Périmètre : backend Django (`abmci`, branche `v2/lot10`), console React,
portail web, application Flutter 1.14.0+32 (`alliance_connect`, branche `v2/lot10`). Décision associée :
[`GO_NO_GO_PRODUCTION.md`](GO_NO_GO_PRODUCTION.md).

Règles appliquées : production en **lecture seule** (aucune publication, message, don, inscription, notification
collective ni modification de données) ; paiements simulés uniquement ; tout test non réalisable est noté
**NON VALIDÉ** ; un test simulé (local, faux FCM, faux GPS) n'est **jamais** compté comme une validation de production.

## 1. Environnements

| Environnement | Détail |
|---|---|
| Local | PostgreSQL/PostGIS (Docker, port 55432), Redis (6391), Uvicorn 2 workers (8001), données de recette ; Samsung SM-G973F (Android 12) en USB, `adb reverse` 8000→8001 ; navigateur intégré pour console et portail |
| Production | `https://administration.abmci.com` (backend déployé le 8/12 jusqu'à `6060da1` : Vision spirituelle, partage) ; Samsung avec la 1.14.0 **debug pointant sur la production**, compte personnel du responsable (connexion faite par lui), parcours lecture seule |
| Non disponible | Firebase de test (aucun identifiant FCM local), appareil iOS, second appareil Android, serveur LiveKit joignable depuis Internet |

## 2. Synthèse

| Résultat | Nombre | Détail |
|---|---|---|
| ✅ Validé (local et/ou production lecture seule) | voir matrice | Tous les écrans et parcours de l'application, de la console et du portail ; présence intelligente sur appareil réel (faux GPS) |
| 🛠️ Anomalies corrigées pendant la recette | 7 | § 10 — testées, commitées, poussées ; backend **déployé le 9/12 à 16:45** |
| ⚠️ Anomalies ouvertes (exploitation / données) | 4 | § 8 — actions en production à valider |
| ❌ NON VALIDÉ | 9 | § 9 — FCM réel, iOS, redémarrage, LiveKit multi-participants en production, etc. |

## 3. Tests automatisés (rejoués après les dernières corrections)

| Suite | Résultat | Commentaire |
|---|---|---|
| Django (séquentiel) | ✅ 423/423 (249 s) | dont Vision 26, présence 13, bannière 4 ; le mode `--parallel` masque une erreur de sérialisation (utiliser le mode séquentiel) |
| Flutter | ✅ 157/157 | `flutter analyze` : 0 erreur, 0 avertissement (74 remarques de style) |
| Console (Vitest) | ✅ 46/46 (18 fichiers) | build Vite OK (recette du 9/12 matin) |
| Portail (Vitest) | ✅ 57/57 (15 fichiers) | build Vite OK |
| Sécurité dépendances | ✅ | `npm audit` 0 vulnérabilité (console, portail) ; `pip-audit` aucune ; `check --deploy` sans avertissement |
| Migrations | ✅ | `event/0007_presence_intelligente` : 3 `CreateModel` uniquement (aucune colonne existante modifiée) ; avertissement `recurrence` = bibliothèque tierce, sans action |

## 4. Matrice fonctionnelle

Légende : ✅ validé · ⚠️ validé avec réserve · ❌ NON VALIDÉ · — sans objet.

### 4.1 Application mobile (Samsung)

| Module | Local | Production (lecture seule, 9/12) | Preuve |
|---|---|---|---|
| Mise à jour 1.13.0 → 1.14.0 sans perte de session | ✅ | ✅ (aucune reconnexion demandée) | parcours appareil |
| Onglets Accueil, Découvrir, Communauté, Profil | ✅ | ✅ 4/4 sans erreur | `outils/tournee.py` |
| Raccourcis d'accueil (Bible, Église, Prières, Assistant, Agenda, Vidéos) | ✅ | ✅ 6/6 | idem |
| Découvrir : 35 cartes (vie spirituelle, communauté, formation, dons, solidarité, emploi, église) | ✅ | ✅ 35/35 ouvertes, états vides explicites (« Aucun billet », « Aucune campagne »…) | idem |
| Communauté : Prières / Intercessions / Exhortations, Groupes, Messages, Salons, Membres, Agenda | ✅ | ✅ | idem |
| Profil : 18 entrées (carte membre, billets, journal, rendez-vous, dons, formations, mentorat, Kids, bénévolat, thème, notifications, sécurité, paramètres) | ✅ | ✅ | idem |
| Thèmes dynamiques (clair / sombre / auto) | ✅ | ✅ | idem |
| Bible multiversion (LSG, JND, Martin, Ostervald hors ligne) et lecture parallèle | ✅ | ✅ | idem |
| Plans de lecture / parcours spirituel | ✅ | ✅ écran ouvert | idem |
| Verset contextuel / Parole du jour | ✅ | ⚠️ affichée mais **ancien verset aléatoire** (Vision non initialisée en production, § 8) | `captures/recette-finale` |
| Vision spirituelle : thème de l'année, thème du mois, credo, page thème | ✅ (captures `recette-vision`) | ⚠️ aucune carte de thème en production (§ 8) | |
| Connais ton Église | ✅ | 🛠️ page vide (0 rubrique publiée) → corrigé (`a99e703`) | `prod-eglise.png` |
| Fil infini | ✅ | ✅ 30 défilements, 8 publications, aucune erreur | |
| Vidéos intégrées / médiathèque | ✅ | ✅ écran ouvert | |
| Réactions animées (Amen, J'aime, Je prie, Acclamer) | ✅ (captures `recette-partage`) | — (écriture) | |
| Partage interne / externe | ✅ (captures `recette-partage`) | ✅ feuille de partage ouverte puis annulée (rien envoyé) | |
| Présence intelligente | ✅ (§ 5) | ✅ serveur non à jour → message, **aucune demande de position** (`15d50d8`) | `prod-presence-activer-3.png` |
| Notifications locales (présence, rappels, écran verrouillé) | ✅ | ❌ NON VALIDÉ (push réelle) | § 6 |
| LiveKit / Bible synchronisée | ✅ 29/11 (4 participants locaux) | ❌ NON VALIDÉ | § 7 |

### 4.2 Console (navigateur, local)

| Contrôle | Résultat |
|---|---|
| Balayage des routes, administrateur national | ✅ 45 routes, aucune erreur |
| Balayage des routes, pasteur d'assemblée (droits restreints) | ✅ 23 routes, accès refusés propres |
| Événements : bannière (ajout, remplacement, suppression, série) | ✅ |
| Événements : zone de présence (carte, rayon, horaires, QR dynamique, supervision, affiche A4) | ✅ |
| Vision : thème annuel / mensuel, circuit brouillon → validation pastorale → lancement | ✅ (tests + recette du 8/12) |
| Tableau de bord : série de 12 mois | 🛠️ corrigée (`ff74446`) |

### 4.3 Portail (navigateur, local)

| Contrôle | Résultat |
|---|---|
| Pages publiques et espace membre | ✅ 39 routes, aucune erreur d'API ni page vide |
| Page publique d'un thème (`/portail/vision/<id>`) | ✅ thème du mois décembre 2026 : titre, passages, exhortation, credo |
| Téléchargement de l'application (`/telecharger/`) | ✅ local ; ✅ production après déploiement (302 → Play Store) |

## 5. Présence intelligente (géorepérage)

| Scénario demandé | Résultat | Détail |
|---|---|---|
| Consentement préalable, texte de déclaration visible | ✅ | écran « Confirmez votre présence en un geste », demande système seulement après « Activer » |
| Entrée dans la zone, application ouverte / en arrière-plan / **fermée** | ✅ local | faux GPS (`cmd location`), notification « Confirmer ma présence » |
| Écran verrouillé | ✅ local | rappel affiché sur l'écran de verrouillage |
| Événements simultanés | ✅ local | deux notifications distinctes, identifiants sans collision (test unitaire) |
| Déduplication (entrée répétée, sortie puis retour rapide) | ✅ local | anti-doublon par état (test + appareil) |
| Arrêt des rappels après scan du QR | ✅ local | scan réel du QR → présence confirmée, rappels annulés |
| Arrêt après refus (« Je ne participe pas ») | ✅ local | action de notification |
| Hors ligne : signaux mis en file puis renvoyés | ✅ local | 🛠️ rejet définitif (4xx) désormais abandonné (`640f03d`) |
| Expiration du JWT | ✅ local + test | 401 → renouvellement → requête rejouée |
| Révocation de la permission « Toujours » | 🛠️ ✅ | alerte et accès aux réglages (`d65c42e`) |
| Mise à jour de l'application (zones supprimées par le système) | ✅ local | réenregistrement une fois par démarrage (vu dans le registre GMS) |
| Synchronisation de nouvelles zones **sans ouvrir l'application** | ❌ NON VALIDÉ | dépend d'un message FCM silencieux réel |
| Redémarrage du téléphone | ❌ NON VALIDÉ | le Samsung est protégé par code (jamais saisi) |
| Limites iOS (20 régions) | ❌ NON VALIDÉ | pas d'appareil iOS ; plafond serveur 18 zones (test) |
| Limites Android (100 zones / application) | ✅ | plafond serveur 18 zones, horizon 24 h |
| Production | ❌ NON VALIDÉ | API déployée le 9/12 (401 sans connexion) ; aucune zone configurée sur un événement réel ; comportement de l'application face au 404 (avant déploiement) ✅ |
| Confidentialité | ✅ | position non conservée (distance arrondie seulement), validation uniquement par QR |

Dossier Google Play : `alliance_connect/docs/PLAY_LOCALISATION_ARRIERE_PLAN.md` (justification FR/EN, texte de
déclaration, Data Safety, scénario vidéo).

## 6. Notifications

| Contrôle | Résultat |
|---|---|
| Notifications locales (présence, rappels, actions Scanner / Refuser, écran verrouillé, appli fermée) | ✅ local |
| Routage des notifications vers le bon écran (présence → scanner ; vision → page du thème ; Parole du jour → page du jour ; verset → Bible) | ✅ tests unitaires |
| Lancement d'un thème (fil + notification collective) | 🛠️ ✅ corrigé : jamais avant 6 h, une seule notification le 1er janvier (`fcea8b3`) |
| Parole du jour à l'heure choisie (dédupliquée, retentée en cas d'échec) | ✅ tests |
| Push FCM **réelle** (ouverte, arrière-plan, verrouillée, fermée, liens profonds) | ❌ NON VALIDÉ — commande d'essai **à vous seul** fournie (GO/NO-GO § 4) |

## 7. Thèmes de l'année et du mois, notifications d'événements (demande du 9/12)

| Contrôle | Résultat |
|---|---|
| Thème du mois décembre 2026 : console → validation → lancement → fil → application → portail | ✅ local |
| Passage 2026 → 2027 : thèmes 2027 préparés en décembre invisibles et non lancés avant le 1er janvier | ✅ test `test_passage_2027_…` |
| 1er janvier : visibles dès minuit, lancement à 06:05, **une** notification (« Thème de l'année 2027 ») | 🛠️ ✅ (avant : 2 notifications collectives à 00:05) |
| 1er de chaque mois : thème du mois notifié à part, à partir de 6 h | ✅ test |
| Temps fort lié à un événement : Parole du jour « Parole du jour · <événement> » | ✅ tests moteur |
| Notifications d'événement (présence : synchronisation, rappels, arrêt) | ✅ local ; ❌ FCM réel |
| Rappels d'événement par e-mail (`send_event_reminders`) | — ancienne tâche non planifiée (aucun envoi) |
| Production : thème 2026 / 2027 | ⚠️ aucun thème visible ; le thème 2027 n'est pas connu du code (`initialiser_vision` ne connaît que 2026) : **à saisir dans la console avant le 1er janvier** |

## 8. Anomalies ouvertes (production, exploitation ou données)

| # | Gravité | Anomalie | Action proposée (validation requise) |
|---|---|---|---|
| A1 | Majeure | Vision spirituelle non active en production : aucune carte de thème, Parole du jour = ancien verset aléatoire (ex. Jean 8:15) | Diagnostic lecture seule (GO/NO-GO § 4), puis initialisation et validation pastorale dans la console |
| A2 | ~~Majeure~~ Résolue | Backend non déployé depuis `6060da1` | ✅ poussé et déployé le 9/12 à 16:45 (`9efb284`), contrôles dans GO/NO-GO § 6 |
| A3 | Mineure | « Connais ton Église » sans rubrique publiée | `importer_connais_ton_eglise --simulation` puis import ; publication éditoriale dans la console |
| A4 | Mineure | Texte LSG : 327 versets / 31 170 avec ponctuation collée, dont 11 « eton » (« et on ») | correction de données à préparer et valider |

## 9. NON VALIDÉ

1. Push FCM réelle (ouverte, arrière-plan, verrouillée, fermée, liens profonds) — aucun identifiant Firebase de test.
2. Synchronisation des zones sans ouvrir l'application (FCM silencieux réel).
3. Redémarrage du téléphone (code de déverrouillage).
4. iOS (pas d'appareil ; identifiant de bundle App Store à confirmer).
5. LiveKit avec plusieurs participants **réels** en production (audio bidirectionnel, micros, modération, délégation,
   Bible synchronisée) — validé seulement en local le 29/11 (4 participants).
6. Présence intelligente en production : API déployée le 9/12, parcours réel (zone configurée, arrivée sur le lieu, scan) à faire.
7. 4G (anomalie MTN du 29/11 non revérifiée).
8. Build release signée de la 1.14.0 (à lancer seulement après GO).
9. Vidéo de démonstration Google Play (scénario prêt, tournage à faire sur le lieu réel).

## 10. Corrections et commits de cette recette (non poussés)

| Dépôt | Commit | Objet |
|---|---|---|
| abmci | `90ee895` | Bannière d'événement de nouveau ajoutable |
| abmci | `f660296` | Présence intelligente (serveur) |
| abmci | `b0f084b` | Présence dans la console, affiche A4 |
| abmci | `ff74446` | Tableau de bord : 12 mois exacts ; tests console stables |
| abmci | `fcea8b3` | Lancement des thèmes à partir de 6 h, une seule notification le 1er janvier |
| alliance_connect | `23c961e` | Version 1.14.0 (32) |
| alliance_connect | `a53046c` | Présence intelligente (application) |
| alliance_connect | `d65c42e` | Alerte permission « Toujours » retirée ; dossier Google Play |
| alliance_connect | `a99e703` | Connais ton Église : état vide avec contacts |
| alliance_connect | `15d50d8` | Présence : pas de demande de position si le serveur ne la propose pas |
| alliance_connect | `640f03d` | Présence : file hors ligne, rejet définitif abandonné |
