/** « Connais ton Église » (INN-31) : types partagés par l'administration. */

export type Statut = "brouillon" | "en_validation" | "publie" | "archive";
export type TypeContenu = "rubriques" | "articles" | "dirigeants" | "ministeres" | "medias";

export type Noeud =
  | { t: "texte"; v: string; style?: "gras" | "italique" }
  | { t: "lien"; v: string; url: string }
  | { t: "ref"; v: string; ref: { livre: string; chapitre: number; verset: number; fin: number | null } };

export type Bloc =
  | { type: "titre"; niveau: 2 | 3; contenu: Noeud[] }
  | { type: "paragraphe"; contenu: Noeud[] }
  | { type: "citation"; contenu: Noeud[] }
  | { type: "liste"; ordonnee: boolean; elements: Noeud[][] }
  | {
      type: "media";
      id: number;
      genre: "image" | "video";
      legende: string;
      image: string | null;
      video: { youtube_id: string | null; url: string } | null;
    };

export type Commun = {
  id: number;
  ordre: number;
  statut: Statut;
  statut_label: string;
  modifie_depuis_publication: boolean;
  publie_le: string | null;
  soumis_par: string | null;
  soumis_le: string | null;
  valide_par: string | null;
  valide_le: string | null;
  commentaire_validation: string;
  source_url: string;
  updated_at: string;
};

export type Rubrique = Commun & {
  code: string;
  titre: string;
  sous_titre: string;
  icone: string;
  image: string | null;
  introduction: string;
  module_lie: string;
  lien_externe: string;
  libelle_lien: string;
  nb_articles?: number;
  nb_en_validation?: number;
};

export type Article = Commun & {
  rubrique: number;
  titre: string;
  slug: string;
  resume: string;
  contenu: string;
  image: string | null;
  video_url: string;
};

export type Dirigeant = Commun & { nom: string; fonction: string; resume: string; biographie: string; photo: string | null };
export type Ministere = Commun & { nom: string; slug: string; accroche: string; description: string; image: string | null };
export type Media = Commun & {
  rubrique: number | null;
  type: "image" | "video";
  titre: string;
  legende: string;
  credit: string;
  image: string | null;
  video_url: string;
};

export type Contenu = Rubrique | Article | Dirigeant | Ministere | Media;

export type Accueil = {
  rubriques: Rubrique[];
  a_valider: number;
  module_actif: boolean;
  droits: { create: boolean; update: boolean; delete: boolean; manage: boolean };
  statuts: { value: Statut; label: string }[];
  modules: { value: string; label: string }[];
  domaines_autorises: string[];
};

export type Apercu = {
  blocs: Bloc[];
  references: { livre: string; chapitre: number; verset: number; fin: number | null }[];
  nettoye: boolean;
  texte_nettoye: string;
};

export type EntreeHistorique = { date: string; auteur: string; type: string; statut: Statut; champs: string[] };

export function titreDe(c: Contenu): string {
  return "titre" in c && c.titre ? c.titre : "nom" in c ? c.nom : `#${c.id}`;
}
