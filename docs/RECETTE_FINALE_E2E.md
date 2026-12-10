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

## 11. Invitations et mobilisation — membres et invités externes (9/12, soir)

Nouveau module (serveur `invitations`, console, portail, application). **Local uniquement, non déployé.**
Recette réelle : navigateur (console, portail, e-mails capturés en fichiers) et Samsung (1.14.0 de recette locale,
compte de recette `mobile.fidele`), sur l'événement local « Alliance de Bénédiction 2027 » (pointage ouvert à 18:15).

### 11.1 Tests automatisés

| Suite | Résultat |
|---|---|
| Django (complète, base neuve) | ✅ 440/440 (dont 17 tests du module : ciblage, RBAC, push/e-mail, rappels, plage silencieuse, fréquence, modification, annulation, lien public, pass, pointage web, QR adresse, ancienne application, rattachement, import CSV/Excel, KPI, agenda, versets, IA) |
| Console (Vitest) | ✅ 49/49 (dont onglet invitations, accueil, non-régression de la saisie) |
| Portail (Vitest) | ✅ 59/59 (dont « aucune réponse à l'ouverture du lien », pointage par code) |
| Flutter | ✅ 161/161 (lecture des QR, routage, API, écran d'invitation) |

### 11.2 Parcours E2E réels

| Étape | Résultat | Preuve |
|---|---|---|
| Console : ciblage d'un membre (recherche) + ajout d'un invité externe, aperçu (2 destinataires : 1 membre, 1 externe) | ✅ | navigateur |
| Modèle de message, versets contextuels (thème du mois, thème de l'année, Avent), prévisualisation, validation | ✅ | navigateur |
| Envoi par le moteur (Beat simulé toutes les 30 s) : 1 push membre (FCM non configuré en local → journalisé), 1 e-mail externe | ✅ | journal des envois |
| Carton e-mail HTML : rendu mobile, logo, visuel, message, verset, organisateur, dates, lieu + itinéraire, boutons, agenda, application facultative, en-têtes de désinscription RFC 8058 | ✅ | `email_invitation.html` rendu à 375 px |
| Lien personnel ouvert (`?choix=acceptee`) : **aucune réponse enregistrée**, seulement « vue » ; réponse après « Confirmer ma réponse » (POST) | ✅ | base : `en_attente` puis `acceptee` |
| Pass PDF personnel (QR signé, nom, mention non transférable) | ✅ | `pass.png` |
| Relances / rappels : membre sans réponse J+1, J+3 ; externe accepté → relances annulées, 5 rappels J-7…H-30 ; H-3 en plage silencieuse reporté | ✅ | planning en base |
| Rappel J-7 échu → e-mail « C'est dans 7 jours » ; relance J+1 membre → push | ✅ | e-mail capturé, journal |
| Inscription ultérieure avec l'adresse de l'invité : **aucun rattachement avant vérification** ; après vérification, 2 invitations rattachées (statut et inscription conservés) | ✅ | API membre |
| Samsung : bandeau « 2 invitations attendent votre réponse », « Mes invitations », fiche, Accepter → inscrit sans présence, centre de notifications → fiche, Décliner → relance restante annulée | ✅ | captures `docs/captures/recette-finale/invitations-*` |
| Samsung : QR de l'événement lu par l'appareil photo (lien `…/q/<code>`) → présence confirmée, rappels arrêtés | ✅ | base : présent, 0 rappel prévu |
| Console « Accueil » : pass scanné → « Présence enregistrée », second scan → « Déjà pointé » (heure du premier) ; pointage refusé avant l'ouverture | ✅ | navigateur |
| Page web du QR, sans compte : code à usage unique par e-mail → « Présence confirmée » (visiteuse sans invitation, événement ouvert) | ✅ | navigateur |
| KPI console : 2 invités, 2 acceptés, 2 présents, mobilisation et participation 100 %, envois push/e-mail, pointage 2 membres + 1 externe | ✅ | API console |

### 11.3 Défauts trouvés par la recette et corrigés

| Défaut | Correctif |
|---|---|
| Console : un rechargement en arrière-plan effaçait la saisie (cible retirée) | formulaire initialisé une seule fois + test de non-régression (échoue sur l'ancienne version) — `5f78319` |
| Double salutation (« Bonjour Paul » + « Cher(e) Paul ») dans l'e-mail et la page | salutation ajoutée seulement si le message ne nomme pas déjà l'invité — `5f78319` |
| Pages `/portail/invitation/…` et `/portail/presence/…` servies en 404 (application affichée ensuite) | routes déclarées, 200, `noindex` — `5f78319` |
| Pass PDF de 528 Ko | logo réduit : 68 Ko — `5f78319` |
| Application : « Page introuvable » par-dessus l'écran de présence ouvert par lien (routage d'URL intégré de Flutter) | routage intégré désactivé (Android, iOS) — `c88fe77` |

### 11.4 NON VALIDÉ (module invitations)

1. Notification push **riche à actions** (visuel, Accepter / Peut-être / Décliner) affichée par le téléphone : FCM non
   configuré en local (le code d'affichage et d'action est testé ; le parcours réel exige FCM de production).
2. iOS (catégorie de notification, liens).
3. Délivrabilité réelle des e-mails (SMTP de production, SPF/DKIM, filtres anti-spam).
4. Caméra de la console sur téléphone (BarcodeDetector) : pointage testé par saisie / lecteur.
5. Proposition d'exhortation par l'IA avec une vraie clé (refus des citations testé).
6. Import Excel par l'interface (testé par l'API et les tests ; CSV et XLSX).

## 12. Finalisation de la release 1.14.0 (+32) — 10/12

Périmètre gelé ; aucune nouvelle fonctionnalité. Reprise de la recette sans répéter les contrôles validés.

### 12.1 Recette Samsung rejouée (build de recette locale, compte de recette)

| Contrôle | Résultat |
|---|---|
| Accueil : Vision (thème de l'année 2026, thème du mois, Parole du jour), fil | ✅ |
| Bandeau « invitations en attente » absent quand il n'y en a plus | ✅ |
| Découvrir : 36 cartes (dont « Mes invitations ») ouvertes, aucune erreur | ✅ |
| « Mes invitations », fiche, centre de notifications → fiche | ✅ |
| Invitation introuvable : message technique en anglais (« No Invitation matches… ») | 🛠️ message français (`invitations/api.py`) |

### 12.2 Compatibilité 1.13.0 et sécurité du pointage (tests `invitations/tests_securite.py`)

| Contrôle | Résultat |
|---|---|
| Ancien QR (code seul) et affiches imprimées valables après `regenerer_qr_evenements` | ✅ |
| QR « adresse » lu par l'application 1.13.0 (route de repli) ; ancien format du QR dynamique (`ABMCI1:`) | ✅ |
| Appareil 1.13.0 sans version enregistré ; version 1.14.0 conservée au réenregistrement | ✅ |
| QR dynamique exigé : QR fixe photographié et QR périmé (rejeu) refusés | ✅ |
| Lien d'un autre événement refusé ; pass révoqué refusé ; pointage la veille refusé | ✅ |
| Code e-mail : 5 essais puis blocage, usage unique, limites par adresse et par IP, réponse identique (aucune énumération) | ✅ |
| Concurrence : 4 pointages simultanés → 1 présence ; 4 réponses simultanées → 1 réponse comptée | ✅ |
| Risque résiduel documenté : avec un QR **fixe**, une personne ayant le lien ou l'adresse invitée peut pointer à distance pendant la fenêtre ; activer le QR dynamique pour les événements sensibles | ⚠️ |

### 12.3 Campagnes massives simulées (aucun envoi réel ; `INVITATIONS_CHARGE=1`)

| Invités | Validation (ciblage, invitations, planification) | Envoi complet (FCM simulé) | Débit | Lots FCM |
|---|---|---|---|---|
| 1 001 | 0,3 s | 1,9 s | 529 envois/s | 3 |
| 5 001 | 0,9 s | 7,9 s | 635 envois/s | 11 |
| 10 001 | 2,0 s | 17,6 s | 567 envois/s | 21 |

Avant correctifs (même machine) : 10 001 invités → validation 127 s, envoi 351 s (requêtes quadratiques et une
requête par invité). Base PostgreSQL/PostGIS de test, sans statistiques ; aucun message réel émis. Suite complète
après correctifs : **451 tests OK** (2 tests de charge ignorés hors `INVITATIONS_CHARGE=1`).

Correctifs de performance issus de la simulation : annulation, « déjà invité », relances manuelles et comptage des
rappels du jour par paquets sur l'index (sans jointure : temps linéaire même sans statistiques) ; sélection des envois
échus en deux temps ; écritures groupées (statuts, notifications in-app, relances) ; validation de 2 000 invités :
2 025 → 24 requêtes ; lot de 1 000 envois : 20 requêtes. Panne FCM → nouvelle tentative sans échec définitif ;
annulation en cours d'envoi → seuls les invités déjà notifiés sont prévenus ; fréquence maximale respectée.

### 12.4 Secrets et sessions

| Contrôle | Résultat |
|---|---|
| Mot de passe de recette exposé dans un relevé d'écran (9/12) | ✅ régénéré aussitôt ; jamais utilisé pour se connecter ; `CHECK_REVOKE_TOKEN` actif (jetons émis avant un changement de mot de passe refusés) ; sessions Django invalidées par l'empreinte du mot de passe |
| Secrets dans Git (deux dépôts, commits non poussés), captures, journaux | ✅ aucun (les deux occurrences sont le nom du fichier de comptes de recette) |

### 12.5 Build release et mise à niveau

| Contrôle | Résultat |
|---|---|
| AAB `alliance-connect-1.14.0+32.aab` (103,2 Mo) et APK (149,2 Mo), commit `c88fe77` | ✅ `build/livraison-1.14.0+32/` (SHA256SUMS.txt) |
| Signature : même clé d'envoi que la 1.13.0 du Store (CN=OGAH Serge, SHA-256 identique) | ✅ |
| `com.allianceconnect.app`, versionCode 32 > 31, versionName 1.14.0, targetSdk 36 (règle de niveau d'API cible de la Console) | ✅ |
| Mise à niveau 1.13.0 (Store) → 1.14.0 release sur émulateur : installation acceptée, démarrage sans plantage | ✅ |
| Permissions : position (dont arrière-plan), caméra, micro, notifications, Bluetooth (salons), démarrage | ✅ conformes aux fonctions ; **déclaration Play de la position en arrière-plan requise** |
