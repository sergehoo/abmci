import { ExternalLink, PlayCircle, Radio } from "lucide-react";
import { useState } from "react";
import { Etat } from "@/components/Etat";
import { PageTitre } from "@/components/Section";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/states";
import { usePublic, useTitre } from "@/lib/queries";
import type { Predications, Video } from "@/lib/types";
import { formatDate } from "@/lib/utils";

const ID_VIDEO = /^[A-Za-z0-9_-]{11}$/;

/** Lecteur intégré sans cookie publicitaire (youtube-nocookie), seulement pour un identifiant valide. */
export function Lecteur({ video, debut }: { video: Video; debut?: number }) {
  if (!ID_VIDEO.test(video.id)) return null;
  return (
    <div className="aspect-video w-full overflow-hidden rounded-(--radius-card) bg-black">
      <iframe
        key={debut ?? 0}
        src={`https://www.youtube-nocookie.com/embed/${video.id}?autoplay=1&rel=0${debut ? `&start=${Math.floor(debut)}` : ""}`}
        title={video.titre}
        className="size-full"
        allow="autoplay; encrypted-media; picture-in-picture; fullscreen"
        referrerPolicy="strict-origin-when-cross-origin"
        allowFullScreen
      />
    </div>
  );
}

export function VignetteVideo({ v, onLire }: { v: Video; onLire: () => void }) {
  return (
    <button type="button" onClick={onLire} className="group overflow-hidden rounded-(--radius-card) border border-border bg-surface text-left hover:shadow-md">
      <span className="relative block">
        <img src={v.miniature} alt="" loading="lazy" className="aspect-video w-full object-cover" />
        <PlayCircle className="absolute inset-0 m-auto size-12 text-white opacity-90 drop-shadow group-hover:scale-110" aria-hidden />
      </span>
      <span className="block p-3">
        <span className="line-clamp-2 font-medium text-foreground">{v.titre}</span>
        {v.publie && <span className="mt-1 block text-xs text-subtle">{formatDate(v.publie)}</span>}
      </span>
    </button>
  );
}

export default function PredicationsPage() {
  useTitre("Prédications");
  const requete = usePublic<Predications>(["predications"], "/predications/");
  const [lecture, setLecture] = useState<Video | null>(null);
  return (
    <div className="space-y-6">
      <PageTitre titre="Prédications" sousTitre="Les derniers cultes et enseignements de l'ABMCI en vidéo.">
        {requete.data?.configure && (
          <div className="flex flex-wrap gap-2 pt-2">
            {requete.data.direct && (
              <Button asChild>
                <a href={requete.data.direct} target="_blank" rel="noopener noreferrer">
                  <Radio /> Regarder le direct
                </a>
              </Button>
            )}
            {requete.data.chaine && (
              <Button variant="outline" asChild>
                <a href={requete.data.chaine} target="_blank" rel="noopener noreferrer">
                  <ExternalLink /> Chaîne YouTube
                </a>
              </Button>
            )}
          </div>
        )}
      </PageTitre>
      <Etat requete={requete}>
        {(d) =>
          !d.configure ? (
            <EmptyState title="Prédications bientôt disponibles">La chaîne vidéo de l'ABMCI sera reliée prochainement.</EmptyState>
          ) : !d.disponible ? (
            <EmptyState title="Vidéos momentanément indisponibles">Réessayez dans quelques minutes ou rendez-vous sur la chaîne YouTube.</EmptyState>
          ) : d.videos.length ? (
            <>
              {lecture && (
                <section aria-label={`Lecture : ${lecture.titre}`} className="space-y-2">
                  <Lecteur video={lecture} />
                  <h2 className="text-lg font-semibold text-foreground">{lecture.titre}</h2>
                  {lecture.description && <p className="text-sm text-muted">{lecture.description}</p>}
                </section>
              )}
              <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {d.videos.map((v) => (
                  <VignetteVideo
                    key={v.id}
                    v={v}
                    onLire={() => {
                      setLecture(v);
                      window.scrollTo?.({ top: 0, behavior: "smooth" });
                    }}
                  />
                ))}
              </div>
            </>
          ) : (
            <EmptyState title="Aucune vidéo publiée pour le moment" />
          )
        }
      </Etat>
    </div>
  );
}
