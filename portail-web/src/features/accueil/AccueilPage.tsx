import { BookOpen, CalendarDays, GraduationCap, MapPin } from "lucide-react";
import { Link } from "react-router";
import { LiensApplication } from "@/app/Layout";
import { Etat } from "@/components/Etat";
import { EvenementCarte } from "@/components/EvenementCarte";
import { Section } from "@/components/Section";
import { CarteCampagne } from "@/features/campagnes/CampagnesPage";
import { CarteMedia } from "@/features/mediatheque/MediathequePage";
import { EmptyState } from "@/components/ui/states";
import { useAccueil, useTitre } from "@/lib/queries";
import { formatDate, formatNumber } from "@/lib/utils";

export default function AccueilPage() {
  const accueil = useAccueil();
  useTitre("ABMCI — Portail communautaire");
  return (
    <div className="space-y-12">
      <section className="overflow-hidden rounded-2xl bg-gradient-to-br from-brand-800 to-brand-900 px-6 py-10 text-white sm:px-10 sm:py-14">
        <p className="text-sm font-medium uppercase tracking-widest text-amber-300">Alliance Connect</p>
        <h1 className="mt-2 max-w-2xl text-3xl font-bold leading-tight sm:text-4xl">
          Bienvenue dans la communauté de l'ABMCI
        </h1>
        <p className="mt-3 max-w-xl text-brand-100">
          Trouvez une assemblée près de chez vous, participez aux événements, suivez une formation et lisez la Bible.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link to="/assemblees" className="inline-flex items-center gap-2 rounded-lg bg-white px-4 py-2.5 text-sm font-semibold text-brand-800 hover:bg-brand-50">
            <MapPin className="size-4" aria-hidden /> Trouver une assemblée
          </Link>
          <Link to="/evenements" className="inline-flex items-center gap-2 rounded-lg border border-white/40 px-4 py-2.5 text-sm font-semibold text-white hover:bg-white/10">
            <CalendarDays className="size-4" aria-hidden /> Voir les événements
          </Link>
        </div>
        {accueil.data && (
          <dl className="mt-8 flex flex-wrap gap-8">
            <div>
              <dt className="text-xs uppercase tracking-wide text-brand-200">Assemblées</dt>
              <dd className="text-2xl font-bold">{formatNumber(accueil.data.chiffres.assemblees)}</dd>
            </div>
            <div>
              <dt className="text-xs uppercase tracking-wide text-brand-200">Événements à venir</dt>
              <dd className="text-2xl font-bold">{formatNumber(accueil.data.chiffres.evenements_a_venir)}</dd>
            </div>
          </dl>
        )}
      </section>

      <Etat requete={accueil}>
        {(d) => (
          <>
            {d.verset && (
              <figure className="rounded-(--radius-card) border border-border bg-surface p-6">
                <figcaption className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-primary">
                  <BookOpen className="size-4" aria-hidden /> Verset du jour · {formatDate(d.verset.date)}
                </figcaption>
                <blockquote className="text-lg leading-relaxed text-foreground">« {d.verset.texte} »</blockquote>
                <p className="mt-2 text-sm font-medium text-muted">{d.verset.reference}</p>
              </figure>
            )}

            <Section titre="Prochains événements" lien={{ to: "/evenements", label: "Tous les événements" }}>
              {d.evenements.length ? (
                <div className="grid gap-4 md:grid-cols-2">
                  {d.evenements.map((e) => (
                    <EvenementCarte key={e.code} e={e} />
                  ))}
                </div>
              ) : (
                <EmptyState title="Aucun événement publié pour le moment" />
              )}
            </Section>

            {d.mediatheque && d.mediatheque.length > 0 ? (
              <Section titre="Médiathèque" lien={{ to: "/mediatheque", label: "Tous les contenus" }}>
                <div className="grid gap-4 sm:grid-cols-3">
                  {d.mediatheque.map((m) => <CarteMedia key={m.slug} m={m} />)}
                </div>
              </Section>
            ) : d.predications?.length > 0 && (
              <Section titre="Dernières prédications" lien={{ to: "/predications", label: "Toutes les vidéos" }}>
                <div className="grid gap-4 sm:grid-cols-3">
                  {d.predications.map((v) => (
                    <Link key={v.id} to="/predications" className="overflow-hidden rounded-(--radius-card) border border-border bg-surface hover:shadow-md">
                      <img src={v.miniature} alt="" loading="lazy" className="aspect-video w-full object-cover" />
                      <p className="line-clamp-2 p-3 text-sm font-medium text-foreground">{v.titre}</p>
                    </Link>
                  ))}
                </div>
              </Section>
            )}

            {d.campagnes && d.campagnes.length > 0 && (
              <Section titre="Soutenir un projet" lien={{ to: "/campagnes", label: "Toutes les campagnes" }}>
                <div className="grid gap-4 sm:grid-cols-3">{d.campagnes.map((c) => <CarteCampagne key={c.slug} c={c} />)}</div>
              </Section>
            )}

            {d.formations.length > 0 && (
              <Section titre="Formations ouvertes" lien={{ to: "/formations", label: "Toutes les formations" }}>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                  {d.formations.map((f) => (
                    <Link key={f.slug} to={`/formations/${f.slug}`} className="rounded-(--radius-card) border border-border bg-surface p-4 hover:shadow-md">
                      <GraduationCap className="size-5 text-primary" aria-hidden />
                      <h3 className="mt-2 font-semibold text-foreground">{f.nom}</h3>
                      {f.prochaine_session && (
                        <p className="mt-1 text-sm text-muted">Début le {formatDate(f.prochaine_session.debut)}</p>
                      )}
                    </Link>
                  ))}
                </div>
              </Section>
            )}

            {d.pages.length > 0 && (
              <Section titre="Découvrir l'ABMCI" lien={{ to: "/decouvrir", label: "Tout voir" }}>
                <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                  {d.pages.map((p) => (
                    <Link key={p.slug} to={`/decouvrir/${p.slug}`} className="overflow-hidden rounded-(--radius-card) border border-border bg-surface hover:shadow-md">
                      {p.image && <img src={p.image} alt="" loading="lazy" className="h-36 w-full object-cover" />}
                      <div className="p-4">
                        <h3 className="font-semibold text-foreground">{p.titre}</h3>
                        {p.resume && <p className="mt-1 line-clamp-2 text-sm text-muted">{p.resume}</p>}
                      </div>
                    </Link>
                  ))}
                </div>
              </Section>
            )}

            <section className="rounded-(--radius-card) border border-border bg-surface p-6">
              <LiensApplication titre="Prières, dons, messagerie : tout Alliance Connect dans l'application" />
            </section>
          </>
        )}
      </Etat>
    </div>
  );
}
