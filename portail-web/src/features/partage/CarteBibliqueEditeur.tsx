// Éditeur de carte biblique (portail) : versets choisis, fond, commentaire personnel, puis panneau de partage.
// Dans l'application, la carte est une référence (texte recalculé par le serveur selon les droits de l'édition).
import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { Button } from "@/components/ui/button";
import { CarteBiblique, FONDS } from "./CarteContenu";
import { PanneauPartage } from "./PanneauPartage";
import { plages, refVersets } from "./partage";

export function CarteBibliqueEditeur({ version, versionNom, livre, nomLivre, chapitre, versets, lienChapitre, onFermer }: {
  version: string;
  versionNom: string;
  livre: string; // code USFM
  nomLivre: string;
  chapitre: number;
  versets: { numero: number; texte: string }[];
  lienChapitre: string;
  onFermer: () => void;
}) {
  const [fond, setFond] = useState("aube");
  const [mot, setMot] = useState("");
  const [panneau, setPanneau] = useState(false);
  const tries = [...versets].sort((a, b) => a.numero - b.numero);
  const reference = `${nomLivre} ${chapitre}:${plages(tries.map((v) => v.numero))}`;

  useEffect(() => {
    const touche = (e: KeyboardEvent) => e.key === "Escape" && !panneau && onFermer();
    window.addEventListener("keydown", touche);
    return () => window.removeEventListener("keydown", touche);
  }, [onFermer, panneau]);

  if (panneau) {
    return <PanneauPartage reference={refVersets(version, livre, chapitre, tries.map((v) => v.numero), fond)} commentaireInitial={mot} onFermer={onFermer} />;
  }
  return (
    <div className="fixed inset-0 z-50 grid place-items-end bg-black/50 sm:place-items-center" onClick={onFermer}>
      <div role="dialog" aria-modal="true" aria-label="Carte biblique" onClick={(e) => e.stopPropagation()}
        className="max-h-[92vh] w-full max-w-lg space-y-4 overflow-y-auto rounded-t-3xl bg-surface p-5 shadow-2xl sm:rounded-3xl">
        <header className="flex items-center">
          <h2 className="flex-1 text-lg font-extrabold text-foreground">Carte biblique</h2>
          <Button variant="ghost" size="icon" aria-label="Fermer" onClick={onFermer}><X /></Button>
        </header>
        <CarteBiblique reference={reference} version={versionNom} versets={tries.map((v) => ({ numero: v.numero, texte: v.texte.trim() }))}
          fond={fond} commentaire={mot} lienChapitre={lienChapitre} />
        <fieldset className="space-y-2">
          <legend className="text-sm font-bold text-foreground">Fond</legend>
          <div className="flex flex-wrap gap-3">
            {Object.entries(FONDS).map(([code, f]) => (
              <button key={code} type="button" aria-label={`Fond ${f.nom}`} aria-pressed={fond === code} onClick={() => setFond(code)}
                className="size-11 rounded-full border-2 border-transparent aria-pressed:border-primary aria-pressed:ring-2 aria-pressed:ring-primary/40"
                style={{ background: f.fond }} />
            ))}
          </div>
        </fieldset>
        <label className="block space-y-1">
          <span className="text-sm font-bold text-foreground">Commentaire personnel (facultatif)</span>
          <textarea value={mot} onChange={(e) => setMot(e.target.value)} maxLength={500} rows={3} placeholder="Ce que ce passage vous inspire…"
            className="w-full resize-y rounded-xl border border-border bg-surface px-3 py-2 text-sm text-foreground" />
        </label>
        <Button className="w-full" onClick={() => setPanneau(true)}>Continuer vers le partage</Button>
        <p className="text-xs text-subtle">Le texte n’est partagé que pour les éditions du domaine public ou dont la licence l’autorise.</p>
      </div>
    </div>
  );
}
