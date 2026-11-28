import { ArrowLeft, CalendarDays, ExternalLink, HandHeart, Mail, MapPin, Phone, PlayCircle, UserPlus } from "lucide-react";
import { useEffect } from "react";
import { Link, NavLink, useLocation, useParams } from "react-router";
import { Etat } from "@/components/Etat";
import { Partage } from "@/components/Partage";
import { Button } from "@/components/ui/button";
import { useTitre } from "@/lib/queries";
import { Blocs, iconeDe } from "./Blocs";
import { useContenuEglise } from "./EglisePage";
import type { ContenuEglise, RubriqueEglise } from "./types";

/** Module existant ouvert depuis une rubrique (aucune donnée recopiée). */
const MODULES: Record<string, { to: string; label: string; icone: typeof MapPin }[]> = {
  assemblees: [{ to: "/assemblees", label: "Voir la carte des assemblées", icone: MapPin }],
  evenements: [{ to: "/evenements", label: "Consulter l'agenda", icone: CalendarDays }],
  mediatheque: [{ to: "/predications", label: "Regarder les prédications", icone: PlayCircle }],
  pastorale: [{ to: "/espace/rendez-vous", label: "Rencontrer un pasteur", icone: HandHeart }],
  dons: [{ to: "/espace/dons", label: "Faire un don", icone: HandHeart }],
  inscription: [
    { to: "/inscription", label: "Créer mon compte", icone: UserPlus },
    { to: "/assemblees", label: "Trouver une assemblée", icone: MapPin },
    { to: "/espace/rendez-vous", label: "Rencontrer un pasteur", icone: HandHeart },
    { to: "/espace/dons", label: "Soutenir l'œuvre", icone: HandHeart },
  ],
};

function Specifique({ code, c }: { code: string; c: ContenuEglise }) {
  if (code === "dirigeants")
    return (
      <div className="space-y-6">
        {c.dirigeants.map((d) => (
          <article key={d.id} id={String(d.id)} className="grid scroll-mt-24 gap-5 rounded-(--radius-card) border border-border bg-surface p-5 sm:grid-cols-[180px_1fr]">
            {d.photo && <img src={d.photo} alt={`Portrait de ${d.nom}`} className="aspect-square w-full rounded-2xl object-cover" loading="lazy" />}
            <div className="space-y-3">
              <header>
                <h2 className="text-xl font-bold text-foreground">{d.nom}</h2>
                <p className="font-medium text-primary">{d.fonction}</p>
              </header>
              {d.resume && <p className="text-muted">{d.resume}</p>}
              <Blocs blocs={d.biographie} />
            </div>
          </article>
        ))}
      </div>
    );
  if (code === "ministeres")
    return (
      <div className="grid gap-4 sm:grid-cols-2">
        {c.ministeres.map((m) => (
          <article key={m.id} id={m.slug} className="scroll-mt-24 overflow-hidden rounded-(--radius-card) border border-border bg-surface">
            {m.image && <img src={m.image} alt="" className="h-40 w-full object-cover" loading="lazy" />}
            <div className="space-y-2 p-5">
              <h2 className="text-lg font-bold text-foreground">{m.nom}</h2>
              {m.accroche && <p className="text-sm font-medium text-primary">{m.accroche}</p>}
              <Blocs blocs={m.description} />
            </div>
          </article>
        ))}
      </div>
    );
  if (code === "contacts" && (c.contacts.email || c.contacts.telephone || c.contacts.adresse))
    return (
      <ul className="grid gap-3 sm:grid-cols-3">
        {c.contacts.adresse && (
          <li className="flex gap-2 rounded-(--radius-card) border border-border bg-surface p-4 text-sm">
            <MapPin className="size-4 shrink-0 text-primary" aria-hidden /> {c.contacts.adresse}
          </li>
        )}
        {c.contacts.telephone && (
          <li className="flex gap-2 rounded-(--radius-card) border border-border bg-surface p-4 text-sm">
            <Phone className="size-4 shrink-0 text-primary" aria-hidden />
            <a href={`tel:${c.contacts.telephone.replace(/\s/g, "")}`}>{c.contacts.telephone}</a>
          </li>
        )}
        {c.contacts.email && (
          <li className="flex gap-2 rounded-(--radius-card) border border-border bg-surface p-4 text-sm">
            <Mail className="size-4 shrink-0 text-primary" aria-hidden />
            <a href={`mailto:${c.contacts.email}`}>{c.contacts.email}</a>
          </li>
        )}
      </ul>
    );
  return null;
}

function Corps({ r, c }: { r: RubriqueEglise; c: ContenuEglise }) {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: "start" });
  }, [hash, r.code]);
  const Icone = iconeDe(r.icone);
  const actions = MODULES[r.module_lie] ?? [];
  return (
    <article className="min-w-0 space-y-8">
      <header className="space-y-3">
        <p className="flex items-center gap-2 text-sm font-semibold tracking-wide text-primary uppercase">
          <Icone className="size-4" aria-hidden /> Connais ton Église
        </p>
        <h1 className="text-3xl font-bold text-foreground sm:text-4xl">{r.titre}</h1>
        {r.sous_titre && <p className="text-lg text-muted">{r.sous_titre}</p>}
      </header>
      {r.image && <img src={r.image} alt="" className="max-h-80 w-full rounded-[1.5rem] object-cover" />}
      <Blocs blocs={r.introduction} />
      {(actions.length > 0 || r.lien_externe) && (
        <div className="flex flex-wrap gap-2">
          {actions.map((a) => (
            <Button key={a.to + a.label} asChild variant={a === actions[0] ? "primary" : "outline"}>
              <Link to={a.to}>
                <a.icone /> {a.label}
              </Link>
            </Button>
          ))}
          {r.lien_externe && (
            <Button asChild variant="outline">
              <a href={r.lien_externe} target="_blank" rel="noopener noreferrer">
                <ExternalLink /> {r.libelle_lien || "Site officiel"}
              </a>
            </Button>
          )}
        </div>
      )}
      <Specifique code={r.code} c={c} />
      {r.articles.length > 0 && (
        <div className="space-y-4">
          {r.code === "doctrine" && (
            <nav aria-label="Articles de foi" className="flex flex-wrap gap-2">
              {r.articles.map((a, i) => (
                <a key={a.slug} href={`#${a.slug}`} className="rounded-full border border-border px-3 py-1 text-sm text-muted hover:border-primary hover:text-primary">
                  {i + 1}. {a.titre}
                </a>
              ))}
            </nav>
          )}
          {r.articles.map((a, i) => (
            <section key={a.id} id={a.slug} className="scroll-mt-24 space-y-3 rounded-(--radius-card) border border-border bg-surface p-5 sm:p-6">
              <h2 className="text-xl font-bold text-foreground">
                {r.code === "doctrine" && <span className="mr-2 text-primary">{i + 1}.</span>}
                {a.titre}
              </h2>
              {a.image && <img src={a.image} alt="" className="max-h-72 w-full rounded-xl object-cover" loading="lazy" />}
              <Blocs blocs={a.blocs} />
            </section>
          ))}
        </div>
      )}
      <Partage titre={`${r.titre} — ABMCI`} chemin={`/eglise/${r.code}`} />
    </article>
  );
}

export default function RubriquePage() {
  const { code = "" } = useParams();
  const requete = useContenuEglise();
  const rubrique = requete.data?.rubriques.find((r) => r.code === code);
  useTitre(rubrique ? `${rubrique.titre} — Connais ton Église` : "Connais ton Église");
  return (
    <div className="space-y-6">
      <Link to="/eglise" className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
        <ArrowLeft className="size-4" aria-hidden /> Connais ton Église
      </Link>
      <Etat requete={requete}>
        {(c) => {
          const r = c.rubriques.find((x) => x.code === code);
          if (!r) return <p className="text-muted">Cette rubrique n'existe pas ou n'est plus publiée.</p>;
          return (
            <div className="grid gap-8 lg:grid-cols-[230px_1fr]">
              <nav aria-label="Rubriques" className="hidden lg:block">
                <ul className="sticky top-24 space-y-1">
                  {c.rubriques.map((x) => (
                    <li key={x.code}>
                      <NavLink
                        to={`/eglise/${x.code}`}
                        className={({ isActive }) =>
                          `block rounded-lg px-3 py-2 text-sm ${isActive ? "bg-accent font-medium text-primary" : "text-muted hover:bg-surface-muted hover:text-foreground"}`
                        }
                      >
                        {x.titre}
                      </NavLink>
                    </li>
                  ))}
                </ul>
              </nav>
              <Corps r={r} c={c} />
            </div>
          );
        }}
      </Etat>
    </div>
  );
}
