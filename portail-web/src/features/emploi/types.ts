export type Offre = {
  id: number; titre: string; organisation: string; metier: string; type_contrat: string; type_contrat_label: string; localisation: string;
  teletravail: boolean; experience_min: number; remuneration: string; date_limite: string | null; publie_le: string | null; competences: string[];
  favori: boolean; ma_candidature: string | null; description?: string; entreprise?: { slug: string; nom: string } | null;
};
export type ListeOffres = { count: number; next: string | null; results: Offre[]; contrats: { code: string; label: string }[] };
export type Candidature = {
  id: number; statut: string; statut_label: string; lettre: string; message: string; cv: boolean; created_at: string; updated_at: string;
  offre?: { id: number; titre: string; organisation: string; statut: string };
  candidat?: { nom: string; email: string; titre: string; experience_annees: number | null; localisation: string; competences: string[] }; note?: string;
};
export type ProfilCandidat = { titre: string; resume: string; competences: { id: number; nom: string }[]; experience_annees: number; localisation: string; disponible: boolean; cv: boolean };
export type ProfilRecruteur = { organisation: string; secteur: string; description: string; email_contact: string; telephone: string; entreprise: { id: number; nom: string; statut: string } | null } | null;
export type MonOffre = Offre & { statut: string; statut_label: string; motif_moderation: string; candidatures: number | null; nouvelles: number | null };
export type Alerte = { id: number; mots_cles: string; localisation: string; type_contrat: string; experience_max: number | null; active: boolean };
export const CONTRATS: [string, string][] = [["cdi", "CDI"], ["cdd", "CDD"], ["stage", "Stage"], ["alternance", "Alternance"], ["freelance", "Indépendant / mission"], ["interim", "Intérim"], ["benevolat", "Bénévolat"]];
