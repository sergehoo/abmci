/** « Connais ton Église » (INN-31) : contenus publiés, communs à l'application et au portail. */
export type Ref = { livre: string; chapitre: number; verset: number; fin: number | null };

export type Noeud =
  | { t: "texte"; v: string; style?: "gras" | "italique" }
  | { t: "lien"; v: string; url: string }
  | { t: "ref"; v: string; ref: Ref };

export type Video = { url: string; youtube_id: string; miniature: string };

export type Bloc =
  | { type: "titre"; niveau: 2 | 3; contenu: Noeud[] }
  | { type: "paragraphe"; contenu: Noeud[] }
  | { type: "citation"; contenu: Noeud[] }
  | { type: "liste"; ordonnee: boolean; elements: Noeud[][] }
  | { type: "media"; id: number; genre: "image" | "video"; legende: string; credit?: string; image: string | null; video: Video | null };

export type ArticleEglise = {
  id: number;
  titre: string;
  slug: string;
  resume: string;
  blocs: Bloc[];
  texte: string;
  references: Ref[];
  image: string | null;
  video: Video | null;
};

export type RubriqueEglise = {
  code: string;
  titre: string;
  sous_titre: string;
  icone: string;
  image: string | null;
  introduction: Bloc[];
  introduction_texte: string;
  module_lie: "" | "assemblees" | "evenements" | "mediatheque" | "pastorale" | "dons" | "inscription";
  lien_externe: string;
  libelle_lien: string;
  articles: ArticleEglise[];
};

export type DirigeantEglise = { id: number; nom: string; fonction: string; resume: string; biographie: Bloc[]; photo: string | null };
export type MinistereEglise = { id: number; nom: string; slug: string; accroche: string; description: Bloc[]; image: string | null };
export type ContactsEglise = { email: string; telephone: string; adresse: string; youtube: string; facebook: string };

export type ContenuEglise = {
  version: string;
  rubriques: RubriqueEglise[];
  dirigeants: DirigeantEglise[];
  ministeres: MinistereEglise[];
  contacts: ContactsEglise;
};

export type ResultatRecherche = { type: string; rubrique: string; titre: string; ancre: string | null; extrait: string };
