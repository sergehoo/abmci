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
};

export type PriereDetail = PriereLigne & {
  contenu: string;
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
