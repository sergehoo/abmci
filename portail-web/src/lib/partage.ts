/** Partage natif (mobile) ou copie du lien ; WhatsApp proposé à part (usage dominant). */
export async function partager({ titre, texte, url }: { titre: string; texte?: string; url: string }) {
  if (typeof navigator.share === "function") {
    try {
      await navigator.share({ title: titre, text: texte, url });
      return "partage" as const;
    } catch (e) {
      if ((e as Error).name === "AbortError") return "annule" as const;
    }
  }
  await navigator.clipboard.writeText(url);
  return "copie" as const;
}

export function lienWhatsApp(texte: string, url: string) {
  return `https://wa.me/?text=${encodeURIComponent(`${texte} ${url}`)}`;
}

export function urlAbsolue(chemin: string) {
  return new URL(chemin, window.location.origin).href;
}
