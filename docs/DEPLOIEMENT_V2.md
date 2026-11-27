# Déploiement d'Alliance Connect 2.0 (staging puis production)

Complète `docs/DEPLOIEMENT_SECURISE.md` (correctifs P0/P1, à appliquer en premier). Chaque étape **[VALIDATION]** touche
un serveur : elle n'est exécutée qu'après accord explicite. Aucune valeur secrète ne doit apparaître dans un ticket, un
chat, un commit ou une sortie de commande.

## 1. Staging isolé

1. Serveur ou projet compose distinct ; DNS `STAGING_HOST` vers le proxy Traefik existant.
2. `cp .env.staging.example .env.staging && chmod 600 .env.staging` puis renseigner les valeurs **de test** (Paystack
   `sk_test_`, clé IA de test avec `IA_BUDGET_MENSUEL_USD` bas, projet Firebase de test dans `creds/firebase-staging.json`).
3. Copie anonymisée des données **[VALIDATION]** :
   ```
   bash scripts/sauvegarde.sh /chemin/sauvegardes           # côté production, dump vérifié
   bash scripts/restauration.sh <base_….dump> abmci_staging --confirmer   # côté staging
   DJANGO_ENV=staging python manage.py anonymiser_base --copie-confirmee [--mot-de-passe-equipe …]
   ```
   L'anonymisation remplace identités, coordonnées, prières, notes pastorales, messages, CV, conversations IA, enfants ;
   supprime sessions, jetons, appareils FCM et historiques (aucune notification ne peut atteindre un vrai téléphone).
4. `docker compose -p abmci-staging -f docker-compose.staging.yml --env-file .env.staging up -d --build`
5. Contrôles : `curl -fsS https://$STAGING_HOST/healthz/profond` → `{"statut": "ok", …}` ;
   `python manage.py check --deploy` ; `python manage.py migrate --check`.

## 2. Recette staging (à signer)

- **Chaînes métier rejouables** : `scripts/recette/chaines_e2e.py` (8 chaînes, 43 étapes : inscription, publication,
  rendez-vous, billetterie, aide, formation, emploi, paiement), lancé par `manage.py shell` avec `DJANGO_ENV=staging`
  (refusé en production) ; comptes de test, sessions console et capture SMTP décrits dans l'en-tête du script.
- **Rôles** : visiteur (portail), non-fidèle, fidèle, responsable local, national — menus, permissions, périmètre par assemblée.
- **Paystack sandbox** : don ponctuel et récurrent, campagne, billet payant ; webhook signé reçu une seule fois
  (rejouer le même événement : pas de double crédit) ; remboursement total et partiel ; double clic sur « Payer ».
- **Notifications** : application ouverte, en arrière-plan, fermée ; renouvellement du jeton FCM après réinstallation.
- **Sessions** : expiration et rafraîchissement JWT, reconnexion, déconnexion ; liens profonds (événements, dons,
  réinitialisation du mot de passe).
- **IA** : paramètres console (activation, modèle, effort, quota, plafond, urgences) ; assistant (citations vérifiées,
  détresse → numéros d'urgence + orientation pastorale) ; copilote limité au périmètre ; prédication (transcription →
  analyse → relecture → publication → traduction).
- **PWA** (console et portail) : installation, mode hors ligne, mise à jour du service worker.

## 3. Production **[VALIDATION]**

Ordre : sauvegarde → code → migrations → redémarrage → contrôles. Aucune migration ne supprime de données (expand &
contract). Migrations sensibles : `formation 0002 ×2 + 0003_merge` (renommage conditionnel de `format_`),
`fidele 0007_prayerrequest_prive`, `ia 0001-0003`.

```
bash scripts/sauvegarde.sh ~/backups/abmci            # dump vérifié + sommes SHA-256
git fetch && git checkout <commit validé en staging>
docker compose run --rm -T abmciweb python manage.py migrate --plan   # relire le plan
docker compose up -d --build abmciweb celery celery-beat
curl -fsS https://administration.abmci.com/healthz/profond
```

Nouvelles variables (toutes facultatives, valeurs par défaut sûres) : `IA_FOURNISSEUR`, `ANTHROPIC_API_KEY` (ou
identifiants du fournisseur cloud choisi), `IA_MODELE`, `IA_BUDGET_MENSUEL_USD`, `IA_QUOTA_*`, `IA_URGENCES`,
`IA_TARIFS_JSON`, `IA_TRANSCRIPTION_*`, `PRIVATE_MEDIA_ROOT` (volume persistant **privé**, non servi par le web),
`EXTRA_ALLOWED_HOSTS`. Feature flags : tous les nouveaux modules sont livrés **désactivés** et s'ouvrent depuis la console.

## 4. Supervision et retour arrière

- Sondes : `/healthz` (conteneur) et `/healthz/profond` (base, cache, stockage privé) dans Prometheus / alerting ;
  console « Consommation de l'IA » (dépense du mois / plafond) ; journaux d'audit `tracer`.
- **Retour arrière applicatif** : `git checkout <commit précédent noté>` puis redémarrage ; les migrations ajoutées
  sont compatibles avec l'ancien code (colonnes ajoutées / NULL), aucun retour de schéma nécessaire.
- **Retour arrière fonctionnel** : désactiver le flag du module concerné dans la console (effet immédiat, sans déploiement).
- **Retour arrière données** (dernier recours) : `scripts/restauration.sh` vers une base neuve, bascule après vérification.

## 5. Application mobile 1.12.0+30

- Android : identifiant `com.allianceconnect.app` et signature inchangés ; `flutter build appbundle --release` →
  piste de test interne Play avant production. Nouvelles déclarations : micro et reconnaissance vocale (dictée de
  l'assistant, traitement sur l'appareil).
- iOS : **fixer d'abord l'identifiant de bundle réel** (actuellement `com.example.allianceConnect`) ; textes
  `NSMicrophoneUsageDescription` et `NSSpeechRecognitionUsageDescription` ajoutés ; build signée via Xcode.
- Compatibilité : les anciennes versions continuent de fonctionner (API inchangées, champs ajoutés seulement) ;
  `build_minimum` du paramétrage mobile permet d'imposer une mise à jour si nécessaire.
