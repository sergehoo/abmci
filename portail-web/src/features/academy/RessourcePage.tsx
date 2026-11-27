import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, FileText } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Button } from "@/components/ui/button";
import { useToast } from "@/components/ui/toast";
import { api, ensureCsrf } from "@/lib/api";
import { useTitre } from "@/lib/queries";
import type { RessourceDetail } from "./types";

export default function RessourcePage() {
  const { slug = "", id = "" } = useParams();
  const qc = useQueryClient();
  const notifier = useToast();
  const naviguer = useNavigate();
  const q = useQuery({ queryKey: ["ressource", id], queryFn: ({ signal }) => api<RessourceDetail>(`/academy/ressources/${encodeURIComponent(id)}/`, { signal }) });
  useTitre(q.data?.titre);
  const terminer = useMutation({
    mutationFn: async () => { await ensureCsrf(); return api<{ progression: number; certificat: string | null }>(`/academy/ressources/${id}/`, { method: "POST" }); },
    onSuccess: (r) => {
      notifier(r.certificat ? "Cours validé : votre certificat est disponible 🎓" : `Progression : ${r.progression} %`);
      qc.invalidateQueries({ queryKey: ["public", "cours", slug] });
      naviguer(`/academy/${slug}`);
    },
    onError: (e) => notifier((e as Error).message),
  });
  return (
    <Etat requete={q}>
      {(r) => (
        <article className="mx-auto max-w-3xl space-y-5">
          <nav aria-label="Fil d'Ariane" className="text-sm text-muted"><Link to={`/academy/${slug}`} className="hover:underline">← {r.chapitre}</Link></nav>
          <h1 className="text-2xl font-bold text-foreground">{r.titre}</h1>
          {r.type === "video" && r.youtube_id && <iframe title={r.titre} src={`https://www.youtube-nocookie.com/embed/${r.youtube_id}?rel=0`} className="aspect-video w-full rounded-(--radius-card)" allow="encrypted-media; picture-in-picture" allowFullScreen />}
          {r.type === "audio" && r.fichier && <audio controls src={r.fichier} className="w-full" />}
          {r.type === "pdf" && r.fichier && <Button variant="outline" asChild><a href={r.fichier} target="_blank" rel="noreferrer"><FileText /> Ouvrir le document</a></Button>}
          {r.contenu && <div className="whitespace-pre-line leading-relaxed text-foreground">{r.contenu}</div>}
          {r.terminee ? <p className="flex items-center gap-2 text-success"><CheckCircle2 className="size-5" /> Ressource terminée</p>
            : <Button onClick={() => terminer.mutate()} disabled={terminer.isPending}><CheckCircle2 /> J'ai terminé</Button>}
        </article>
      )}
    </Etat>
  );
}
