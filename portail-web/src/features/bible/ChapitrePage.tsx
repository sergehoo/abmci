import { ChevronLeft, ChevronRight } from "lucide-react";
import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { Select } from "@/components/ui/primitives";
import { usePublic, useTitre } from "@/lib/queries";
import type { Chapitre, LivreBible, VersionBible } from "@/lib/types";
import { cheminChapitre, memoriser, voisins } from "./lecture";

export default function ChapitrePage() {
  const { version = "", livre = "", chapitre: brut = "" } = useParams();
  const chapitre = Number(brut);
  const navigate = useNavigate();
  const versions = usePublic<VersionBible[]>(["bible", "versions"], "/bible/versions/");
  const livres = usePublic<LivreBible[]>(["bible", "livres", version], `/bible/${encodeURIComponent(version)}/livres/`);
  const requete = usePublic<Chapitre>(
    ["bible", version, livre, chapitre],
    `/bible/${encodeURIComponent(version)}/${encodeURIComponent(livre)}/${chapitre}/`,
  );
  useTitre(`${livre} ${chapitre} (${version})`);
  useEffect(() => {
    if (requete.data) memoriser({ version, livre, chapitre });
  }, [requete.data, version, livre, chapitre]);
  // Lien vers un verset (« …/Jean/3#v16 », ex. depuis la doctrine) : défilement une fois le chapitre chargé
  useEffect(() => {
    if (requete.data && window.location.hash) document.getElementById(window.location.hash.slice(1))?.scrollIntoView({ block: "center" });
  }, [requete.data]);
  const { precedent, suivant } = voisins(livres.data ?? [], livre, chapitre);
  const nbChapitres = livres.data?.find((l) => l.livre === livre)?.chapitres ?? 0;

  return (
    <article className="mx-auto max-w-3xl space-y-6">
      <nav aria-label="Fil d'Ariane" className="text-sm text-muted">
        <Link to="/bible" className="hover:underline">
          Bible
        </Link>{" "}
        / <span className="text-foreground">{livre}</span>
      </nav>
      <div className="flex flex-wrap items-center gap-2">
        <Select aria-label="Version" value={version} onChange={(e) => navigate(cheminChapitre({ version: e.target.value, livre, chapitre }))}>
          {(versions.data ?? [{ code: version, nom: version, langue: "fr" }]).map((v) => (
            <option key={v.code} value={v.code}>
              {v.code}
            </option>
          ))}
        </Select>
        <Select aria-label="Livre" value={livre} onChange={(e) => navigate(cheminChapitre({ version, livre: e.target.value, chapitre: 1 }))}>
          {(livres.data ?? [{ livre, chapitres: chapitre }]).map((l) => (
            <option key={l.livre} value={l.livre}>
              {l.livre}
            </option>
          ))}
        </Select>
        <Select aria-label="Chapitre" value={String(chapitre)} onChange={(e) => navigate(cheminChapitre({ version, livre, chapitre: Number(e.target.value) }))}>
          {Array.from({ length: Math.max(nbChapitres, chapitre) }, (_, i) => (
            <option key={i} value={i + 1}>
              {i + 1}
            </option>
          ))}
        </Select>
      </div>
      <Etat requete={requete} lignes={8}>
        {(c) => (
          <>
            <h1 className="text-3xl font-bold text-foreground">
              {c.livre} {c.chapitre}
            </h1>
            <div className="space-y-2 text-lg leading-relaxed text-foreground">
              {c.versets.map((v) => (
                <p key={v.numero} id={`v${v.numero}`} className="scroll-mt-24 rounded-lg target:bg-accent target:px-2 target:py-1">
                  <sup className="mr-1 text-xs font-semibold text-primary">{v.numero}</sup>
                  {v.texte}
                </p>
              ))}
            </div>
          </>
        )}
      </Etat>
      <nav aria-label="Chapitres" className="flex items-center justify-between gap-3 border-t border-border pt-4">
        {precedent ? (
          <Link to={cheminChapitre({ version, ...precedent })} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
            <ChevronLeft className="size-4" aria-hidden /> {precedent.livre} {precedent.chapitre}
          </Link>
        ) : (
          <span />
        )}
        {suivant && (
          <Link to={cheminChapitre({ version, ...suivant })} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
            {suivant.livre} {suivant.chapitre} <ChevronRight className="size-4" aria-hidden />
          </Link>
        )}
      </nav>
      <Partage titre={`${livre} ${chapitre}`} chemin={cheminChapitre({ version, livre, chapitre })} />
    </article>
  );
}
