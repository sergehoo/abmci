/** Seule sortie autorisée vers un site tiers : la page de paiement Paystack (https, domaine paystack). */
export function urlPaiementSure(url: string) {
  try {
    const u = new URL(url);
    return u.protocol === "https:" && (u.hostname === "paystack.com" || u.hostname.endsWith(".paystack.com"));
  } catch {
    return false;
  }
}

export function allerVers(url: string) {
  window.location.assign(url);
}
