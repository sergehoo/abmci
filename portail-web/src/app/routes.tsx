import type { RouteObject } from "react-router";
import { useRouteError } from "react-router";
import { seanceActive } from "@/features/salons/salle";
import { Layout } from "./Layout";
import { Introuvable } from "./Introuvable";

/** Fragment introuvable (nouvelle version publiée pendant la visite) : un seul rechargement, puis l'erreur normale. */
async function chargerOuRecharger<T>(charger: () => Promise<T>): Promise<T> {
  const cle = "portail-recharge-fragment";
  try {
    const m = await charger();
    try { sessionStorage.removeItem(cle); } catch { /* stockage indisponible */ }
    return m;
  } catch (e) {
    let deja = true;
    try { deja = sessionStorage.getItem(cle) === "1"; sessionStorage.setItem(cle, "1"); } catch { /* stockage indisponible */ }
    // pendant une séance de prière, jamais de rechargement automatique : la page affiche une erreur locale
    if (!deja && !seanceActive()) {
      window.location.reload();
      return new Promise<T>(() => undefined);
    }
    throw e;
  }
}

/** Erreur d'une page : affichée dans la mise en page du portail (la séance et le mini-lecteur continuent). */
function ErreurPage() {
  const erreur = useRouteError();
  const fragment = erreur instanceof Error && /dynamically imported module|Importing a module script failed/i.test(erreur.message);
  return (
    <div role="alert" className="mx-auto max-w-lg space-y-3 rounded-2xl border border-border bg-surface p-6 text-center">
      <p className="font-semibold">{fragment ? "Une nouvelle version du portail est disponible." : "Cette page n'a pas pu s'afficher."}</p>
      <p className="text-sm text-muted">{seanceActive() ? "Votre séance de prière continue ; rechargez après la séance." : "Rechargez la page pour continuer."}</p>
      <button type="button" className="h-10 rounded-lg bg-primary px-4 text-sm font-medium text-primary-fg"
        onClick={() => (!seanceActive() || window.confirm("Recharger maintenant vous fera quitter la séance. Continuer ?")) && window.location.reload()}>
        Recharger
      </button>
    </div>
  );
}

const page = (charger: () => Promise<{ default: React.ComponentType }>) => ({
  lazy: async () => ({ Component: (await chargerOuRecharger(charger)).default }),
  ErrorBoundary: ErreurPage,
});

export const routes: RouteObject[] = [
  // Projection de la Live Bible (écran de salle) : plein écran, sans menu, lien signé temporaire
  { path: "/projection/:jeton", ...page(() => import("@/features/salons/ProjectionPage")), HydrateFallback: () => null },
  {
    path: "/",
    Component: Layout,
    HydrateFallback: () => null,
    children: [
      { index: true, ...page(() => import("@/features/accueil/AccueilPage")) },
      { path: "evenements", ...page(() => import("@/features/evenements/EvenementsPage")) },
      { path: "evenements/:code", ...page(() => import("@/features/evenements/EvenementPage")) },
      { path: "assemblees", ...page(() => import("@/features/assemblees/AssembleesPage")) },
      { path: "assemblees/:id", ...page(() => import("@/features/assemblees/AssembleePage")) },
      { path: "formations", ...page(() => import("@/features/formations/FormationsPage")) },
      { path: "formations/:slug", ...page(() => import("@/features/formations/FormationPage")) },
      { path: "bible", ...page(() => import("@/features/bible/BiblePage")) },
      { path: "bible/recherche", ...page(() => import("@/features/bible/RecherchePage")) },
      { path: "bible/:version/:livre/:chapitre", ...page(() => import("@/features/bible/ChapitrePage")) },
      { path: "decouvrir", ...page(() => import("@/features/decouvrir/DecouvrirPage")) },
      { path: "decouvrir/:slug", ...page(() => import("@/features/decouvrir/PageDetail")) },
      { path: "eglise", ...page(() => import("@/features/eglise/EglisePage")) },
      { path: "eglise/:code", ...page(() => import("@/features/eglise/RubriquePage")) },
      { path: "i/:jeton", ...page(() => import("@/features/invitation/InvitationPage")) },
      { path: "invitation/:jeton", ...page(() => import("@/features/invitations/InvitationEvenementPage")) },
      { path: "presence/:code", ...page(() => import("@/features/invitations/PresencePage")) },
      // Lien permanent d'une publication (partage) : public sans compte, sinon espace membre
      { path: "p/:id", ...page(() => import("@/features/espace/PublicationPubliquePage")) },
      { path: "vision/:id", ...page(() => import("@/features/vision/ThemePage")) },
      { path: "connexion", ...page(() => import("@/features/espace/ConnexionPage")) },
      { path: "inscription", ...page(() => import("@/features/espace/InscriptionPage")) },
      { path: "mot-de-passe-oublie", ...page(() => import("@/features/espace/MotDePasseOubliePage")) },
      { path: "predications", ...page(() => import("@/features/predications/PredicationsPage")) },
      { path: "campagnes", ...page(() => import("@/features/campagnes/CampagnesPage")) },
      { path: "campagnes/:slug", ...page(() => import("@/features/campagnes/CampagnePage")) },
      { path: "mediatheque", ...page(() => import("@/features/mediatheque/MediathequePage")) },
      { path: "mediatheque/:slug", ...page(() => import("@/features/mediatheque/ContenuPage")) },
      { path: "emploi", ...page(() => import("@/features/emploi/EmploiPage")) },
      { path: "emploi/:id", ...page(() => import("@/features/emploi/OffrePage")) },
      { path: "annuaire", ...page(() => import("@/features/annuaire/AnnuairePage")) },
      { path: "annuaire/:slug", ...page(() => import("@/features/annuaire/FichePage")) },
      { path: "academy", ...page(() => import("@/features/academy/AcademyPage")) },
      { path: "academy/:slug", ...page(() => import("@/features/academy/CoursPage")) },
      { path: "academy/:slug/ressources/:id", ...page(() => import("@/features/academy/RessourcePage")) },
      { path: "academy/:slug/evaluations/:id", ...page(() => import("@/features/academy/EvaluationPage")) },
      {
        path: "espace",
        ...page(() => import("@/features/espace/EspaceLayout")),
        children: [
          { index: true, ...page(() => import("@/features/espace/EspacePage")) },
          { path: "fil", ...page(() => import("@/features/espace/FilPage")) },
          { path: "fil/:id", ...page(() => import("@/features/espace/PublicationPage")) },
          { path: "prieres", ...page(() => import("@/features/espace/PrieresPage")) },
          { path: "messages", ...page(() => import("@/features/espace/MessagesPage")) },
          { path: "messages/:id", ...page(() => import("@/features/espace/MessagesPage")) },
          { path: "dons", ...page(() => import("@/features/espace/DonsPage")) },
          { path: "entraide", ...page(() => import("@/features/espace/EntraidePage")) },
          { path: "rendez-vous", ...page(() => import("@/features/espace/RendezVousPage")) },
          { path: "parcours", ...page(() => import("@/features/espace/ParcoursPage")) },
          { path: "journal", ...page(() => import("@/features/espace/JournalPage")) },
          { path: "invitations", ...page(() => import("@/features/espace/InvitationsPage")) },
          { path: "salons", ...page(() => import("@/features/espace/SalonsPage")) },
          { path: "salons/:id", ...page(() => import("@/features/salons/SalonPage")) },
          { path: "solidarite", ...page(() => import("@/features/espace/SolidaritePage")) },
          { path: "benevolat", ...page(() => import("@/features/espace/BenevolatPage")) },
          { path: "emploi", ...page(() => import("@/features/espace/EmploiEspacePage")) },
          { path: "business", ...page(() => import("@/features/espace/BusinessEspacePage")) },
          { path: "billets", ...page(() => import("@/features/espace/BilletsPage")) },
          { path: "academy", ...page(() => import("@/features/espace/AcademyEspacePage")) },
          { path: "quiz", ...page(() => import("@/features/espace/QuizEspacePage")) },
          { path: "kids", ...page(() => import("@/features/espace/KidsEspacePage")) },
          { path: "mentorat", ...page(() => import("@/features/espace/MentoratEspacePage")) },
          { path: "assistant", ...page(() => import("@/features/espace/AssistantPage")) },
        ],
      },
      { path: "*", Component: Introuvable },
    ],
  },
];
