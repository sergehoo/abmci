# Roadmap — Alliance Connect 2.0

Référence : `docs/CAHIER_DES_CHARGES_V2.md` (§18). Chaque lot est testé puis validé avant toute activation en production.

| Lot | Périmètre | Priorité | État |
|---|---|---|---|
| 00 | Sécurité, continuité, staging, compatibilité API | P0 | **Partiel** — P0/P1 en production, tests sous Django 4.2, API v2 versionnée ; reste : staging, rotation des secrets, Django 5.2 LTS |
| 01 | Fondations React PWA, design, auth, RBAC, navigation | P0 | **Livré (branche `v2/lot00-01-console`, non déployé)** |
| 02 | Migration administration : fidèles, assemblées, événements, formations, Eden, prières, rapports | P0 | **Livré (vagues 1 et 2, non déployé)** — reste : parité validée par les utilisateurs, modules de formation, dons |
| 03 | Flutter : design, navigation, sessions, push, parcours existants | P0 | **Livré : 1.2.0+20** (paramétrage distant, mises à jour, biométrie, préférences de notification, accessibilité, Crashlytics) — non publié |
| 04 | Alliance ID, réseau social, groupes, messagerie, stories | P1 | **Livré (vagues 1 et 2, non déployé)** — fonctions sociales derrière flags désactivés ; recette sur staging |
| 05 | Portail communautaire web | P1 | **Livré (vagues 1 et 2, branches `v2/lot05-portail` et `v2/lot05-vague2`, non déployé)** — portail public + SEO, prédications, espace membre complet (carte, invitations, fil, prières, messagerie, dons, entraide) ; app 1.5.0+23 (invitation) ; flag `portail` désactivé |
| 06 | Spiritualité, pastorale, Bible, directs, événements, médiathèque | P1 | **Livré (vagues 1 et 2, branches `v2/lot06-pastorale-medias` et `v2/lot06-vague2`, non déployé)** — rendez-vous pastoral, médiathèque + podcast, témoignages, parcours et journal spirituels, salons de prière, programme et attestations ; app 1.7.0+25 ; flags désactivés |
| 07 | Solidarité, emploi, business, bénévolat, financement | P2 | **Livré (branches `v2/lot07-solidarite` puis `v2/lot07-vague2`, non déployé)** — vague 1 : demandes d'aide, campagnes de financement, bénévolat (app 1.8.0+26) ; vague 2 : Alliance Emploi (offres modérées, CV privés, candidatures, alertes), Alliance Business (annuaire vérifié, mise en relation, compétences communes), billetterie (Paystack, quotas, QR signés, anti-double scan, remboursements) ; app 1.9.0+27 ; flags désactivés ; `PRIVATE_MEDIA_ROOT` à monter |
| 08 | Academy, Kids, quiz, mentorat | P2 | **Livré (branche `v2/lot08`, non déployé)** — vague 1 : Academy (cours en ligne du catalogue formation, évaluations, certificats, espace formateur), quiz bibliques (banque validée, quiz du jour, challenges, badges) ; vague 2 : Kids (contrôle parental, contenus validés), mentorat (parcours de baptême, rencontres pastorales) ; app 1.10.0+28 ; flags fermés ; contenus à valider |
| 09 | IA spirituelle, prédications, traduction, copilote | P2 | **Livré (branche `v2/lot09`, non déployé)** — socle Claude (quotas, consommation ; repli retiré au lot 10), assistant spirituel, copilote administratif, prédications intelligentes, traduction ; app 1.11.0+29 ; activation après clé API, contrat de traitement et relectures |
| 10 | Recette, sécurité, stores, supervision, publication | P0 | **Code livré (branche `v2/lot10`, non déployé) — décision NO-GO production / GO staging** (`docs/GO_NO_GO_PRODUCTION.md`) : balayage sans 500, migrations vérifiées sur base « production », anonymisation staging, sauvegarde/restauration, healthcheck profond, staging compose ; IA multi-fournisseur, plafond mensuel, activation par fonction, citations vérifiées, transcription audio ; **refonte UX/UI Flutter 1.12.0+30** (accueil social, Découvrir, Publier, Communauté, Profil, mode sombre). Reste : staging réel, Paystack sandbox, clé IA de test, Firebase de test, identifiant iOS, fiches stores |

## Prochaines étapes (après le lot 10) : staging réel puis décision GO

0. **Lever les blocages de `docs/GO_NO_GO_PRODUCTION.md`** : staging HTTPS isolé (`docker-compose.staging.yml`), copie anonymisée,
   Paystack sandbox, clé IA de test, projet Firebase de test, identifiant de bundle iOS, recette signée par rôle.

## Étapes antérieures (référence)

1. **Staging** : sous-domaine, base copie anonymisée, déploiement de la branche v2, validation PWA sous Chrome.
2. **Django 5.2 LTS** sur staging (4.2 n'est plus maintenue), suite de tests + contrats mobiles.
3. ~~Paramètres, Fidèles, Assemblées en React~~ (vague 1 livrée) — retirer l'entrée « ancienne interface » des
   fidèles après validation de la parité par les utilisateurs (et passer l'ancienne suppression en corbeille).
4. ~~Événements, formations, Eden, prières, rapports~~ (vague 2 livrée) — compléter : modules de formation,
   finances (dons) en React, retrait progressif des entrées « ancienne interface » après validation.
5. **Recette utilisateurs** sur staging (opérateurs réels, rôles attribués) avant d'ouvrir la console en production.
6. Recherche globale serveur (ADM-12), MFA des administrateurs, notifications temps réel, régions / districts.
7. **Portail (lot 05)** : rédiger les pages « Découvrir » et choisir les événements à publier, valider le rendu
   des liens partagés (WhatsApp, Facebook) sur staging, puis ouvrir le flag `portail` ; déclarer le sitemap à
   Google Search Console. Renseigner la chaîne YouTube des prédications ; tester un don réel de faible montant
   sur staging (retour Paystack vers le portail) avant ouverture.

## Règles de migration (expand & contract)

- Ajouts compatibles uniquement (nouvelles tables, API v2) ; aucune suppression d'endpoint utilisé par une version mobile distribuée.
- Coexistence : chaque module reste accessible dans l'ancien back-office tant que son équivalent React n'est pas validé.
- Feature flags côté serveur pour toute nouvelle fonction ; rollback = désactiver le flag ou revenir au commit précédent (migrations additives).
