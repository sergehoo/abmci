import { Link } from "react-router";
import { useTitre } from "@/lib/queries";

export function Introuvable({ message = "Cette page n'existe pas ou n'est plus publiée." }: { message?: string }) {
  useTitre("Page introuvable");
  return (
    <div className="mx-auto max-w-md space-y-4 py-16 text-center">
      <h1 className="text-2xl font-bold text-foreground">Page introuvable</h1>
      <p className="text-muted">{message}</p>
      <Link to="/" className="inline-block rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-fg">
        Retour à l'accueil
      </Link>
    </div>
  );
}
