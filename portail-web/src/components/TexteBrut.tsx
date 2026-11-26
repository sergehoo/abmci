/** Contenu éditorial en texte brut : paragraphes séparés par une ligne vide, « ## » pour un intertitre.
 *  Rendu en nœuds texte React (aucune interprétation HTML). */
export function TexteBrut({ texte }: { texte: string }) {
  const blocs = texte
    .split(/\n\s*\n/)
    .map((b) => b.trim())
    .filter(Boolean);
  return (
    <div className="space-y-4 leading-relaxed text-foreground">
      {blocs.map((b, i) =>
        b.startsWith("## ") ? (
          <h2 key={i} className="pt-2 text-xl font-bold">
            {b.slice(3)}
          </h2>
        ) : (
          <p key={i} className="whitespace-pre-line">
            {b}
          </p>
        ),
      )}
    </div>
  );
}
