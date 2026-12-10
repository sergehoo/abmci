# Décision GO / NO-GO — Alliance Connect 1.14.0 (32)

Évaluation du **9 décembre 2026**, au terme de la recette finale E2E ([`RECETTE_FINALE_E2E.md`](RECETTE_FINALE_E2E.md)).
Périmètre : Vision spirituelle (thème de l'année, thème du mois, Parole du jour), thèmes dynamiques, Bible
multiversion, plans de lecture, Connais ton Église, fil infini, vidéos, réactions animées, partage interne/externe,
salons LiveKit et Bible synchronisée, notifications, présence intelligente, bannières et affiches A4 d'événement.

## 1. Décision (mise à jour du 10 décembre 2026)

**GO technique** pour la 1.14.0 (+32) : code gelé, suites vertes (voir § 2), aucune anomalie bloquante ou majeure
ouverte, compatibilité 1.13.0 vérifiée, backend déployé (9/12, `de01773`), build release signé avec la clé
historique et mise à niveau 1.13.0 → 1.14.0 vérifiée (`RECETTE_FINALE_E2E.md` § 11-12).

**Publication sur le Play Store : en attente de vos actions dans la Play Console** (blocages hors code) :
1. **Déclaration « Autorisations d'accéder à la position »** (signalée « attention requise » par la Console) :
   justification prête (`alliance_connect/docs/PLAY_LOCALISATION_ARRIERE_PLAN.md`), **vidéo de démonstration à
   tourner et publier (YouTube non répertoriée)** — sans elle, la version est refusée.
2. **Sécurité des données** : ✅ mise à jour et enregistrée le 10/12 dans la Console (en attente d'envoi à
   l'examen avec la version) : Position exacte ajoutée (collectée, non partagée, éphémère, facultative,
   fonctionnement de l'application) ; écarts antérieurs corrigés : Journaux de plantage et Diagnostics
   (Crashlytics : collectés, non partagés, conservés, obligatoires, analyse) ; position exacte et approximative
   corrigées en « non éphémères » (position conservée à l'inscription) et ID de l'appareil (jeton FCM,
   identifiant Crashlytics : collectés, non partagés, obligatoires, fonctionnement, analyse, communications).
3. ✅ **AAB envoyé** (10/12) : version de production 32 (1.14.0), déploiement 100 % (28 installations actives),
   aucune perte d'appareils compatibles, notes fr-FR (la fiche n'existe qu'en français), version « prête » et
   enregistrée dans « Vue d'ensemble de la publication » avec la fiche Sécurité des données. Déclaration de la
   position exacte enregistrée. **Reste : lien de la vidéo pour la position en arrière-plan, puis « Envoyer les
   modifications pour examen »** (publication gérée désactivée : mise en ligne dès l'approbation).

**Restent NON VALIDÉS en réel** (à valider sur la piste de test interne ou juste après publication, procédures au
§ 4) : notification push à actions (FCM réel), délivrabilité des e-mails (SMTP de production), iOS, salon LiveKit à
plusieurs participants en production, caméra de la console sur téléphone. App Links (`/q/`, `/portail/p/`) inactifs
tant que `ANDROID_CERT_SHA256` (empreinte du certificat de signature Google Play) n'est pas configuré : les liens
s'ouvrent alors dans le navigateur (pages web fonctionnelles).

### Ajout du 9 décembre (soir) : invitations et mobilisation

Module complet (membres et invités externes) **testé localement, non poussé ni déployé** : détail et résultats
dans `RECETTE_FINALE_E2E.md` § 11. Il ajoute une migration additive (`invitations/0001`, `fidele/0011`
`Device.app_version`), une dépendance (`openpyxl`), une tâche Celery Beat (`invitations-cycle`, 5 min) et des
adresses publiques (`/q/<code>`, `/pass/<jeton>`, `/portail/invitation/…`, `/portail/presence/…`). Avant toute
mise en production : SMTP de production vérifié (expéditeur, SPF/DKIM), `URL_PUBLIQUE` facultatif (déduit de
`SITE_URL`), redémarrage de Celery Beat (fait par `mise_a_jour_prod.sh`), puis
`python manage.py regenerer_qr_evenements` pour les QR PNG des événements à venir (les QR déjà imprimés restent
valables pour l'application). Compatibilité 1.13.0 : notifications classiques pour ses appareils, scan du QR
adresse par une route de repli.

### Mise à jour du 10 décembre (après-midi) : refus Google Play et informations personnelles

- **1.14.0 (+32) refusée le 10/12** : « LOCATION data is accessed by the app but not disclosed in privacy policy ».
  Politique de confidentialité complétée (`74c3c6d` : localisation à l'inscription et présence en arrière-plan,
  identifiants de l'appareil, Crashlytics, audio, dons), poussée sur `main` et **déployée** (page en ligne vérifiée
  à 10:06 ; `healthz` et `healthz/profond` à 200 ; API : 401 attendus sans jeton) ; **version 32 renvoyée à
  l'examen** le 10/12 (même AAB).
- **Second refus le 10/12** (envoi 13 à 10:08, refusé à 10:16, même motif). La page en ligne contient bien la
  section localisation, mais `robots.txt` (portail, depuis le 26/11) renvoie `Disallow: /` hors `/portail/` :
  `/fidele/politique/`, l'URL déclarée sur Google Play, était interdite aux robots, et l'examen automatique jugeait
  une copie antérieure. Correctif local : pages légales (`/fidele/politique/`, `/fidele/safety-policy/`) toujours
  autorisées dans `robots.txt`, portail ouvert ou fermé (tests `portail` 47/47) ; résumé en anglais de la section
  localisation dans la politique. **À déployer**, vérifier `robots.txt` en ligne, puis renvoyer les 2 modifications
  en attente (version 32 et Sécurité des données) à l'examen. La cible Android 16 (API 36) exigée depuis le 01/11 est
  respectée par la version 32 (`targetSdkVersion` 36 vérifié sur l'APK livré).
- **Déployé le 10/12** (`d78f862` sur `main`) : `robots.txt` autorise les pages légales, politique servie à 200 à un
  robot avec la section localisation et son résumé anglais, `healthz` 200, API 401 sans jeton. **Renvoi à l'examen à
  16:14** (envoi 14 : version 32, même AAB, et Sécurité des données) : « En cours d'examen ».
- **Informations personnelles sur la fiche publique** : téléphone retiré de « Assistance de l'appli » (publié).
  Restent affichés dans « À propos du fournisseur » : nom légal et adresse (issus du **profil de paiement Google** ;
  la ligne d'adresse contient aussi le numéro de téléphone), e-mail et téléphone du **profil développeur**. Le passage
  en « Non professionnel » ne les masque pas (aperçu Google vérifié) : non appliqué. Leviers réels : remplacer
  l'e-mail et le téléphone du profil développeur par ceux de l'église (codes de vérification), corriger l'adresse du
  profil de paiement (payments.google.com), ou transférer les applis vers un compte développeur **organisation**
  (ABMCI Worldwide, numéro D-U-N-S) pour afficher les coordonnées de l'organisation.

## 2. Critères

| Critère | État | Preuve |
|---|---|---|
| Tests automatisés à 100 % | ✅ Django 423/423 · ✅ Flutter 157/157 · ✅ console 46/46 · ✅ portail 57/57 | `RECETTE_FINALE_E2E.md` § 3 |
| Aucun bug bloquant ou majeur dans le code | ✅ | 7 anomalies corrigées et testées (§ 10 du rapport) |
| Aucune vulnérabilité critique ou haute | ✅ | `npm audit` 0, `pip-audit` 0, `check --deploy` propre |
| Aucun écran, bouton ou point d'accès orphelin | ✅ | 35 cartes Découvrir, 18 entrées Profil, 45 + 23 routes console, 39 routes portail ; états vides explicites |
| 100 % des fonctionnalités accessibles **en production** | ⚠️ | backend déployé le 9/12 (A2 résolue) ; Vision inactive (A1) |
| Services externes validés en réel | ❌ | FCM, LiveKit multi-participants, iOS : NON VALIDÉS |
| Compatibilité avec la version du Store (1.13.0) | ✅ | migration additive (3 tables) ; anciens points d'accès inchangés ; scan QR par code fixe conservé tant que le **QR dynamique** n'est pas activé sur l'événement (désactivé par défaut) |
| Mise à jour depuis la version du Store | ✅ | 1.13.0 → 1.14.0 sur le Samsung : session conservée |
| Déclaration Google Play (position en arrière-plan) | ⏳ prête | `alliance_connect/docs/PLAY_LOCALISATION_ARRIERE_PLAN.md` ; vidéo à tourner |

## 3. Étapes pour passer à GO (chacune soumise à votre validation)

1. ✅ **Pousser** : abmci `6060da1..9efb284` sur `main` et `v2/lot10` ; alliance_connect `v2/lot10` (`07d49c7`) et
   `main` (fusion `0cfdc2e`, sans réécriture).
2. ✅ **Déployer** le backend (`scripts/mise_a_jour_prod.sh`, 9/12 16:43-16:45) — contrôles au § 6.
3. **Diagnostiquer puis activer la Vision** (§ 4, commande 1) ; saisir et faire valider dans la console le thème
   2026 (ou le laisser) et **le thème 2027 + janvier 2027**, avec le visuel officiel ; importer et valider le
   référentiel de versets (console → Vision → Référentiel).
4. **Notification réelle à vous seul** (§ 4, commande 2) : application ouverte, en arrière-plan, écran verrouillé,
   application fermée ; le toucher doit ouvrir Jean 3:16.
5. **LiveKit** : un salon de recette privé avec le Samsung et un navigateur (audio dans les deux sens, discussion,
   micros, modération, délégation, Bible synchronisée), après mise en service du serveur LiveKit de production.
6. Après GO explicite : AAB release signé 1.14.0 (32), piste de test interne, captures et déclaration Play.

## 4. Commandes de production

Lecture seule (aucune écriture) — **1. état Vision et migrations** :

```bash
cd /home/ubuntu/abmci && docker compose exec -T abmciweb python manage.py showmigrations vision event | tail -12
```

```bash
cd /home/ubuntu/abmci && docker compose exec -T abmciweb python manage.py shell -c "from django.utils import timezone as tz; from vision.models import ThemeSpirituel as T, VersetReferentiel as V, ParoleDuJour as P; from vision import moteur; j=tz.localdate(); print('themes', list(T.objects.values_list('niveau','annee','mois','statut','lance_le'))); print('versets valides', V.objects.filter(statut='valide').count(), '/', V.objects.count()); print('paroles du jour', P.objects.filter(date=j).count()); print('apercu', moteur.apercu(j))"
```

Écriture limitée (une notification, à vous seul) — **2. essai FCM réel** ; remplacer `VOTRE_IDENTIFIANT` par votre
nom d'utilisateur :

```bash
cd /home/ubuntu/abmci && docker compose exec -T abmciweb python manage.py shell -c "from django.contrib.auth import get_user_model as G; from abmci.notifications.fcm import send_to_topic; u=G().objects.get(username='VOTRE_IDENTIFIANT'); print(send_to_topic(f'user_{u.pk}', title='Recette Alliance Connect', body='Test (vous seul) : touchez pour ouvrir Jean 3:16', data={'type':'verse','book':'JHN','chapter':'3','verse':'16','version':'LSG'}))"
```

## 5. Points d'exploitation

- **QR dynamique** : ne l'activer sur un événement qu'une fois la 1.14.0 largement installée (la 1.13.0 ne lit que
  le code fixe).
- **Lancement des thèmes** : planifié à partir de 6 h (`VISION_HEURE_LANCEMENT`) ; le lancement manuel depuis la
  console reste immédiat.
- **Texte LSG** : 327 versets avec ponctuation collée (dont 11 « eton ») — correction de données à préparer.
- **Connais ton Église** : contenu à importer (`importer_connais_ton_eglise`) puis à publier dans la console.

## 6. Contrôles après déploiement (9 décembre 2026, 16:45, lecture seule)

| Contrôle | Résultat |
|---|---|
| `/healthz/profond` | ✅ 200 — base, cache, stockage privé `ok` |
| Racine → console ; `/api/v2/bible/versions/` | ✅ 302 → `/console/` ; 200 |
| `/api/v2/presence/zones/`, `/api/v2/presence/signal/`, `/api/v2/vision/accueil/` | ✅ 401 (point d'accès présent, connexion exigée ; 404 avant) |
| `/api/v2/console/evenements/<id>/presence/`, `…/affiche-presence.pdf` | ✅ 403 sans session (présents) |
| `/telecharger/` (lien de l'affiche A4) | ✅ 302 → fiche Play Store |
| Console compilée | ✅ page Événement avec zone de présence (Leaflet), supervision, affiche A4 ; formulaire avec bannière |
| Application 1.14.0 sur le Samsung (production) | ✅ accueil, agenda, fiche « Alliance de Bénédiction 2027 » sans erreur |
| Coupure de service | ≈ 2 min (502 puis 404 Traefik le temps du contrôle de santé du nouveau conteneur) |
| Celery Beat (tâches `presence-suivi`, `vision-lancement-themes`) | ⏳ à confirmer par la commande ci-dessous |

Lecture seule — tâches planifiées enregistrées après le redémarrage de Celery Beat :

```bash
cd /home/ubuntu/abmci && docker compose exec -T abmciweb python manage.py shell -c "from django_celery_beat.models import PeriodicTask as P; print(list(P.objects.filter(name__in=['presence-suivi','vision-lancement-themes','vision-notification-parole']).values_list('name','enabled','last_run_at')))"
```

## 7. Deuxième déploiement du 9 décembre (18:37) : invitations et mobilisation

`517a718` déployé par `mise_a_jour_prod.sh` (coupure ≈ 1 à 2 min). Contrôles en lecture seule : santé `ok` ; logo
des e-mails servi (`/static/invitations/…` 200) ; `/portail/invitation/…` et `/portail/presence/…` 200 ;
lien d'invitation invalide → 410 ; `/q/<code>` → page de pointage ; route de repli de l'application 1.13.0
présente. **Défaut constaté** : l'API membre des invitations répondait 403 (au lieu de 401) à un jeton expiré,
ce qui aurait empêché la 1.14.0 de renouveler sa session sur ces écrans (aucun impact sur la 1.13.0, qui ne
l'appelle pas) → corrigé (`de01773`), **déployé le 9/12 à 23:08** : jeton expiré ou absent → 401 (invitations,
présence du membre via le portail), santé `ok`, pages et routes du module inchangées (contrôles en lecture seule).
Restent à faire : `regenerer_qr_evenements`, vérification du serveur d'e-mails de production.

## 8. Procédures : mise en production, retour arrière, validations réelles

**Serveur (déjà déployé jusqu'à `de01773` ; correctifs de performance du 10/12 à déployer)** —
`bash scripts/mise_a_jour_prod.sh` : point de retour (commit noté) + `pg_dump` vérifié, avance rapide de `main`,
compilation console/portail, `docker compose up -d --build` (dépendance `openpyxl` installée, migrations additives
`invitations/0001` et `fidele/0011` appliquées et `collectstatic` par l'entrypoint, Celery et Celery Beat
redémarrés avec la tâche `invitations-cycle`), contrôles `healthz/profond`. Puis, une fois :
`docker compose exec -T abmciweb python manage.py regenerer_qr_evenements --simulation` puis sans `--simulation`.
Variables facultatives : `URL_PUBLIQUE` (sinon déduite de `SITE_URL`), `INVITATIONS_FROM_EMAIL`,
`ANDROID_CERT_SHA256` (App Links : empreinte du certificat de signature de l'application, Play Console →
Intégrité de l'application), `THROTTLE_INVITATIONS_RATE`, `THROTTLE_INVITATIONS_CODES_RATE`.

**Retour arrière serveur** : `git checkout <commit noté par le script> && docker compose up -d --build` ; les
migrations ne font qu'ajouter (tables et colonne nouvelles) et restent compatibles avec le code précédent ;
restauration de la base seulement en dernier recours (`scripts/restauration.sh` avec le dump du jour).

**Application** : AAB `build/livraison-1.14.0+32/` en production après les déclarations (§ 1) ; déploiement
progressif conseillé (20 % puis 100 %) ; retour arrière = interrompre le déploiement progressif dans la Console (une
version déjà installée ne peut pas être rétrogradée : corriger par une 1.14.1, code 33).

**Validations réelles à faire (ne pas les déclarer validées avant)** :
- FCM : commande « notification à vous seul » (§ 4) avec la 1.14.0 installée, application ouverte, en arrière-plan,
  écran verrouillé et fermée ; puis une invitation de test à vous seul (campagne ciblant votre seule fiche) pour la
  notification riche à actions.
- SMTP : invitation externe de test vers votre seule adresse (console → invité externe → valider), vérifier
  réception, rendu, liens, désinscription ; en-têtes SPF/DKIM du message reçu.
- Caméra de la console : ouvrir l'onglet « Accueil » d'un événement dans Chrome sur un téléphone Android, autoriser la
  caméra, scanner un pass PDF affiché sur un autre écran.
- iOS : bloqué tant que l'identifiant de bundle App Store n'est pas fourni (valeur par défaut dans le projet).
- LiveKit à plusieurs participants réels en production : salon de recette privé, Samsung + navigateur.

---

# Historique — évaluation du 28-29 novembre 2026 (1.12.0)

Date de l'évaluation : 28 novembre 2026, mise à jour le **29 novembre 2026** après le déploiement du backend V2 en production par l'équipe et la recette de l'application sur la production ([`RECETTE_PRODUCTION.md`](RECETTE_PRODUCTION.md) ; contrôle final, détail et scores par composant dans [`PRODUCTION_READINESS.md`](PRODUCTION_READINESS.md)). Périmètre : lots 00 à 10 et innovations INN-01 à INN-32 (backend Django, console React, portail web, application Flutter 1.12.0+30).

### Décision

**Backend** : la branche `v2/lot10` (`0a854bb`) tourne en production depuis le 28/11 au soir. L'équipe l'a
déployée elle-même ; toutes les migrations sont appliquées et les nouveaux modules restent fermés par drapeau.
Deux correctifs issus de la recette (`377debb`, `6234ccb`) sont **à déployer**.
**Application Android** : **NO-GO pour une publication en production sur le Play Store aujourd'hui, GO pour une
piste de test interne** avec un AAB construit depuis le dernier commit Flutter (7 corrections de recette). La 4G, les
notifications push réelles et la build release restent à valider.
**Salons LiveKit, IA, Paystack et iOS** : toujours bloqués (voir ci-dessous).

### Critères et état

| Critère | État | Preuve / commentaire |
|---|---|---|
| Tests backend | ✅ 329/329 (29/11) | Suite complète séquentielle sous **Django 5.2.19 LTS** ; 14 erreurs de tests corrigées le 28/11 au soir (tests IA et quiz recréant l'édition LSG déjà fournie par la migration `bible 0003`, aucun défaut applicatif) (Django 4.2 en fin de support depuis avril 2026) ; 8 tests de non-régression des correctifs du contrôle final (`api/test_go_no_go.py`) |
| Tests console / portail | ✅ | Console : 16 fichiers, 41 tests ; portail : 13 fichiers, 52 tests ; builds Vite OK (délais de test adaptés à l'exécution parallèle) |
| Tests Flutter | ✅ 100/100 (29/11) | `flutter test` vert, dont un **balayage des 44 routes nommées** (aucune exception de rendu) et des tests pour chaque anomalie de la recette production ; mot de passe plus mémorisé, sauvegarde cloud désactivée |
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
| Recette appareil (local) | ✅ Samsung | 28 fonctionnalités ouvertes sans erreur sur la build finale ; réaction, commentaire, story, prière privée créés depuis l'appareil ; hors ligne et reprise ; « Mes dons » + reçu PDF (téléchargement, partage, contenu) ; centre de notifications : chaque type présenté et ouvert au bon écran. Appui sur une **push** réelle non testable sans Firebase de test (même code, couvert par les tests) |
| WebSockets (messagerie temps réel) | ✅ | Servis par Uvicorn : `websockets` ajouté à `requirements.txt` (sous WSGI la connexion renvoyait 404) — reconstruire l'image (`up -d --build`, déjà prévu) |
| Liens des e-mails (domaine) | ⚠️ À vérifier | Confirmation et réinitialisation utilisent l'enregistrement `Site` (`example.com` en local) : vérifier qu'il vaut `administration.abmci.com` en production (lecture seule, **[VALIDATION]**) : `docker compose exec abmciweb python manage.py shell -c "from django.contrib.sites.models import Site; print(Site.objects.get_current().domain)"` ; les liens codés en dur vers la production ont été supprimés (staging isolé) |
| Build Android | ⏳ | APK profil 1.12.0 compilé et installé sur le Samsung ; AAB de publication reporté à la fin des corrections (à la demande) |
| Build iOS | ❌ **Bloquant iOS** | Identifiant de bundle = `com.example.allianceConnect` (valeur par défaut) : fournir l'identifiant App Store réel avant toute build iOS |
| Fiches stores | ⏳ | Captures 1.12.0, textes et déclarations de confidentialité (micro / reconnaissance vocale) à mettre à jour ; déclaration de service de premier plan « synchronisation » à retirer (permission supprimée, aucun service de premier plan) |
| Sécurité (contrôle final) | ✅ | 6 failles P1 et 4 P2 corrigées et testées : WebSocket anonyme, suppression de compte, dépendances vulnérables (pip-audit 201 → 0), limitation de débit, révocation JWT, fichiers privés devinables… (`PRODUCTION_READINESS.md` § 2) |
| Reconnexion à la mise en production | ⚠️ À annoncer | Les jetons émis avant le contrôle de révocation sont refusés : chaque utilisateur se reconnecte une fois (vérifié sur appareil : retour propre à la connexion) |
| Salon de prière (INN-12) — interface | ✅ | Refonte immersive validée en réel (serveur LiveKit local, 4 participants : Samsung + navigateur organisateur + 2 navigateurs) : photos, rôles, halo vocal sur événements LiveKit réels, modes galerie/intervenant/conférence, thème clair, panneaux, réactions, discussion dans les deux sens, mini-lecteur (application et portail), reconnexion après coupure du serveur (web ≈ 10 s, Samsung ≈ 60 s), promotion co-organisateur immédiate ; captures `docs/captures/refonte-salon/` |
| Live Bible (INN-12) | ✅ | Affichage automatique (y compris arrivée en cours), navigation et surlignage synchronisés web ↔ Samsung, confier → accepter → surligner depuis le Samsung → reprendre, action non autorisée refusée par le serveur, projection |
| Serveur LiveKit | ⚠️ Prêt à déployer | Configuration de production corrigée le 29/11 (la clé du webhook n'était pas interprétée : LiveKit refusait de démarrer ; TURN/TLS et relais TURN rectifiés), mise en service par `scripts/deploy_livekit_prod.sh` après création des DNS `salons` et `turn`. Épingle passée à **v1.13.1** avec médias UDP multiplexés sur un port (`7882/udp`, `deploy/livekit`), validée localement, non déployée (la v1.8.4 boucle avec livekit-client web 2.25). `lk load-test` local : 3 salles × 40 pistes reçues, 0 % de perte ; un essai plus large échoue à la signalisation sur le Mac saturé (non concluant). TURN/TLS, UDP mobile sans USB, 4G et Bluetooth : **BLOQUÉ** sans serveur LiveKit joignable depuis Internet |
| Charge Django des salons | ⚠️ 500 / ❌ 2 500 | **28/11 soir, Redis + 4 workers Uvicorn** (`--timeout-worker-healthcheck 30`, exécuteur Live Bible borné, `CONN_MAX_AGE=0`) : 10 salons × 50, 500/500 jetons, 500 WebSockets ; diffusion Live Bible en régime établi **p50 127 à 470 ms, p95 3,2 à 5,4 s**, 0 à 1 erreur selon le passage. **L'objectif p95 < 500 ms n'est pas atteint** sur le Mac de développement, saturé par les 4 workers, Redis, PostgreSQL et le générateur de charge. À 2 500, le test a été interrompu (non concluant). `CONN_MAX_AGE > 0` sous ASGI épuise PostgreSQL (« too many clients ») : prévoir PgBouncer. **À remesurer sur un serveur dédié** |
| Guide de prière (INN-07) | ✅ | Temps guidé Lire → Méditer → Prier (minuteur) → Réfléchir → Appliquer → Noter, célébration, couvertures et frise : testé sur Samsung (jour marqué lu puis rétabli) et navigateur (desktop et 390 px) |
| Second participant Flutter (émulateur) | ⏳ Non fait | Les participants supplémentaires étaient des navigateurs (portail) ; un 2e appareil Flutter réel ou émulé reste à faire sur le staging |
| Recette production (application) | ⚠️ Partielle | 29/11, Samsung sur `administration.abmci.com`, Wi-Fi : mise à jour sans perte de session, 67 routes de l'application présentes, modules V2 masqués par drapeau ; **7 anomalies Flutter corrigées et testées** (en-tête des prières, rafraîchissement hors écran, messages techniques, faux « à jour » des notifications, carte et paysage des signalements, erreurs non gérées sur 404) ; Wi-Fi local dégradé ; 4G et push **à faire** ([`RECETTE_PRODUCTION.md`](RECETTE_PRODUCTION.md)) |
| Production | ✅ Déployée (backend) | `main` (fusion de toutes les branches, 29/11) ; racine → nouvelle console, ancien back-office sous `/back-office/` ; Bibles OST, KJV et Martin importées (intégrité OK) et publiées avec export hors ligne ; mise à jour courante : `scripts/mise_a_jour_prod.sh` |
| Accès 4G MTN | ❌ **À investiguer (critique si général)** | 29/11 : sur le Samsung, l'app (forcée sur les données mobiles par Android) n'atteint pas le serveur via MTN. Résolution DNS débloquée par l'IPv4 d'abord (`10f71d0`), mais le premier paquet TLS n'est jamais acquitté (retransmis 3 à 6 fois) ; en Wi-Fi le serveur répond. Test 4G sans Wi-Fi et contrôle du pare-feu serveur à faire |

### Conditions pour passer à GO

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

### Verdict par composant (29 novembre 2026)

| Composant | Verdict | Motif |
|---|---|---|
| Backend Django (API, WebSocket, migrations, RBAC) | En production | 329/329 tests ; déployé le 28/11 ; 2 correctifs à déployer |
| Portail web (PWA) | GO staging | 52/52 tests, recette réelle salle + guide (desktop et mobile), fragments périmés rechargés après publication |
| Console | GO staging | 41/41 tests, « Terminer pour tous » confirmé |
| Application Android | GO piste interne / NO-GO Play production | 100/100 tests, recette production partielle (7 corrections) ; 4G, push et AAB release à valider |
| Application iOS | NO-GO | Identifiant de bundle par défaut, non compilée |
| Salons LiveKit | NO-GO production | Serveur v1.13.1 prêt, non déployé ; TURN/TLS, UDP mobile, 4G et charge média **BLOQUÉ** ; objectif de charge Django non atteint en local |
| Notifications Firebase réelles | BLOQUÉ | Projet de test à créer ; jamais validé par simulation seule |
| IA réelle | BLOQUÉ | Aucune clé de test |
| Paystack sandbox | Partiel | Initialisation/vérification réelles OK ; paiement complet, webhook et remboursement à rejouer sur le staging |
| **Production (nouveaux modules, Play Store)** | **NO-GO** | Conditions ci-dessus ; aucune action sans accord écrit |
