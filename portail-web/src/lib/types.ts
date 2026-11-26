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
export type Evenement = EvenementResume & { description: string };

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

export type Accueil = {
  verset: Verset;
  evenements: EvenementResume[];
  formations: FormationResume[];
  pages: PageResume[];
  chiffres: { assemblees: number; evenements_a_venir: number };
  application: Application;
  apercu: boolean;
};

export type Paginated<T> = { count: number; page: number; pages: number; results: T[] };

export type Membre = { prenom: string; nom: string; email: string; eglise: { id: number; nom: string } | null };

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
