import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/primitives";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import { cn } from "@/lib/utils";
import type { Correction, EvaluationDetail } from "./types";

export default function EvaluationPage() {
  const { slug = "", id = "" } = useParams();
  const qc = useQueryClient();
  const notifier = useToast();
  const [reponses, setReponses] = useState<Record<number, number[]>>({});
  const [resultat, setResultat] = useState<Correction | null>(null);
  const q = useQuery({ queryKey: ["evaluation", id], queryFn: ({ signal }) => api<EvaluationDetail>(`/academy/evaluations/${encodeURIComponent(id)}/`, { signal }) });
  useTitre(q.data?.titre);
  const envoyer = useMutation({
    mutationFn: async () => { await ensureCsrf(); return api<Correction>(`/academy/evaluations/${id}/`, { method: "POST", body: { reponses } }); },
    onSuccess: (r) => { setResultat(r); qc.invalidateQueries({ queryKey: ["evaluation", id] }); qc.invalidateQueries({ queryKey: ["public", "cours", slug] }); },
    onError: (e) => notifier((e as Error).message),
  });
  const basculer = (question: number, i: number, multiple: boolean) => {
    const actuel = reponses[question] ?? [];
    setReponses({ ...reponses, [question]: multiple ? (actuel.includes(i) ? actuel.filter((x) => x !== i) : [...actuel, i]) : [i] });
  };
  return (
    <Etat requete={q}>
      {(e) => {
        const correction = new Map((resultat?.correction ?? []).map((c) => [c.id, c]));
        return (
          <article className="mx-auto max-w-3xl space-y-5">
            <nav aria-label="Fil d'Ariane" className="text-sm text-muted"><Link to={`/academy/${slug}`} className="hover:underline">← Retour au cours</Link></nav>
            <h1 className="text-2xl font-bold text-foreground">{e.titre}</h1>
            <p className="text-sm text-muted">Réussite à partir de {e.seuil} % · {e.tentatives_restantes} tentative(s) restante(s){e.meilleur_score !== null ? ` · meilleur score ${e.meilleur_score} %` : ""}</p>
            {e.consigne && <p className="text-foreground">{e.consigne}</p>}
            {resultat && (
              <div role="status" className={cn("rounded-(--radius-card) p-4 font-semibold", resultat.reussie ? "bg-success/15 text-success" : "bg-danger/10 text-danger")}>
                Score : {resultat.score} % — {resultat.reussie ? "évaluation réussie" : "pas encore réussie"}{resultat.certificat ? " · certificat délivré 🎓" : ""}
              </div>
            )}
            <form className="space-y-4" onSubmit={(ev) => { ev.preventDefault(); envoyer.mutate(); }}>
              {e.questions.map((x, n) => {
                const c = correction.get(x.id);
                return (
                  <fieldset key={x.id} className={cn("space-y-2 rounded-(--radius-card) border bg-surface p-4", c ? (c.correcte ? "border-success" : "border-danger") : "border-border")}>
                    <legend className="px-1 font-medium">{n + 1}. {x.texte} {x.multiple && <Badge className="ml-1">plusieurs réponses</Badge>}</legend>
                    {x.choix.map((choix, i) => (
                      <label key={i} className={cn("flex items-center gap-2 text-sm", c?.bonnes?.includes(i) && "font-semibold text-success")}>
                        <input type={x.multiple ? "checkbox" : "radio"} name={`q${x.id}`} checked={(reponses[x.id] ?? []).includes(i)} onChange={() => basculer(x.id, i, x.multiple)} /> {choix}
                      </label>
                    ))}
                    {c?.explication && <p className="text-sm text-muted">{c.explication}</p>}
                  </fieldset>
                );
              })}
              {e.tentatives_restantes > 0 && !e.reussie && !resultat?.reussie && <Button type="submit" disabled={envoyer.isPending || Object.keys(reponses).length === 0}>Valider mes réponses</Button>}
            </form>
          </article>
        );
      }}
    </Etat>
  );
}
