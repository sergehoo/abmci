export type NavItem = { label: string; kind: "spa" | "legacy" | "admin"; href: string };
export type NavModule = { code: string; label: string; icon: string; items: NavItem[] };
export type Assemblee = { id: number; name: string };

export type Session = {
  user: { id: number; name: string; email: string; initials: string; is_superuser: boolean };
  legacy_access: boolean;
  /** « module.action » → « all » (toutes les assemblées) ou liste d'identifiants d'assemblées */
  permissions: Record<string, "all" | number[]>;
  national: boolean;
  eglises: Assemblee[];
  flags: Record<string, boolean>;
  navigation: NavModule[];
  legacy_backoffice_url: string;
};

export type Kpi = {
  code: string;
  label: string;
  value: number;
  unit?: string;
  previous?: number;
  hint?: string;
  href?: string | null;
};

export type Courbe = { code: string; label: string; values: number[] };

export type Alerte = { level: "critical" | "warning"; message: string; href?: string | null };

export type Activite = {
  type: string;
  label: string;
  detail: string;
  context?: string | null;
  date: string;
  href?: string | null;
};

export type DashboardData = {
  filters: {
    periode: number;
    periodes: number[];
    eglise: number | null;
    departement: number | null;
    eglises: Assemblee[];
    departements: Assemblee[];
  };
  kpis: Kpi[];
  series: { mois: string[]; courbes: Courbe[] };
  alerts: Alerte[];
  activities: Activite[];
};

// ---- Lot 02 ----------------------------------------------------------------------------------------
export type Ref = { id: number; name: string };

export type FideleLigne = {
  id: number;
  nom: string;
  email: string;
  phone: string | null;
  sexe: string | null;
  eglise: Ref | null;
  departement: Ref | null;
  fonction: Ref | null;
  statut: string;
  date_entree: string | null;
  created_at: string;
  photo: string | null;
  supprime: boolean;
};

export type FideleFiche = FideleLigne & {
  first_name: string;
  last_name: string;
  qlook_id: string;
  birthdate: string | null;
  age: number | null;
  situation_matrimoniale: string | null;
  signe: string | null;
  nbr_enfants: number | null;
  contry: string | null;
  nationalite: string | null;
  eglise_origine: string | null;
  date_bapteme: string | null;
  type_bapteme: string | null;
  lieu_bapteme: string | null;
  profession: string | null;
  entreprise: string | null;
  type_membre: Ref | null;
  membre: number | null;
  conjoint: Ref | null;
  pere: Ref | null;
  mere: Ref | null;
  roles: string[];
  transferts: { date: string; de: Ref | null; vers: Ref | null; motif: string; par: string | null }[];
  droits: { update: boolean; delete: boolean; transfer: boolean };
  derniere_connexion: string | null;
  alliance_id: { numero: string; statut: string; version: number };
};

export type Referentiels = {
  eglises_perimetre: Ref[];
  eglises: Ref[];
  departements: Ref[];
  fonctions: Ref[];
  types_membre: Ref[];
  sexes: { id: string; name: string }[];
  situations: { id: string; name: string }[];
  baptemes: { id: string; name: string }[];
  statuts: { id: string; name: string }[];
  membres: { id: number; name: string }[];
};

export type HistoriqueEntree = {
  date: string;
  type: string;
  par: string | null;
  changements: { champ: string; avant: string | null; apres: string | null }[];
};

export type AssembleeLigne = {
  id: number;
  name: string;
  ville: string | null;
  pasteur: string | null;
  latitude: number | null;
  longitude: number | null;
  fideles: number;
  verse_date: string | null;
  droits: { update: boolean };
};

export type Role = {
  id: number;
  code: string;
  name: string;
  description: string;
  portee: "national" | "assemblee";
  permissions: string[];
  is_active: boolean;
  attributions: number;
};

export type Attribution = {
  id: number;
  user: number;
  role: number;
  eglise: number | null;
  is_active: boolean;
  created_at: string;
  utilisateur: { id: number; name: string; email: string };
  role_nom: string;
  eglise_nom: string;
  cree_par: string | null;
};

export type Flag = {
  id: number;
  code: string;
  label: string;
  description: string;
  enabled: boolean;
  eglises: number[];
  updated_at: string;
};

export type JournalEntree = { date: string; objet: string; action: string; detail: string; par: string | null };

// ---- Lot 02, vague 2 --------------------------------------------------------------------------------
export type EvenementLigne = {
  id: number;
  code: string;
  titre: string;
  lieu: string;
  eglise: Ref | null;
  type: Ref | null;
  date_debut: string;
  date_fin: string;
  is_recurrent: boolean;
  serie: boolean;
  public: boolean;
  participants: number | null;
  presents: number | null;
};

export type EvenementDetail = EvenementLigne & {
  description: string;
  recurrence_rule: string | null;
  end_recurrence: string | null;
  parent: number | null;
  occurrences: number | null;
  qr_code: string | null;
  banner: string | null;
  droits: { update: boolean; delete: boolean };
};

export type Participant = {
  id: number;
  fidele: Ref;
  eglise: Ref | null;
  present: boolean;
  date: string;
  commentaire: string | null;
};

export type FormationLigne = {
  id: number;
  slug: string;
  nom: string;
  theme: string;
  theme_label: string;
  description: string;
  duree_mois: number;
  format: string;
  actif: boolean;
  sessions: number;
  inscrits: number;
};

export type DroitsFormation = { catalogue: boolean; creer: boolean; inscrire: boolean };

export type SessionLigne = {
  id: number;
  nom: string;
  date_debut: string;
  date_fin: string | null;
  lieu: string;
  capacite_max: number;
  statut: string;
  statut_label: string;
  notes: string;
  places_restantes: number;
  progression: number;
  inscrits: number | null;
  formateur: string | null;
};

export type InscriptionLigne = {
  id: number;
  fidele: Ref;
  eglise: string | null;
  statut: string;
  statut_label: string;
  note_finale: number | null;
  taux_presence: number;
  date_inscription: string;
  modifiable: boolean;
};

export type PriereLigne = {
  id: number;
  titre: string;
  type: string;
  categorie: string | null;
  anonyme: boolean;
  auteur: string | null;
  eglise: string | null;
  date: string;
  commentaires: number | null;
  soutiens: number | null;
  audio: boolean;
  masque: boolean;
  masque_motif: string;
  masque_par: string | null;
  exaucee: boolean;
};

export type PriereDetail = PriereLigne & {
  contenu: string;
  temoignage: string;
  fil: { id: number; auteur: string | null; contenu: string; date: string; masque: boolean; masque_motif: string }[];
  droits: { moderer: boolean };
};

export type FiancaillesLigne = {
  id: number;
  homme: { id: number; name: string; eglise: string | null };
  femme: { id: number; name: string; eglise: string | null };
  date_demande: string;
  date_ceremonie: string;
  lieu_ceremonie: string;
  conseiller: string | null;
  sessions_conseil: number;
  sessions_terminees: number;
  statut: string;
  modifiable: boolean;
};

export type Rapport = {
  debut: string;
  fin: string;
  colonnes: { code: string; label: string }[];
  lignes: ({ eglise: Ref } & Record<string, number | null | Ref>)[];
  totaux: Record<string, number>;
};

// ---- Lot 04 ----------------------------------------------------------------------------------------
export type Rattachement = {
  id: number;
  eglise: Ref;
  message: string;
  statut: "en_attente" | "acceptee" | "refusee" | "annulee";
  statut_label: string;
  created_at: string;
  traite_le: string | null;
  motif_refus: string;
  demandeur: { id: number; name: string; email: string; fidele: number | null; eglise_actuelle: string | null };
  traite_par: string | null;
  decidable: boolean;
};

export type VerificationCarte = {
  valide: boolean;
  motif: string | null;
  numero?: string;
  statut?: string;
  nom?: string;
  photo?: string | null;
  eglise?: Ref | null;
  statut_membre?: string | null;
  membre_depuis?: string | null;
};

export type SignalementLigne = {
  id: number;
  motif: string;
  details: string;
  statut: string;
  statut_label: string;
  created_at: string;
  signale_par: string | null;
  cible: { type: "publication" | "commentaire" | "utilisateur" | "story" | "message"; id: number; auteur: string | null; texte: string; masque: boolean };
  decision: string;
  traite_par: string | null;
  decidable: boolean;
};

export type PublicationModeration = {
  id: number;
  auteur: string | null;
  texte: string;
  images: number;
  groupe: string | null;
  eglise: string | null;
  visibilite: string;
  created_at: string;
  commentaires: number;
  signalements: number;
  masque: boolean;
  masque_motif: string;
  masque_par: string | null;
  moderable: boolean;
};

export type GroupeLigne = {
  id: number;
  nom: string;
  description: string;
  categorie: string;
  categorie_label: string;
  visibilite: "public" | "prive";
  eglise: Ref | null;
  actif: boolean;
  membres: number | null;
  en_attente: number | null;
};

export type FicheDoublon = {
  fidele: number;
  user: number;
  nom: string;
  email: string;
  telephone: string | null;
  naissance: string | null;
  eglise: string | null;
  inscrit_le: string;
  derniere_connexion: string | null;
  numero: string;
};
export type CandidatDoublon = { a: FicheDoublon; b: FicheDoublon; score: number; raisons: string[] };
export type DecisionDoublon = { id: number; decision: string; decision_label: string; a: string; b: string; principal: string | null; par: string | null; le: string; note: string };

// ---- Lot 05 : portail public --------------------------------------------------------------------------
export type PagePortail = {
  id: number;
  slug: string;
  titre: string;
  resume: string;
  contenu: string;
  publiee: boolean;
  ordre: number;
  updated_at: string;
};
export type PagesPortail = {
  pages: PagePortail[];
  portail_ouvert: boolean;
  droits: { create: boolean; update: boolean; delete: boolean };
};
export type ParametresPortail = {
  youtube_chaine: string;
  lien_youtube: string;
  lien_facebook: string;
  email_contact: string;
  telephone_contact: string;
  adresse: string;
  updated_at: string;
  modifiable: boolean;
};

// ---- Lot 06 : rendez-vous pastoral et médiathèque -----------------------------------------------------
export type ModeEntretien = "sur_place" | "telephone" | "visio";
export type Creneau = {
  id: number;
  debut: string;
  fin: string;
  quand: string;
  modes: ModeEntretien[];
  lieu: string;
  actif: boolean;
  pasteur: { id: number; nom: string };
  eglise: Ref;
  reserve_par: string | null;
};
export type RendezVousLigne = {
  id: number;
  statut: "demande" | "confirme" | "refuse" | "annule" | "honore" | "absent";
  statut_label: string;
  motif_label: string;
  mode: ModeEntretien;
  mode_label: string;
  debut: string | null;
  quand: string;
  demandeur: string;
  pasteur: string | null;
  eglise: Ref;
  created_at: string;
};
export type RendezVousDetail = Omit<RendezVousLigne, "eglise"> & {
  motif: string;
  message: string;
  telephone: string;
  lien_visio: string;
  lieu: string;
  note_pasteur: string;
  fin: string | null;
  eglise: { id: number; nom: string };
  droits: { update: boolean };
};
export type MediaLigne = {
  id: number;
  slug: string;
  type: "video" | "audio" | "document";
  type_label: string;
  titre: string;
  orateur: string;
  date: string | null;
  serie: { id: number; titre: string } | null;
  eglise: Ref | null;
  publie: boolean;
  youtube_id: string;
  references: string;
  fichier: string | null;
  telechargeable: boolean;
  updated_at: string;
  description?: string;
  droits: { update: boolean; delete: boolean };
};
export type MediasPage = {
  count: number;
  page: number;
  pages: number;
  page_size: number;
  results: MediaLigne[];
  series: { id: number; titre: string }[];
  droits: { national: boolean; create: boolean };
};

// ---- Lot 06, vague 2 ----------------------------------------------------------------------------------
export type ProgrammeItem = { id: number; debut: string; fin: string | null; titre: string; intervenant: string; fonction: string; description: string; lieu: string };
export type JourPlan = {
  numero: number;
  titre: string;
  libelle: string;
  lectures: { livre: string; code?: string; debut: number; fin: number; verset_debut?: number; verset_fin?: number }[];
  meditation: string;
  priere: string;
  question: string;
  application: string;
};
export type StatutPastoral = "aucun" | "brouillon" | "en_validation" | "valide";
export type PlanLecture = {
  id: number;
  slug: string;
  titre: string;
  description: string;
  version: string;
  publie: boolean;
  eglise: Ref | null;
  jours: number | null;
  inscrits: number | null;
  categorie: string;
  theme: string;
  public: string;
  modele: string | null;
  publication_le: string | null;
  campagne: boolean;
  campagne_debut: string | null;
  statut_pastoral: StatutPastoral;
  statut_pastoral_label: string;
  soumis_par: string | null;
  valide_par: string | null;
  valide_le: string | null;
  droits: { update: boolean; delete: boolean; valider: boolean };
  programme?: JourPlan[];
};
export type SalonPriere = {
  id: number;
  serie: string;
  titre: string;
  sujets: string;
  debut: string;
  duree_minutes: number;
  lien_audio: string;
  visibilite: "tous" | "assemblee" | "groupe" | "prive";
  eglise: Ref | null;
  annule: boolean;
  moderateurs: { id: number; nom: string }[];
  inscrits: number | null;
  mode?: "externe" | "integre";
  statut?: "programme" | "en_direct" | "termine";
  annonce?: boolean;
  video?: boolean;
  capacite?: number;
  organisateur?: string | null;
  connectes?: number | null;
  droits: { update: boolean; delete: boolean };
  acces?: { rejoindre: boolean; animateur: boolean; url: string | null };
};
export type StatsSalons = { salons: number; integres: number; en_direct: number; annules: number; participants_uniques: number; presence_moyenne_minutes: number; heures_de_priere: number; salle_integree_configuree: boolean };

// ---- Lot 07 -------------------------------------------------------------------------------------------
export type DemandeAideLigne = {
  id: number;
  numero: string;
  beneficiaire: { id: number; nom: string };
  type: string;
  type_label: string;
  statut: "deposee" | "instruction" | "validee" | "refusee" | "attribuee" | "cloturee";
  statut_label: string;
  urgence: boolean;
  eglise: Ref;
  instructeur: string | null;
  created_at: string;
};
export type DemandeAideDetail = DemandeAideLigne & {
  situation: string;
  personnes_foyer: number | null;
  montant_demande: number | null;
  avis: string;
  aide_accordee: string;
  montant_accorde: number | null;
  message: string;
  consentement_temoignage: boolean;
  decide_par: string | null;
  decide_le: string | null;
  total_remis: number;
  telephone: string;
  etapes: { texte: string; auteur: string | null; date: string; visible: boolean }[];
  attributions: { id: number; date: string; nature: string; montant: number | null; notes: string; remis_par: string | null }[];
  droits: { update: boolean; manage: boolean };
};
export type StatsSolidarite = {
  par_statut: Record<string, number>;
  par_type: { type: string; n: number }[];
  montant_accorde: number;
  montant_remis: number;
  remises: number;
  foyers_aides: number;
};
export type CampagneConsole = {
  id: number;
  slug: string;
  titre: string;
  resume: string;
  objectif: number;
  devise: string;
  debut: string;
  fin: string | null;
  publiee: boolean;
  cloturee: boolean;
  eglise: Ref | null;
  collecte: number;
  dons: number;
  image: string | null;
  droits: { update: boolean; delete: boolean; export: boolean };
  description?: string;
  justificatifs?: { id: number; titre: string; texte: string; montant_utilise: number | null; fichier: string | null; date: string }[];
  par_mois?: { mois: string | null; total: number; dons: number }[];
  en_attente?: number;
};
export type MissionConsole = {
  id: number;
  titre: string;
  type: string;
  type_label: string;
  description: string;
  competences: string;
  lieu: string;
  debut: string;
  fin: string;
  places: number;
  engages: number;
  publiee: boolean;
  annulee: boolean;
  responsable: string | null;
  eglise: Ref | null;
  derniere_mobilisation: string | null;
  droits: { update: boolean; delete: boolean };
  benevoles?: { id: number; nom: string; statut: string; statut_label: string; message: string; telephone: string; inscrit_le: string }[];
};

export type ParticipantSupervise = { nom: string; role: string; micro: "ouvert" | "coupe" | null; main_levee: boolean; qualite: string | null; depuis: number | null };
export type SalonSupervise = SalonPriere & {
  demarre_le: string | null;
  fin: string;
  duree_secondes: number;
  participants: ParticipantSupervise[];
  participants_masques: boolean;
  temps_reel: boolean;
  micros_ouverts: number;
  mains_levees: number;
  qualite: string | null;
  incidents: { type: string; acteur: string | null; cible: string | null; date: string }[];
};
