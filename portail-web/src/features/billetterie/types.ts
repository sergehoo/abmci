export type CategorieBillet = { id: number; nom: string; description: string; prix: number; devise: string; gratuit: boolean; restantes: number; complet: boolean; en_vente: boolean; max_par_commande: number };
export type BilletteriePublique = { evenement: { code: string; titre: string }; categories: CategorieBillet[]; paiement_disponible: boolean; duree_reservation_minutes: number };
export type Billet = { code: string; categorie: string; statut: string; statut_label: string; titulaire: string; qr: string | null; scanne_le: string | null };
export type CommandeBillets = {
  reference: string; statut: string; statut_label: string; montant: number; devise: string; created_at: string; expire_le: string | null;
  payee_le: string | null; rembourse_le: string | null; authorization_url: string | null; annulable: boolean;
  evenement: { code: string; titre: string; debut: string; fin: string; lieu: string; eglise: string | null }; billets: Billet[];
};
