# Recette de l'application Flutter sur la production — 29 novembre 2026

**Cible** : `https://administration.abmci.com` (branche `v2/lot10`, commit `0a854bb`, déployée par l'équipe le
28/11/2026 au soir), sans localhost, sans `adb reverse` et sans données simulées.
**Appareil** : Samsung (Android), application 1.12.0+30 en build *debug* pointée sur la production, installée **en
mise à jour** de l'application existante (installée le 20/08/2025).
**Compte** : compte réel de l'utilisateur, connecté par lui-même sur l'appareil. Le compte de recette local
n'existe pas en production.
**Règles** : production en lecture seule. Aucune publication, aucun like ou commentaire, aucun don, aucune
inscription, aucune notification collective. Seule écriture : la synchronisation automatique de lecture biblique
du compte (`POST /api/v2/bible/moi/synchroniser/`), propre à ce compte.
**Réseau** : Wi-Fi uniquement pour l'instant (la 4G reste à faire, l'utilisateur doit basculer le réseau).

## Synthèse

- **Compatibilité API** : les 67 routes GET appelées par l'application ont été sondées sans authentification. Aucune
  n'est absente. Les 4 routes V2 qui répondent 404 (`academy`, `campagnes`, `eglise`, `mediatheque`) sont des
  modules désactivés par drapeau, ce qui est le comportement attendu.
- **Mise à jour sans perte** : la date d'installation d'origine est conservée et la session a tenu après trois
  mises à jour successives de l'APK.
- **7 anomalies Flutter trouvées, corrigées, testées et commitées localement** (dépôt `alliance_connect`, non
  poussé), plus **2 correctifs backend** (dépôt `abmci`, à déployer avec votre accord).
- **Pas encore fait** : la 4G, les notifications push réelles (déclenchement par l'utilisateur), les salons
  LiveKit (serveur non déployé, drapeau fermé) et la build de publication AAB.

## Matrice

| Fonctionnalité | Résultat local | Résultat production | Anomalie | Correction nécessaire |
|---|---|---|---|---|
| Installation en mise à jour | OK | ✅ Date d'installation d'origine conservée, données et session conservées après 3 mises à jour | — | — |
| Authentification | OK | ✅ Connexion réussie (compte réel) | Déconnexion de tous les utilisateurs au déploiement : le contrôle de révocation JWT (`CHECK_REVOKE_TOKEN`) refuse les jetons émis avant | Comportement voulu, à annoncer aux utilisateurs. L'ancienne application publiée efface aussi la session si le refresh est refusé : pas de boucle d'erreurs |
| Persistance de session / refresh JWT | OK | ✅ Session conservée après les mises à jour ; refresh refusé → retour propre à la connexion | — | — |
| Accueil (méditation, bannières, à venir) | OK | ✅ Réponses en 0,3 à 2 s quand le Wi-Fi est correct | Avant le déploiement : délais dépassés (cause réseau, voir ci-dessous) | — |
| Profil | OK | ✅ Nom, assemblée, raccourcis | — | — |
| Carte Alliance ID (V2) | OK | ✅ API V2 en 0,3 s, QR affiché | — | — |
| Mur de prières (écran ouvert depuis l'accueil) | OK | ❌ → ✅ La liste se charge, mais titre, bouton retour et filtres sont invisibles | Liste horizontale sans hauteur bornée dans le bas de l'AppBar : la mise en page échoue (« Horizontal viewport was given unbounded height ») | **Corrigé** `57cb69e` + test ; vérifié sur l'appareil |
| Rafraîchissement du fil de prière | — | ⚠️ → ✅ 100 demandes rechargées toutes les 45 s, même pendant la lecture de la Bible | Fil intégré à Communauté gardé en mémoire et toujours actif ; le serveur ignorait `page_size=10` | **Corrigé** : pause hors écran `b20af5c` (app) ; `page_size` respecté `6234ccb` (serveur, **à déployer**) |
| Bible : lecture, recherche hors ligne, audio | OK | ✅ Lecture, recherche « berger » (69 versets, hors ligne), lecture audio disponible | — | — |
| Bible : éditions | OST, JND, LSG, KJV, Martin… | ⚠️ Seules LSG et JND sont publiées ; les autres apparaissent « sous réserve de licence » | Éditions du domaine public (OST, Martin, KJV) non importées en production | Données serveur : `importer_bible` puis publication dans la console, **sur validation** |
| Bible : plans, « Mes lectures » | OK (drapeau ouvert) | ✅ Message « Les plans de lecture ne sont pas encore ouverts » (drapeau `parcours` fermé) | — | Ouvrir le drapeau si souhaité |
| Agenda / événements | OK | ✅ Squelette puis liste, ou erreur avec « Réessayer » quand le réseau tombe | — | — |
| Dons (consultation uniquement) | OK (paiement simulé) | ⚠️ → ✅ Écran correct ; en cas d'échec réseau, l'utilisateur voyait « TimeoutException after 0:00:20.000000 » | Texte technique affiché (18 écrans concernés) | **Corrigé** : message lisible centralisé dans `ErrorState` (`fa60c37`, `7cc165f`). Aucun paiement effectué |
| Cultes en direct (YouTube) | OK | ✅ Onglets direct, à venir, vidéos, playlists | — | — |
| Assemblées (carte) | OK | ✅ Cathédrale à 1,4 km, filtres | — | — |
| Signalements (lecture) | OK (liste vide) | ❌ → ✅ Écran rouge sur la carte d'un signalement existant ; en paysage, l'état d'erreur déborde de 82 px | `Material` recevait à la fois `shape` et `borderRadius` ; colonne non défilable | **Corrigé** `6e681e7`, `ebd3e76` + tests (le test du paysage échoue sans le correctif) |
| Centre de notifications | OK | ❌ → ✅ Après un échec réseau, « Vous êtes à jour ! » s'affichait alors que le badge indiquait 3 notifications non lues | L'erreur partait dans un SnackBar et laissait un faux état vide | **Corrigé** `7cc165f` : erreur et « Réessayer » + test |
| Communauté (membres, agenda, prières) | OK | ✅ | — | — |
| Paysage (rail de navigation) | — | ✅ Bascule automatique | — | — |
| Modules V2 désactivés (messagerie, stories, salons, pastorale, solidarité, emploi, business, academy…) | OK | ✅ Masqués (drapeaux fermés), aucune entrée vide ; leurs API répondent 404 | — | Ouverture par drapeau, après une recette ciblée |
| Emploi, Academy, Quiz sur une réponse 404 | — | ⚠️ → ✅ (écrans non accessibles tant que les drapeaux sont fermés) | Le Future d'un onglet non affiché n'avait pas d'écouteur : erreur non gérée, remontée comme **plantage fatal** dans Crashlytics en version publiée | **Corrigé** `7b6a191` + balayage des 44 routes nommées (aucune exception) |
| Salons de prière, Live Bible, transfert du contrôle, reconnexion | OK en local (LiveKit 1.13.1, Samsung + navigateurs) | ⏳ Non testable : LiveKit non déployé, drapeau fermé | — | Déployer LiveKit 1.13.1 avec TURN/TLS, sur validation |
| Notifications push réelles (ouverte, arrière-plan, fermée) | — | ⏳ À faire : envoi déclenché par l'utilisateur vers le compte de recette | — | — |
| 4G | — | ⏳ À faire : l'utilisateur doit basculer le téléphone en données mobiles | — | — |
| Wi-Fi | — | ⚠️ Partiel : le réseau « OGAH » est dégradé (RSSI −70 à −75 dBm, débit descendant 5 Mbit/s, sonde Android à 6,3 s) et provoque des délais de 20 s intermittents | Environnement de test, pas un défaut de l'app ni du serveur (le serveur répondait en 0,8 à 1,7 s depuis le Mac au même moment) | Refaire la passe sur la 4G et sur un Wi-Fi sain |
| Tableau de bord du back-office | — | ⚠️ `RuntimeWarning` « naive datetime » dans les journaux de déploiement | Bornes de période naïves sur les `DateTimeField` (le dernier jour était aussi exclu après minuit) | **Corrigé** `377debb` + test (**à déployer**) |
| Journaux du conteneur web | — | ⚠️ Bruit « Operation not permitted » au démarrage | `chmod` sur des fichiers média appartenant à un autre utilisateur | **Corrigé** `1f4d7bc`, `ebc5c3c` (**à déployer**) |

## Constats serveur (lecture seule)

- `/healthz/profond` OK, console 200, portail 404 (fermé par configuration), API V2 présentes.
- Avertissements au déploiement, sans effet bloquant : GDAL 3.6.2 inférieur à 3.9 (`gis.W001`, image Debian
  bookworm) et `StreamingHttpResponse` à itérateur synchrone sous ASGI (téléchargements de fichiers).
- Anciens dumps mémoire de gunicorn (octobre 2025) déplacés par l'équipe ; `ulimits core: 0` ajouté (`d31ddb7`).

## Captures

`docs/captures/recette-production/` : avant/après des corrections (en-tête des prières, notifications, dons,
signalements) et écrans de production. Les captures qui montrent des données personnelles d'autres membres ou de
l'utilisateur ne sont pas versionnées.

## Verdict Google Play

**NO-GO pour une publication en production sur le Play Store aujourd'hui. GO pour une piste de test interne**, avec
un AAB construit à partir du dernier commit Flutter (`ebd3e76` ou plus récent), qui contient les 7 corrections.

Conditions pour passer à GO production :

1. Passe complète en 4G, puis sur un Wi-Fi sain.
2. Push réelle validée app ouverte, en arrière-plan et fermée, avec ouverture sur le bon écran.
3. Build **release** (AAB) installée depuis la piste interne : vérifier Crashlytics, l'absence d'écran gris et la
   reprise de session.
4. Annonce aux utilisateurs de la reconnexion unique due au déploiement.
5. Fiche Play à jour (captures 1.12.0, déclarations micro et reconnaissance vocale).
