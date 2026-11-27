import type { RouteObject } from "react-router";
import { Layout } from "./Layout";
import { Introuvable } from "./Introuvable";

const page = (charger: () => Promise<{ default: React.ComponentType }>) => ({
  lazy: async () => ({ Component: (await charger()).default }),
});

export const routes: RouteObject[] = [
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
      { path: "bible/:version/:livre/:chapitre", ...page(() => import("@/features/bible/ChapitrePage")) },
      { path: "decouvrir", ...page(() => import("@/features/decouvrir/DecouvrirPage")) },
      { path: "decouvrir/:slug", ...page(() => import("@/features/decouvrir/PageDetail")) },
      { path: "i/:jeton", ...page(() => import("@/features/invitation/InvitationPage")) },
      { path: "connexion", ...page(() => import("@/features/espace/ConnexionPage")) },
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
          { path: "prieres", ...page(() => import("@/features/espace/PrieresPage")) },
          { path: "messages", ...page(() => import("@/features/espace/MessagesPage")) },
          { path: "messages/:id", ...page(() => import("@/features/espace/MessagesPage")) },
          { path: "dons", ...page(() => import("@/features/espace/DonsPage")) },
          { path: "entraide", ...page(() => import("@/features/espace/EntraidePage")) },
          { path: "rendez-vous", ...page(() => import("@/features/espace/RendezVousPage")) },
          { path: "parcours", ...page(() => import("@/features/espace/ParcoursPage")) },
          { path: "journal", ...page(() => import("@/features/espace/JournalPage")) },
          { path: "salons", ...page(() => import("@/features/espace/SalonsPage")) },
          { path: "solidarite", ...page(() => import("@/features/espace/SolidaritePage")) },
          { path: "benevolat", ...page(() => import("@/features/espace/BenevolatPage")) },
          { path: "emploi", ...page(() => import("@/features/espace/EmploiEspacePage")) },
          { path: "business", ...page(() => import("@/features/espace/BusinessEspacePage")) },
          { path: "billets", ...page(() => import("@/features/espace/BilletsPage")) },
          { path: "academy", ...page(() => import("@/features/espace/AcademyEspacePage")) },
          { path: "quiz", ...page(() => import("@/features/espace/QuizEspacePage")) },
        ],
      },
      { path: "*", Component: Introuvable },
    ],
  },
];
