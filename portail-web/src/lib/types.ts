export type EgliseRef = { id: number; nom: string; ville: string };

export type EvenementResume = {
  code: string;
  titre: string;
  debut: string;
  fin: string;
  lieu: string;
  eglise: EgliseRef | null;
  type: string | null;
  banniere: string | null;
};
export type SequenceProgramme = { id: number; debut: string; fin: string | null; titre: string; intervenant: string; fonction: string; description: string; lieu: string };
export type Evenement = EvenementResume & { description: string; programme?: SequenceProgramme[] };

export type Verset = { texte: string; reference: string; date: string } | null;

export type SessionFormation = {
  nom: string;
  debut: string;
  fin: string | null;
  lieu: string;
  statut: string;
  places_restantes: number;
};
export type FormationResume = {
  slug: string;
  nom: string;
  theme: string;
  duree_mois: number;
  format: string;
  resume: string;
  prochaine_session: SessionFormation | null;
};
export type Formation = FormationResume & { description: string; sessions: SessionFormation[] };

export type PageResume = { slug: string; titre: string; resume: string; image: string | null; mise_a_jour: string };
export type Page = PageResume & { contenu: string };

export type Assemblee = {
  id: number;
  nom: string;
  ville: string;
  pasteur: string;
  position: { lat: number; lng: number } | null;
  distance_km: number | null;
};
export type AssembleeDetail = Assemblee & { verset: Verset; evenements: EvenementResume[] };

export type Application = { android: string | null; ios: string | null };

export type Video = { id: string; titre: string; publie: string | null; miniature: string; description: string };
export type Predications = { configure: boolean; disponible: boolean; videos: Video[]; chaine: string | null; direct: string | null };
export type Contact = { email: string | null; telephone: string | null; adresse: string | null; facebook: string | null; youtube: string | null };

export type ContenuMedia = {
  slug: string;
  type: "video" | "audio" | "document";
  type_label: string;
  titre: string;
  orateur: string;
  date: string | null;
  serie: { slug: string; titre: string } | null;
  references: string;
  miniature: string | null;
  youtube_id: string | null;
  duree_secondes: number | null;
  eglise: { id: number; nom: string } | null;
};
export type ContenuMediaDetail = ContenuMedia & {
  description: string;
  telechargeable: boolean;
  fichier: string | null;
  dans_la_serie: ContenuMedia[];
};
export type SerieMedia = { slug: string; titre: string; description: string; contenus: number; image: string | null };

export type Accueil = {
  verset: Verset;
  predications: Video[];
  mediatheque: ContenuMedia[] | null;
  campagnes?: Campagne[] | null;
  modules?: { emploi: boolean; annuaire: boolean; academy?: boolean; eglise?: boolean };
  contact: Contact;
  evenements: EvenementResume[];
  formations: FormationResume[];
  pages: PageResume[];
  chiffres: { assemblees: number; evenements_a_venir: number };
  application: Application;
  apercu: boolean;
};

export type Paginated<T> = { count: number; page: number; pages: number; results: T[] };

export type Espaces = {
  fil: boolean;
  prieres: boolean;
  messagerie: boolean;
  dons: boolean;
  entraide: boolean;
  rendez_vous?: boolean;
  parcours?: boolean;
  journal?: boolean;
  salons_priere?: boolean;
  solidarite?: boolean;
  benevolat?: boolean;
  emploi?: boolean;
  business?: boolean;
  billets?: boolean;
  academy?: boolean;
  quiz?: boolean;
  kids?: boolean;
  mentorat?: boolean;
  assistant?: boolean;
};

export type Membre = {
  id: number;
  prenom: string;
  nom: string;
  email: string;
  eglise: { id: number; nom: string } | null;
  espaces: Espaces;
};

export type Carte = {
  numero: string;
  statut: string;
  nom: string;
  photo: string | null;
  eglise: { id: number; name: string } | null;
  statut_membre: string | null;
  membre_depuis: string | null;
  qr: string;
  version: number;
};

export type MonInvitation = {
  jeton: string;
  message: string;
  vues: number;
  active: boolean;
  created_at: string;
  url: string;
  evenement: EvenementResume | null;
};

export type InvitationPublique = {
  jeton: string;
  prenom: string;
  message: string;
  eglise: EgliseRef | null;
  evenement: EvenementResume | null;
};

export type VersionBible = { code: string; nom: string; langue: string };
export type LivreBible = { livre: string; chapitres: number };
export type Chapitre = { version: string; livre: string; chapitre: number; versets: { numero: number; texte: string }[] };

// ---- Espace membre (vague 2) ----------------------------------------------------------------------------
export type Auteur = { id: number; nom: string; photo: string | null; eglise: string | null };
export type Publication = {
  id: number;
  auteur: Auteur;
  texte: string;
  images: string[];
  groupe: { id: number; nom: string } | null;
  visibilite: "tous" | "assemblee";
  created_at: string;
  reactions: Record<string, number>;
  ma_reaction: string | null;
  commentaires: number | null;
  est_auteur: boolean;
  masque: boolean;
  /** Aperçus des liens du texte (absent sur un serveur antérieur : calculés localement) */
  liens?: LienApercu[];
  medias?: MediaPublication[];
  /** Lien partageable de la publication */
  lien?: string | null;
  /** Partage universel : carte du contenu partagé, calculée avec les droits du lecteur */
  contenu?: import("@/features/partage/partage").CarteContenu | null;
};
export type LienApercu = {
  url: string;
  type: string;
  statut: string;
  titre: string;
  description: string;
  image: string | null;
  site: string;
  fournisseur: string;
  auteur: string;
  duree: number | null;
  video_id: string | null;
  vertical: boolean;
  integrable: boolean;
  media_url: string | null;
  mime: string;
  taille: number | null;
  depart: number;
};
export type MediaPublication = { type: "video" | "audio" | "pdf"; url: string; nom: string; taille: number; mime: string };
export type CommentaireSocial = { id: number; auteur: Auteur; texte: string; created_at: string; supprimable: boolean };
export type Groupe = {
  id: number;
  nom: string;
  description: string;
  categorie: string;
  categorie_label: string;
  visibilite: "public" | "prive";
  eglise: string | null;
  membres: number | null;
  mon_statut: string | null;
  mon_role: string | null;
};

export type Conversation = {
  id: number;
  type: "privee" | "groupe";
  titre: string;
  photo: string | null;
  bloque: boolean;
  participants: { id: number; nom: string; role: string }[];
  dernier_message: { texte: string; auteur_id: number | null; created_at: string } | null;
  non_lus: number;
  muet: boolean;
  admin: boolean;
};
export type Message = {
  id: number;
  conversation: number;
  type: "texte" | "image" | "audio" | "fichier";
  auteur: { id: number; nom: string } | null;
  texte: string;
  fichier: string | null;
  nom_fichier: string;
  created_at: string;
  supprime: boolean;
  contenu?: import("@/features/partage/partage").CarteContenu | null;
};
export type PageMessages = { messages: Message[]; plus_anciens: boolean; lectures: { user: number; dernier_lu: number | null }[] };
export type ContactMessagerie = { id: number; nom: string; photo: string | null; eglise: string | null };

export type CreneauRdv = { id: number; debut: string; fin: string; quand: string; modes: ModeRdv[]; lieu: string; pasteur: string };
export type ModeRdv = "sur_place" | "telephone" | "visio";
export type RendezVous = {
  id: number;
  statut: "demande" | "confirme" | "refuse" | "annule" | "honore" | "absent";
  statut_label: string;
  motif: string;
  motif_label: string;
  mode: ModeRdv;
  mode_label: string;
  debut: string | null;
  fin: string | null;
  quand: string;
  lieu: string;
  pasteur: string | null;
  eglise: { id: number; nom: string };
  note_pasteur: string;
  lien_visio: string;
  annulable: boolean;
  created_at: string;
  message: string;
  telephone: string;
};

export type Priere = {
  id: number;
  titre: string;
  contenu: string;
  type: "PR" | "EX" | "IN";
  type_label: string;
  categorie: { id: number; nom: string } | null;
  anonyme: boolean;
  auteur: string;
  audio: string | null;
  amen: number;
  a_prie: boolean;
  commentaires: number;
  created_at: string;
  est_auteur: boolean;
  masque: boolean;
  exaucee: boolean;
  exaucee_le: string | null;
  temoignage: string;
};
export type PagePrieres = Paginated<Priere> & { categories?: { id: number; nom: string }[] };
export type CommentairePriere = { id: number; auteur: string; texte: string; created_at: string; est_auteur: boolean };

export type Don = {
  reference: string;
  categorie: string;
  montant: number;
  devise: string;
  statut: "pending" | "success" | "failed" | "abandoned";
  statut_label: string;
  anonyme: boolean;
  created_at: string;
  paye_le: string | null;
  /** Reçu PDF (don confirmé rattaché au compte) */
  recu?: string | null;
};
export type DonsData = {
  categories: { id: number; nom: string; minimum: number; maximum: number }[];
  devises: string[];
  dons: Don[];
  disponible: boolean;
};

export type DemandeAide = {
  id: number;
  titre: string;
  description: string;
  categorie: string | null;
  gravite: string;
  gravite_label: string;
  statut: string;
  statut_label: string;
  created_at: string;
  resolu_le: string | null;
  reponse: string;
};
export type EntraideData = {
  categories: { id: number; nom: string; description: string }[];
  gravites: { id: string; nom: string }[];
  assemblee: string;
  demandes: DemandeAide[];
};

// ---- Lot 06, vague 2 ----------------------------------------------------------------------------------
export type Lecture = { livre: string; code?: string; debut: number; fin: number; verset_debut?: number; verset_fin?: number };
export type JourLecture = {
  numero: number;
  titre?: string;
  libelle: string;
  lectures: Lecture[];
  meditation: string;
  priere?: string;
  question?: string;
  application?: string;
  lu?: boolean;
};
export type Suivi = {
  debut: string;
  heure_rappel: string | null;
  total: number;
  lus: number;
  termine: boolean;
  jour_calendrier: number;
  prochain_a_lire: number | null;
  retard: number;
  du_jour: JourLecture | null;
  jours_lus: number[];
  version?: string;
  groupe?: { id: number; nom: string } | null;
  campagne?: boolean;
  notes?: number[];
};
export type PlanResume = {
  slug: string;
  titre: string;
  description: string;
  version: string;
  jours: number | null;
  eglise: string | null;
  inscrit: boolean;
  categorie?: string;
  categorie_label?: string;
  theme?: string;
  public_label?: string;
  campagne?: boolean;
  campagne_debut?: string | null;
  enseignements?: boolean;
};
export type GroupeLecture = {
  id: number;
  nom: string;
  debut: string;
  plan: { slug: string; titre: string };
  statut: "invite" | "membre" | "refuse";
  animateur: boolean;
  membres: number;
  code?: string;
  progression?: { numero: number; lecteurs: number }[];
  jour_calendrier?: number;
  total?: number;
  messages?: { id: number; auteur: string; moi: boolean; numero: number | null; texte: string; masque: boolean; date: string }[];
};
export type PlanDetail = PlanResume & { programme: JourLecture[]; suivi: Suivi | null };
export type MonPlan = Suivi & { plan: { slug: string; titre: string; version: string } };
export type NoteJournal = { id: number; titre: string; texte: string; references: string; favori: boolean; created_at: string; updated_at: string };
export type Salon = {
  id: number;
  titre: string;
  sujets: string;
  debut: string;
  fin: string;
  eglise: string | null;
  visibilite: string;
  moderateurs: string[];
  inscrits: number | null;
  inscrit: boolean;
  en_cours: boolean;
  lien: string | null;
  ouverture: string;
  // Salon de prière 2.0 (INN-12)
  mode?: "externe" | "integre";
  statut?: "programme" | "en_direct" | "termine" | "annule";
  organisateur?: string | null;
  animateur?: boolean;
  groupe?: { id: number; nom: string } | null;
  video?: boolean;
  partage_ecran?: boolean;
  discussion?: boolean;
  parole_libre?: boolean;
  capacite?: number;
  recurrence?: string;
  mon_statut?: "inscrit" | "invite" | "accepte" | "decline" | null;
  salle_ouverte?: boolean;
  participants?: { id: number; nom: string; statut: string; exclu: boolean; connecte: boolean; moderateur: boolean; photo?: string }[];
};
export type AccesSalle = { url: string; jeton: string; salle: string; identite: string; role: "organisateur" | "moderateur" | "participant"; sources: string[]; discussion: boolean; enregistrement: false };
export type PositionBible = { version: string; livre: string; chapitre: number; verset: number; fin?: number | null; reference?: number[]; references?: Record<string, number[] | null> };
export type EtatLiveBible = {
  type: "etat";
  v: number;
  organisateur: number | null;
  lecteur: number | null;
  lecteur_nom?: string | null;
  demande: { cible: number; nom: string } | null;
  position: PositionBible | null;
  surlignes: number[];
  comparer: string[];
  audio?: { etat: "lecture" | "pause"; verset: number | null; vitesse: number };
  defilement: number | null;
  propositions: { id: string; uid: number; auteur: string; position: PositionBible; note: string }[];
  preparation?: (PositionBible & { note?: string })[];
  carnet?: { id: number; auteur: string; texte: string; reference: PositionBible | Record<string, never>; date: string }[];
  moi?: { uid: number | null; lecture_seule: boolean; animateur: boolean; peut_piloter: boolean };
};
export type Attestation = { code: string; titre: string; debut: string; eglise: string | null };

// ---- Lot 07 -------------------------------------------------------------------------------------------
export type Campagne = {
  slug: string;
  titre: string;
  resume: string;
  objectif: number;
  devise: string;
  collecte: number;
  dons: number;
  pourcentage: number;
  debut: string;
  fin: string | null;
  active: boolean;
  cloturee: boolean;
  image: string | null;
  eglise: string | null;
};
export type CampagneDetail = Campagne & {
  description: string;
  utilise: number;
  justificatifs: { titre: string; texte: string; montant_utilise: number | null; fichier: string | null; date: string }[];
};
export type DemandeSolidarite = {
  id: number;
  numero: string;
  type: string;
  type_label: string;
  statut: string;
  statut_label: string;
  urgence: boolean;
  situation: string;
  created_at: string;
  aide_accordee: string;
  message: string;
  etapes: { texte: string; date: string }[];
  remises: { date: string; nature: string }[];
};
export type MissionBenevole = {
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
  places_restantes: number;
  eglise: string | null;
  responsable: string | null;
  mon_statut: string | null;
  mon_statut_label: string | null;
};
export type ProfilBenevole = { competences: string; disponibilites: string[]; creneaux: string; accepte_sollicitations: boolean; updated_at: string | null };
