export type Inscription = { statut: string; statut_label: string; progression: number; inscrit_le: string; termine_le: string | null; certificat: string | null };
export type CoursResume = {
  id: number; slug: string; titre: string; theme: string; resume: string; image: string | null; niveau: string; niveau_label: string; ouvert_a_tous: boolean;
  eglise: string | null; formateurs: string[]; chapitres: number | null; duree_minutes: number; mon_inscription: Inscription | null; accessible: boolean;
};
export type EvaluationRef = { id: number; titre: string; reussie: boolean };
export type CoursDetail = CoursResume & {
  description: string; seuil_reussite: number; evaluation_finale: EvaluationRef[];
  programme: { id: number; titre: string; resume: string; ressources: { id: number; type: string; type_label: string; titre: string; duree_minutes: number; terminee: boolean }[]; evaluations: EvaluationRef[] }[];
};
export type RessourceDetail = { id: number; type: string; titre: string; contenu: string; youtube_id: string; fichier: string | null; duree_minutes: number; chapitre: string; terminee: boolean };
export type EvaluationDetail = {
  id: number; titre: string; consigne: string; seuil: number; chapitre: string | null; questions: { id: number; texte: string; choix: string[]; multiple: boolean }[];
  tentatives: number; tentatives_restantes: number; meilleur_score: number | null; reussie: boolean;
};
export type Correction = { score: number; reussie: boolean; certificat: string | null; tentatives_restantes: number; progression: number; correction: { id: number; correcte: boolean; bonnes?: number[]; explication?: string }[] };
