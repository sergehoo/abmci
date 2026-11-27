export type Fiche = {
  id: number; slug: string; nom: string; type: string; type_label: string; activites: string[]; ville: string; logo: string | null; resume: string;
  favori: boolean; position: { lat: number; lng: number } | null; distance_km: number | null;
  description?: string; adresse?: string; site?: string | null; telephone?: string | null; whatsapp?: string | null; email?: string | null;
  contacts_visibles?: boolean; photos?: { id: number; url: string }[]; prestations?: { id: number; titre: string; description: string; prix_indicatif: string }[];
  eglise?: string | null;
};
export type MaFiche = Omit<Fiche, "activites"> & { activites: { id: number; nom: string }[]; statut: string; statut_label: string; motif: string; afficher_contacts: boolean; demandes: number | null };
export type Categories = { types: { code: string; label: string }[]; categories: { nom: string; activites: { id: number; nom: string; fiches: number }[] }[] };
export type Demande = { id: number; message: string; statut: string; statut_label: string; created_at: string; demandeur?: { nom: string; email: string; telephone: string }; entreprise?: { slug: string; nom: string } };
