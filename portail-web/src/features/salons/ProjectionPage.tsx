import { useQuery } from "@tanstack/react-query";
import { useParams } from "react-router";
import type { Chapitre2 } from "@/features/bible/bible2";
import { api } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn } from "@/lib/utils";
import { useLiveBible } from "./liveBible";

/** Projection de la Live Bible sur un écran de salle : lien signé temporaire, lecture seule, sans compte. */
export default function ProjectionPage() {
  const { jeton = "" } = useParams();
  const salon = jeton.split(":")[0]; // le lien signé porte l'identifiant du salon
  useTitre("Projection — Live Bible");
  const lb = useLiveBible(Number(salon), { projection: jeton });
  const p = lb.etat?.position;
  const texte = useQuery({
    queryKey: ["projection", p?.version, p?.livre, p?.chapitre],
    queryFn: () => api<Chapitre2>(`/bible/${p!.version}/${p!.livre}/${p!.chapitre}/`),
    enabled: !!p,
  });
  const versets = (texte.data?.versets ?? []).filter((v) => !p || (lb.etat?.surlignes.length ? lb.etat.surlignes.includes(v.numero) : v.numero >= p.verset && v.numero <= (p.fin ?? p.verset + 4)));
  return (
    <main className="min-h-dvh bg-black px-[6vw] py-[6vh] text-white">
      {!lb.connecte ? <p className="text-2xl opacity-70">Connexion… (le lien de projection est valable 6 heures)</p> : !p ? (
        <p className="text-3xl opacity-80">En attente du premier passage…</p>
      ) : (
        <>
          <h1 className="mb-8 text-[4vw] font-semibold">{texte.data?.nom} {p.chapitre} <span className="text-[2vw] opacity-60">{p.version}</span></h1>
          {versets.map((v) => (
            <p key={v.numero} className={cn("mb-4 font-serif text-[3.2vw] leading-snug")}>
              <sup className="mr-2 text-[1.6vw] opacity-60">{v.numero}</sup>{v.texte}
            </p>
          ))}
        </>
      )}
    </main>
  );
}
