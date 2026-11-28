# Cahier des charges — Alliance Connect 2.0

**ABMCI — Refonte et extension de la plateforme communautaire**

Version 2.0 — Document de cadrage à valider

## 1. Contexte
Alliance Connect doit évoluer vers une plateforme sociale, spirituelle et solidaire ouverte aux fidèles, non-fidèles, visiteurs et diaspora. Le backend Django et l’application Flutter sont déjà en production. Préserver les acquis, les données et les utilisateurs. La refonte intégrale de l’administration en React TypeScript PWA est obligatoire. Le portail communautaire React PWA est proposé en complément.

## 2. Vision et objectifs
**Alliance Connect — Connectés par la foi, unis pour la vie.**
Renforcer l’engagement, l’évangélisation digitale, la gestion administrative, la solidarité, la formation et l’accès à distance aux services spirituels. Un compte unique et un référentiel centralisé desservent tous les univers.

## 3. Continuité de production
| ID | Exigence |
|---|---|
| PROD-01 | Préserver les comptes existants |
| PROD-02 | Conserver les données historiques |
| PROD-03 | Maintenir la compatibilité des anciennes versions mobiles |
| PROD-04 | Conserver les identifiants Android et iOS |
| PROD-05 | Conserver les signatures de publication |
| PROD-06 | Ne pas supprimer brutalement les endpoints existants |
| PROD-07 | Versionner les nouvelles API si nécessaire |
| PROD-08 | Déployer progressivement |
| PROD-09 | Prévoir un rollback testé |
| PROD-10 | Tester les migrations sur une copie sécurisée de production |
| PROD-11 | Préserver les configurations Firebase et notifications |
| PROD-12 | Aucun déploiement sans validation |

La rotation des secrets exposés peut imposer une révocation des sessions ; prévoir une reconnexion fonctionnelle. Les corrections urgentes de sécurité priment sur la compatibilité des comportements vulnérables.

## 4. Architecture technique
| Couche | Cible |
|---|---|
| Backend | Django 5.2 LTS, Django REST Framework, monolithe modulaire |
| Administration et portail | React, TypeScript, Vite, Tailwind CSS, shadcn/ui |
| Requêtes et tableaux | TanStack Query et TanStack Table |
| Formulaires | React Hook Form, Zod |
| PWA | Service Worker, Web App Manifest |
| Mobile | Flutter, Material 3 |
| Temps réel | Django Channels, WebSocket |
| Données | PostgreSQL / PostGIS |
| Cache et tâches | Redis, Celery, Celery Beat |
| Médias | Stockage privé, accès signé |
| Notifications | Firebase Cloud Messaging, Web Push |
| Paiements | Paystack, Mobile Money selon disponibilité |
| API | OpenAPI / Swagger, versionnement |
| Infrastructure | Docker, Traefik, CI/CD |

Les trois clients partagent les API sécurisées, le référentiel et les règles métier. Valider les versions des dépendances selon la compatibilité réelle.

## 5. Refonte intégrale de l’administration web React PWA
### 5.1 Principes
Remplacer progressivement Django Templates par React ; exposer les fonctions métier via REST ; conserver Django Admin pour les opérations techniques ; garantir la parité fonctionnelle ; utiliser exclusivement les données réelles ; centraliser le paramétrage mobile et web ; permettre l’installation PWA sur ordinateur, tablette et téléphone.
### 5.2 Design
Interface professionnelle épurée, sidebar rétractable, recherche globale, raccourcis, notifications, sélecteur de périmètre, typographie moderne, palette cohérente ABMCI, responsive et accessibilité.
### 5.3 Arborescence
| Menu | Sous-rubriques |
|---|---|
| Tableau de bord | Vue générale, indicateurs, activités récentes, alertes |
| Organisation | Régions, districts, assemblées, départements, responsables |
| Fidèles | Référentiel, nouveaux membres, familles, transferts, Alliance ID |
| Communauté | Publications, groupes, stories, signalements, modération |
| Pastorale | Prières, rendez-vous, accompagnement, visites, suivi |
| Événements | Calendrier, cultes, conférences, inscriptions, présences et QR |
| Médiathèque | Prédications, directs, podcasts, radio, galeries |
| Formation | Academy, cours, apprenants, évaluations, certificats |
| Solidarité | Demandes d’aide, campagnes, bénévolat, actions sociales |
| Emploi et Business | Offres, entrepreneurs, services, mentorat |
| Finances | Dons, collectes, transactions, rapprochements, rapports |
| Communication | Annonces, campagnes, notifications, modèles |
| Intelligence artificielle | Assistant spirituel, copilote, sources, consommation |
| Rapports | Statistiques, rapports périodiques, exports |
| Paramètres | Utilisateurs, rôles, configuration mobile, fonctionnalités, intégrations, audit, sécurité |

Masquer les modules non autorisés ou non activés.
### 5.4 Tableau de bord
Effectifs, assemblées, utilisateurs actifs, dons, demandes de prière, événements, évolution de l’engagement, participation, demandes d’assistance, signalements, inscriptions et rendez-vous à traiter. Filtres période, région, district, assemblée et département. Aucun chiffre fictif en production.
### 5.5 Exigences communes
| ID | Exigence |
|---|---|
| ADM-01 | Recherche serveur |
| ADM-02 | Filtres simples et avancés |
| ADM-03 | Pagination serveur |
| ADM-04 | Tri des colonnes |
| ADM-05 | Sélection multiple et actions groupées autorisées |
| ADM-06 | Exports Excel, CSV, PDF selon permissions |
| ADM-07 | Historique des modifications |
| ADM-08 | Formulaires validés |
| ADM-09 | Confirmation des actions sensibles |
| ADM-10 | États de chargement, erreurs et données vides |
| ADM-11 | Responsive |
| ADM-12 | Recherche globale autorisée |
| ADM-13 | Préférences d’affichage |
| ADM-14 | Impression des fiches et rapports |
| ADM-15 | Notifications temps réel |
| ADM-16 | Contrôle des permissions côté serveur |
### 5.6 PWA
Manifeste, service worker, icônes, installation, mises à jour, détection de connectivité, Web Push compatible. Hors connexion limité aux fonctions non sensibles ; aucun cache pastoral, financier ou personnel sans protection validée.

## 6. Modernisation Flutter
### 6.1 Conservation de l’application
Publier une mise à jour de l’application actuelle, pas une nouvelle application. Vérifier identifiants stores, signatures, Firebase, SDK, liens profonds et contrats API de la version distribuée.
### 6.2 Design et navigation
Design chaleureux, moderne, inclusif, Material 3. Navigation : Accueil, Découvrir, Publier, Communauté, Profil. Accès rapide Bible, Prières, Direct, Événements, Formation, Solidarité, Dons, Assistant IA. Accueil : méditation du jour, fil communautaire, notifications et messagerie. Skeleton loaders, états vides, erreurs, animations légères.
### 6.3 Exigences
| ID | Fonctionnalité |
|---|---|
| MOB-01 | Session persistante et renouvellement sécurisé |
| MOB-02 | Biométrie facultative |
| MOB-03 | Inscription et découverte |
| MOB-04 | Mode visiteur sans compte |
| MOB-05 | Push premier et arrière-plan |
| MOB-06 | Renouvellement tokens Firebase |
| MOB-07 | Liens profonds |
| MOB-08 | Téléchargement des contenus autorisés |
| MOB-09 | Bible hors connexion |
| MOB-10 | Économie de données |
| MOB-11 | Audio en arrière-plan |
| MOB-12 | Widgets Android et iOS |
| MOB-13 | Partage natif et WhatsApp |
| MOB-14 | Préférences de notification |
| MOB-15 | Signalement et blocage |
| MOB-16 | Suppression de compte |
| MOB-17 | Mises à jour facultatives et obligatoires |
| MOB-18 | Paramétrage distant |
| MOB-19 | Accessibilité, taille du texte |
| MOB-20 | Suivi des crashs et erreurs |

## 7. Les innovations (30 initiales + INN-31 et suivantes)
### 7.1 Réseau social
| ID | Module | Exigences |
|---|---|---|
| INN-01 | Fil d’actualité | Texte, photos, vidéos, audio, réactions, commentaires, partages, favoris, abonnements, pagination |
| INN-02 | Communautés | Groupes publics et privés, jeunesse, femmes, hommes, couples, chorales, étudiants, professionnels, diaspora ; adhésion, responsables, discussions, événements, modération |
| INN-03 | Messagerie | Conversations privées et collectives, pièces jointes, vocaux, accusés de lecture, blocage |
| INN-04 | Stories | Durée 24 h, audience configurable, vues, réactions |
Le fil communautaire constitue le cœur du produit ; faciliter la contribution sous réserve de modération.
### 7.2 Intelligence artificielle
| ID | Module | Exigences |
|---|---|---|
| INN-05 | Assistant spirituel | Chat texte et vocal, recherche biblique, citations, historique, orientation vers un pasteur |
| INN-06 | Prédications intelligentes | Transcription, résumé, chapitrage, versets, recherche sémantique, fiches de méditation |
| INN-07 | Parcours spirituel | Plans de lecture, méditations, rappels, objectifs, suivi privé |
| INN-08 | Traduction | Sous-titres, français, anglais, langues locales selon faisabilité, validation humaine |
Sources bibliques et enseignements approuvés ; identifier les contenus IA ; ne pas présenter les réponses comme des révélations ni remplacer un pasteur.

*Mise en œuvre (lot 09)* : modèle Claude (API Anthropic) ; l'assistant cite le texte exact de la Bible en base et les enseignements publiés, mentionne l'IA, oriente vers un pasteur et vers les urgences ; prédications et traductions publiées seulement après relecture humaine ; copilote limité aux agrégats autorisés par le RBAC ; quotas et journal de consommation sans contenu. Transcription automatique de l'audio et langues locales : selon prestataire et relecture par des locuteurs.
### 7.3 Prière et pastorale
| ID | Module | Exigences |
|---|---|---|
| INN-09 | Mur de prières | Public, privé, anonyme, bouton Je prie pour vous, témoignages d’exaucement |
| INN-10 | Rendez-vous pastoral | Disponibilités, réservation, confirmation, rappel, annulation, entretien physique, téléphone ou vidéo |
| INN-11 | Journal spirituel | Notes privées, méditations, favoris, recherche, export personnel |
| INN-12 | Salons de prière | Audio, programmation, intercession collective, modérateurs, invitations ; **2.0** : salle audio/vidéo intégrée (LiveKit), organisation par tout membre, Live Bible collaborative |
Confidentialité stricte : un rôle technique ne confère pas un accès pastoral.

*Mise en œuvre (lot 06, vague 1)* : rendez-vous pastoral réservé au rôle Pasteur (`pastorale.*`) de l'assemblée — refusé aux rôles administratifs et techniques, consultations tracées, notifications sans contenu ; témoignages d'exaucement.
### 7.4 Église digitale
| ID | Module | Exigences |
|---|---|---|
| INN-13 | Église en ligne | Direct, replay, podcasts, commentaires, références bibliques |
| INN-14 | Événements intelligents | Programmes, intervenants, inscriptions, billetterie, QR sécurisés, présences, attestations |
| INN-15 | Cartographie | Assemblées, horaires, responsables, contacts, itinéraires, recherche géographique |
| INN-16 | Alliance ID | Identifiant unique, carte digitale, QR vérifiable, historique des rattachements |
Prévoir la convergence éventuelle de Conférence d’Abidjan après décision produit.
### 7.5 Solidarité et économie
| ID | Module | Exigences |
|---|---|---|
| INN-17 | Alliance Solidarité | Demandes d’aide, instruction, validation, attribution, suivi ; aide alimentaire, scolaire, familles |
| INN-18 | Alliance Emploi | Offres, stages, candidatures, CV, alertes, insertion |
| INN-19 | Alliance Business | Annuaire professionnel, entreprises, artisans, services, mise en relation |
| INN-20 | Bénévolat | Missions, inscriptions, disponibilités, dons de sang, visites, mobilisation et suivi |
| INN-21 | Financement participatif | Campagnes, objectifs, dons, progression, justificatifs, rapports |
Protéger l’identité des bénéficiaires ; aucun affichage public sans accord.
### 7.6 Formation et jeunesse
| ID | Module | Exigences |
|---|---|---|
| INN-22 | Alliance Academy | Cours, modules, vidéos, PDF, évaluations, progression, certificats |
| INN-23 | Quiz bibliques | Questions quotidiennes, niveaux, challenges, classements facultatifs |
| INN-24 | Alliance Kids | Histoires, chants, jeux éducatifs, vidéos, contrôle parental |
| INN-25 | Mentorat | Mentors, accompagnement, discipulat, préparation au baptême |
Exclure les messages privés non supervisés dans l’espace enfants.
### 7.7 Ouverture aux non-fidèles
| ID | Module | Exigences |
|---|---|---|
| INN-26 | Découverte | Accès public, présentation de la foi, questions, enseignements, assemblées |
| INN-27 | Invitation digitale | Cartes personnalisées, partage externe, liens publics, invitations |
| INN-28 | Radio et médiathèque | Radio chrétienne, gospel autorisé, Bible audio, podcasts, playlists, téléchargement autorisé |
| INN-31 | Connais ton Église | Présentation officielle de l'ABMCI accessible sans compte (visiteurs, non-fidèles, fidèles) : histoire, identité, vision, objectifs, doctrine complète à références bibliques cliquables, dirigeants (biographies et photos officielles), organisation, ministères, assemblées, rendez-vous, ABMCI TV, évangélisation, librairie, contacts, nous rejoindre ; recherche, partage, lecture hors ligne ; CMS éditorial avec validation avant publication |
| INN-32 | Bible 2.0 multiversion | Éditions françaises (LSG, Darby, David Martin, Ostervald, Semeur, Segond 21, NBS, BFC, PDV, NEG) et anglaises (KJV, NKJV, NIV, ESV, ASV, WEB, Darby, NLT) : éditions libres de droits vérifiées intégrées, autres sous licence uniquement ; lecture, comparaison et lecture parallèle, recherche texte et voix, hors ligne, audio, surlignages, notes privées, favoris, historique, plans, références croisées, partage illustré, assistant ; synchronisation ; administration des éditions, licences, imports, intégrité et publication |
### 7.8 Pilotage intelligent
| ID | Module | Exigences |
|---|---|---|
| INN-29 | Observatoire | Statistiques nationales, régionales, locales, effectifs, engagement, rapports |
| INN-30 | Copilote administratif IA | Interrogation des données autorisées, rapports, synthèses, communications |
Le copilote respecte strictement les permissions et périmètres.

*Mise en œuvre INN-31 (« Connais ton Église », 28/11/2026)* : app `connais_eglise` — rubriques, articles, dirigeants, ministères, médias ; ordre ; flux brouillon → soumission → validation par une autre personne (`communication.manage`) → publication d'une **version figée** (seule exposée), archivage, historique et audit ; texte enrichi restreint analysé côté serveur en blocs JSON (aucun HTML rendu, liens en liste blanche des sites officiels, nettoyage des scripts et publicités injectées), références bibliques détectées et cliquables. API publique `/api/v2/eglise/` (ETag, recherche) limitée aux versions publiées ; import initial idempotent des contenus officiels d'abmci.com avec URL source (fichier local versionné, aucun aspirateur continu, rien de publié sans validation). Réutilise les modules assemblées, agenda, médiathèque, rendez-vous pastoral, dons et inscription ; console (éditeur riche, aperçu, réorganisation, validation), portail `/portail/eglise`, application (Découvrir, raccourci d'accueil, accès sans compte, hors ligne). Flag `connais_eglise`.

*Mise en œuvre INN-32 (Bible 2.0, 28/11/2026)* : app `bible` — référentiel des éditions (langue, licence : domaine public / licence accordée / licence requise, publication, téléchargement), import idempotent USFM / USX / JSON / SQLite / VPL (tâche Celery, fichiers en stockage privé), contrôle d'intégrité par rapport à la versification de référence avec **correspondance des versets** (titres de psaumes, renumérotations, versets déplacés), index plein texte PostgreSQL sans accents et racinisé (apostrophes typographiques normalisées ; texte littéral puis expression exacte classés en premier). API publique `/api/v2/bible/` (éditions, livres, chapitre, comparaison alignée, recherche, références croisées OpenBible.info CC BY, téléchargement SQLite) ; données personnelles `/api/v2/bible/moi/` synchronisées de façon idempotente (le plus récent gagne). Les API historiques (`/api/versions/`, `/api/verses/`) n'exposent que l'édition marquée (LSG) pour ne pas alourdir la synchronisation de l'application publiée. **Aucun texte sous licence importé** : NIV, ESV, NKJV, NLT, Segond 21, NBS, Semeur, BFC, PDV, NEG restent au catalogue (« licence requise ») ; David Martin sans source libre vérifiée ; dictionnaire biblique non livré faute de source sous licence. Console (éditions, imports, intégrité, publication, versets du jour, statistiques agrégées sans aucune note privée), portail (lecture, comparaison, recherche, actions membre), application (lecteur clair / sombre, éditions hors ligne, audio TTS à vitesse retenue, recherche vocale, partage en image).

*Mise en œuvre INN-32 — guide et plans de lecture (28/11/2026)* : extension additive du parcours INN-07 (`spiritualite`, migration 0003), sans duplication. **Catalogue officiel de 18 plans réels et complets** construit sur la structure de la Bible (aucune journée vide, chaque chapitre une seule fois pour les plans de Bible complète) : Bible en 365 et en 90 jours (portions équilibrées en versets), Bible chronologique (ordre approximatif des événements), Nouveau Testament en 260 jours, Psaumes en 30 jours, Proverbes en 31 jours, Évangile de Jean (« Découvrir Jésus-Christ »), et 11 plans thématiques à passages vérifiés (nouveaux convertis, prière, jeûne, foi, Saint-Esprit, famille, pardon, baptême, leadership, évangélisation, finances) ; import idempotent (`importer_plans_lecture`, aussi depuis la console), non publié, progressions protégées. Chaque journée : passages, intitulé, méditation, prière, question, application — **ces enseignements ne sont exposés qu'après validation pastorale** (`pastorale.manage` sur la portée du plan, valideur ≠ auteur ; toute modification les retire jusqu'à revalidation ; file « Validation des plans de lecture » dans Pastorale). Publication programmée, ciblage (assemblée, public), campagnes nationales (date commune), statistiques agrégées sans aucune donnée individuelle. Membres : édition choisie, rappel quotidien (Celery existant), calendrier, rattrapage (lecture individuelle), notes privées par journée, lecture du jour, lecture collective (groupes, invitation par e-mail sans énumération des comptes, code, discussions avec filtre anti-spam, modération par l'animateur, limitation de débit, progression agrégée). Application : onglets Bible | Plans | Mes lectures, hors ligne (cache, file des journées lues), écoute, assistant, widget Android « Lecture du jour ». **Non livré** : widget iOS (extension WidgetKit + App Group à créer dans Xcode avec les identifiants de l'App Store) ; méditations et prières des plans du catalogue (à rédiger par l'équipe puis à valider pastoralement : aucun texte pastoral n'a été inventé).

*Mise en œuvre INN-12 — Salon de prière 2.0 et Live Bible (28/11/2026)* : extension additive de `spiritualite` (migration 0004 ; les salons à lien externe et le format de la liste restent inchangés pour l'application publiée, qui reçoit un lien vers la page web pour une salle intégrée). Salles **LiveKit** auto-hébergées (SFU WebRTC, TURN intégré) : Django délivre des **jetons d'accès temporaires** (10 min, signés avec le secret de l'API, identité `u<id>`, droits selon le rôle : micro si parole libre ou donnée, caméra si autorisée et jamais pour un mineur, partage d'écran pour les animateurs), pilote la modération via l'API RoomService (couper micro/caméra **sans jamais les réactiver**, donner/retirer la parole que le participant active lui-même, retirer, exclure, co-organisateur, terminer) et vérifie les **webhooks signés** (idempotents : démarrage, présence, fin ; une salle vidée pendant le créneau reste rejoignable). Tout membre organise (immédiat, programmé, récurrent ; public, assemblée, groupe, privé), invite sans révéler les comptes existants, modifie (participants prévenus, rappels réinitialisés) ou annule ; rappels **J-1, H-1, 15 min, 5 min et début** (Celery chaque minute, idempotents) ; annonce de publication réservée à la console ; protection des mineurs ; anti-spam ; limitation de débit (création, invitations, jetons, modération) ; **aucun enregistrement**. **Live Bible** (Django Channels + Redis) : état versionné par salon, références converties dans toutes les éditions publiées (numérotations différentes), pilotage par le seul lecteur vérifié côté serveur, « confier la lecture » avec acceptation, reprise par l'organisateur, retour automatique à la déconnexion, propositions des participants, préparation, carnet de séance, projection en lecture seule par lien signé de 6 h, cloisonnement par salon, limitation de débit, exclusion immédiate, journal des délégations. Console : supervision (salle intégrée, annonce, en direct, connectés, fin de séance, journal, statistiques agrégées) ; portail et application : organisation, salle, Live Bible. Infrastructure préparée sans déploiement (`deploy/livekit/`) ; test de charge du serveur média à exécuter sur l'infrastructure cible.

*Mise en œuvre (lot 08)* : Academy sur le catalogue `formation` existant (cours en ligne, évaluations, certificats vérifiables, espace formateur) ; quiz bibliques à banque validée (`formation.manage`) ; Kids sans interaction entre utilisateurs, profils enfants dans le compte parent, code et contrôle parental ; mentorat validé par la pastorale, rencontres sur les rendez-vous pastoraux. Contenus bibliques et pédagogiques importés « à valider » ; flags `academy`, `quiz`, `kids`, `mentorat`.

*Mise en œuvre (lot 07, vague 2)* : Alliance Emploi (offres modérées par `emploi_business.manage`, CV PDF en stockage privé `PRIVATE_MEDIA_ROOT` accessible au seul candidat et au recruteur, candidatures, alertes), Alliance Business (fiches vérifiées, mise en relation, activités sur le référentiel commun `fidele.Competence`) et billetterie INN-14 (Paystack existant : webhook signé, vérification serveur, idempotence ; quotas sous verrou, réservation de 15 min, QR signés anti-double scan, remboursements et rapprochement). Ouverts aux non-fidèles ; flags `emploi`, `business`, `billetterie`.

## 8. Alliance ID
Compte unique indépendamment du statut religieux. Nomenclature proposée : ALC-000012845, identifiant permanent et indépendant de l’assemblée. Demande de rattachement validée par les responsables sans recréer le compte ; gestion des doublons, rapprochements, transferts, familles, statuts et historique. Carte digitale avec identité, statut, assemblée et QR signé, révocable, sans données personnelles directement encodées.

## 9. Rôles et permissions
| Profil | Périmètre |
|---|---|
| Visiteur | Contenus publics |
| Inscrit non-fidèle | Services communautaires ouverts |
| Fidèle | Services et espace membre |
| Responsable de groupe | Groupes affectés |
| Modérateur | Contenus et signalements autorisés |
| Pasteur | Accompagnement autorisé |
| Secrétaire | Administration de son assemblée |
| Trésorier | Opérations financières autorisées |
| Administrateur local | Assemblée affectée |
| Administrateur régional | Assemblées de sa région |
| Administrateur national | Supervision nationale autorisée |
| Super administrateur | Configuration technique |
RBAC module + action + périmètre ; contrôles backend sur recherches, exports, statistiques, médias, WebSockets et IA. Dépasser le simple is_staff.

## 10. Portail communautaire React PWA
Accueil institutionnel, espace communautaire, Bible, prières, prédications, événements, formations, dons, solidarité, découverte des assemblées. Liens publics partageables sans installation. SEO par pré-rendu ou rendu serveur si nécessaire ; aucune indexation des pages privées.

*Mise en œuvre (lot 05, vague 1)* : PWA `portail-web/` servie sous `/portail/` ; métadonnées, données structurées et pré-rendu injectés par Django ; publication explicite des événements ; pages éditoriales gérées par la Communication nationale ; invitations personnelles ; ouverture contrôlée par le flag `portail`. Prières, dons, messagerie et solidarité dans l'espace membre : vague 2.

## 11. Communication et notifications
Push mobile, Web Push, in-app, e-mail, SMS et WhatsApp officiel selon disponibilité. Campagnes immédiates ou programmées, ciblage autorisé par assemblée/groupe, prévisualisation, statistiques, consentements, désabonnements, échecs, nouvelles tentatives et déduplication.

## 12. Finances et dons
Dîmes, offrandes, dons, contributions, collectes, campagnes. Paystack et moyens compatibles ; signatures webhook, vérification serveur, idempotence, reçus numériques, historique personnel, rapprochement, rapports par périmètre, audit et séparation des permissions. Aucun classement public des donateurs par défaut.

## 13. Sécurité et protection des données
Réutiliser P0/P1 après validation dans l’environnement réel. Les 44 tests rapportés ont tourné sous Django 5.1.3 alors que Docker utilise Django 4.2 : vérifier cette divergence avant livraison. Rotation des secrets exposés, fermeture Adminer public, DEBUG=False, contrôle des migrations et sauvegardes prioritaires.
| Domaine | Exigence |
|---|---|
| Authentification | JWT, expiration, révocation, MFA administration |
| Autorisations | RBAC et cloisonnement organisationnel |
| Secrets | Environnement et rotation |
| Données sensibles | Chiffrement adapté, accès restreint |
| API | Validation, limitation de débit, protection abus |
| Médias | Stockage privé, URLs temporaires |
| Paiements | Signatures, vérifications, idempotence |
| Traçabilité | Journal d’audit |
| Sauvegardes | Automatiques, chiffrées, externalisées, restauration testée |
| Confidentialité | Consentement, export, suppression de compte |
| Mineurs | Contrôle parental et protections |
| Modération | Signalements, blocages, sanctions, recours |
| Conformité | Validation juridique ivoirienne |
Protection renforcée des données religieuses, familiales, pastorales et sociales. Annuaire des membres non public par défaut.

## 14. Paramétrage centralisé
Feature flags administrables : réseau social, prières, messagerie, stories, directs, Academy, Business, Emploi, Solidarité, IA, Kids, financement participatif. Activation globale, par assemblée, profil, version mobile ou groupe pilote. Les flags sont contrôlés côté serveur et ne remplacent pas les permissions.

## 15. Migration sans interruption
1. Sécuriser l’existant : P0/P1, sauvegardes, secrets, migrations.
2. Stabiliser les API et maintenir les contrats Flutter distribués.
3. Déployer React en staging en parallèle de l’ancienne administration.
4. Migrer les modules et comparer les données et parcours.
5. Moderniser Flutter et tester la mise à jour depuis la version distribuée.
6. Déployer progressivement : pilote, suivi des erreurs, flags.
7. Retirer les anciennes interfaces après parité et stabilité validées.
Stratégie expand and contract : ajouts compatibles, migration des données, coexistence, retrait seulement après disparition des usages anciens.

## 16. Performance et qualité
Objectifs proposés, à valider selon charge et budget :
| Indicateur | Cible |
|---|---|
| Disponibilité mensuelle | 99,9 % |
| API courante P95 | < 500 ms sous charge nominale |
| LCP web | < 2,5 s en conditions de référence |
| Sessions mobiles sans crash | ≥ 99,5 % |
| Accessibilité | WCAG 2.2 AA |
| RPO | 1 heure |
| RTO | 4 heures |
| Parcours critiques | 100 % des scénarios définis |
| Vulnérabilités critiques connues | 0 avant mise en production |
Mesurer sur appareils et connexions représentatifs de la Côte d’Ivoire.

## 17. Recette
| Scénario | Résultat attendu |
|---|---|
| Mise à jour mobile | Comptes et données conservés |
| Ancien mobile | API compatibles hors exceptions de sécurité |
| Connexion | Authentification et renouvellement fonctionnels |
| Publication | Création et modération opérationnelles |
| Prière privée | Aucun accès non autorisé |
| Transfert de fidèle | Historique conservé |
| Cloisonnement | Aucune fuite inter-assemblées |
| Paiement | Aucun doublon |
| QR événement | Vérification et prévention des doublons |
| Notifications | Réception premier et arrière-plan |
| PWA | Installation et mise à jour fonctionnelles |
| Hors connexion | Confidentialité respectée |
| Suppression de compte | Parcours fonctionnel et traçable |
| Restauration | Sauvegarde restaurable |
| Rollback | Retour compatible testé |
Tests unitaires, intégration, Playwright E2E web et tests Flutter sur appareils/émulateurs Android et iOS.

## 18. Roadmap par lots
| Lot | Périmètre | Priorité | Estimation indicative |
|---|---|---|---|
| 00 | Sécurité, continuité, staging, compatibilité API | P0 | 2 semaines |
| 01 | Fondations React PWA, design, auth, RBAC, navigation | P0 | 3 semaines |
| 02 | Migration administration : fidèles, assemblées, événements, formations, Eden, prières, rapports | P0 | 5 semaines |
| 03 | Flutter : design, navigation, sessions, push, parcours existants | P0 | 4 semaines |
| 04 | Alliance ID, réseau social, groupes, messagerie, stories | P1 | 5 semaines |
| 05 | Portail communautaire web | P1 | 3 semaines |
| 06 | Spiritualité, pastorale, Bible, directs, événements, médiathèque | P1 | 4 semaines |
| 07 | Solidarité, emploi, business, bénévolat, financement | P2 | 4 semaines |
| 08 | Academy, Kids, quiz, mentorat | P2 | 3 semaines |
| 09 | IA spirituelle, prédications, traduction, copilote | P2 | 4 semaines |
| 10 | Recette, sécurité, stores, supervision, publication | P0 | 2 semaines |
Estimations non contractuelles, à recalibrer après inspection ; parallélisation possible. Chaque lot doit être testé avant activation.

### Précisions du lot 10 (finalisation)
- **Expérience mobile 2.0** : navigation Accueil | Découvrir | Publier (+) | Communauté | Profil ; accueil en réseau
  social communautaire (stories, publication rapide, méditation du jour, fil, vidéos, événements) ; Découvrir regroupe
  les innovations par univers avec recherche ; design system Material 3 clair/sombre aux couleurs ABMCI.
- **IA exploitable** : fournisseur et modèle par fonction configurables (aucun modèle figé dans le code), activation
  par fonction, quotas, plafond de dépense mensuel bloquant, numéros d'urgence administrables, aucun repli vers un
  autre modèle, références bibliques vérifiées, transcription audio auto-hébergée, saisie vocale native.
- **Mise en production conditionnée** à une décision GO/NO-GO documentée (`docs/GO_NO_GO_PRODUCTION.md`) après
  recette sur un staging isolé à données anonymisées (`docs/DEPLOIEMENT_V2.md`).

## 19. Livrables
Backend modernisé, API OpenAPI, migrations, administration React PWA, portail communautaire React PWA, mise à jour Flutter Android/iOS, design system, documentation architecture/installation/exploitation, tests, Docker et CI/CD, rollback, rapport de sécurité, sauvegardes et restauration, monitoring, guides administrateur et utilisateur.

## 20. Prompt maître Claude — quota limité
Tu es architecte logiciel et lead développeur Alliance Connect ABMCI 2.0. Référence : ce cahier des charges et audit P0/P1 existant.

Objectifs : refonte intégrale administration Django Templates vers React TypeScript PWA ; modernisation Flutter existant ; portail communautaire React PWA ; intégration progressive des 30 innovations.

Contraintes : mobile et backend en production ; préserver comptes, données, identifiants stores, signatures, Firebase et compatibilité API. Réutiliser P0/P1, aucun audit global. Django REST, PostgreSQL, React/Vite/TypeScript/Tailwind, Flutter. RBAC rôle/action/assemblée. Aucun écran fictif ni donnée codée en dur. Migration progressive, flags, staging, rollback. Aucun déploiement production sans validation.

Quota : aucun sous-agent ni analyse répétée ; lire uniquement les fichiers utiles au lot courant ; implémenter directement et tester. Maintenir docs/CAHIER_DES_CHARGES_V2.md, docs/ROADMAP.md, docs/ETAT_DU_PROJET.md et matrice des 30 innovations (existant, partiel, à développer, testé). Réponses intermédiaires minimales.

Commencer lots 00 et 01 : vérifier branches, P0/P1 et contrats mobiles ; préparer coexistence ancien web/React ; initialiser React PWA ; design system, layout, sidebar, authentification, permissions, dashboard connecté ; tester et documenter. Ne pas modifier le métier hors périmètre ni toucher à la production. Bilan final maximum 15 lignes : fichiers, fonctionnalités, tests, blocages, prochain lot.

## 21. Points à valider
Lot 10 : identifiant de bundle iOS réel (actuellement valeur par défaut), clé IA de test et plafond, projet Firebase de test, serveur et domaine de staging, service de transcription (Whisper auto-hébergé ou non), numéros d'urgence à confirmer par l'administration.

Contrat de traitement des données avec le prestataire d'IA et budget mensuel ; relecture théologique des questions de quiz et des modèles de parcours, production des contenus Kids, rôle « pastorale nationale », avis juridique sur les comptes enfants ; volume persistant non public pour les CV (`PRIVATE_MEDIA_ROOT`) et politique de remboursement des billets (délais, frais Paystack) avant ouverture de la billetterie payante ; Portail public React PWA ; nomenclature Alliance ID ; convergence Conférence d’Abidjan ; prestataires IA, SMS, WhatsApp, stockage ; structure organisationnelle ; identité graphique ; objectifs de performance, délais et budgets. Le code et les configurations stores n’ont pas été inspectés directement lors de cette rédaction. Les exigences reposent sur les rapports transmis et la vision produit proposée.

Priorité : administration React PWA comme centre de pilotage, tout en maintenant l’application Flutter en production. Les illustrations interactives de la conversation sont transposées ici en spécifications textuelles ; elles ne constituent pas des maquettes validées.
