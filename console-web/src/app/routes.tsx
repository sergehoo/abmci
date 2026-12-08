import { Loader2 } from "lucide-react";
import { Link, type RouteObject } from "react-router";
import { AppShell } from "@/components/layout/AppShell";
import { RequireSession } from "@/features/auth/RequireSession";
import { useSession } from "@/features/auth/session";

function Shell() {
  const { data } = useSession();
  return data ? <AppShell session={data} /> : null; // RequireSession garantit la session
}

function NotFound() {
  return (
    <div className="mx-auto max-w-md py-16 text-center">
      <h1 className="text-lg font-semibold">Page introuvable</h1>
      <p className="mt-2 text-sm text-muted">Cette page n'existe pas ou n'a pas encore été migrée.</p>
      <Link to="/" className="mt-4 inline-block text-sm text-primary underline-offset-2 hover:underline">
        Retour au tableau de bord
      </Link>
    </div>
  );
}

function Chargement() {
  return (
    <div className="grid h-full place-items-center" aria-busy="true">
      <Loader2 className="size-6 animate-spin text-subtle" aria-label="Chargement" />
    </div>
  );
}

export const routes: RouteObject[] = [
  {
    HydrateFallback: Chargement, // affiché pendant le chargement d'une page à la demande
    children: [
      // Pages chargées à la demande : le formulaire (zod) et le tableau de bord ne pèsent que lorsqu'ils servent
      { path: "/connexion", lazy: () => import("@/features/auth/LoginPage").then((m) => ({ Component: m.LoginPage })) },
      {
        element: <RequireSession />,
        children: [
          {
            element: <Shell />,
            children: [
              {
                index: true,
                lazy: () => import("@/features/dashboard/DashboardPage").then((m) => ({ Component: m.DashboardPage })),
              },
              { path: "fideles", lazy: () => import("@/features/fideles/FidelesListPage").then((m) => ({ Component: m.FidelesListPage })) },
              {
                path: "fideles/corbeille",
                lazy: () => import("@/features/fideles/FidelesListPage").then((m) => ({ Component: () => <m.FidelesListPage corbeille /> })),
              },
              { path: "fideles/rattachements", lazy: () => import("@/features/alliance/RattachementsPage").then((m) => ({ Component: m.RattachementsPage })) },
              { path: "fideles/doublons", lazy: () => import("@/features/alliance/DoublonsPage").then((m) => ({ Component: m.DoublonsPage })) },
              { path: "fideles/verifier-carte", lazy: () => import("@/features/alliance/VerifierCartePage").then((m) => ({ Component: m.VerifierCartePage })) },
              { path: "communaute/signalements", lazy: () => import("@/features/communaute/ModerationPages").then((m) => ({ Component: m.SignalementsPage })) },
              { path: "communaute/publications", lazy: () => import("@/features/communaute/ModerationPages").then((m) => ({ Component: m.PublicationsPage })) },
              { path: "communaute/groupes", lazy: () => import("@/features/communaute/GroupesPage").then((m) => ({ Component: m.GroupesPage })) },
              { path: "fideles/nouveau", lazy: () => import("@/features/fideles/FideleFormPage").then((m) => ({ Component: m.FideleFormPage })) },
              { path: "fideles/:id", lazy: () => import("@/features/fideles/FidelePage").then((m) => ({ Component: m.FidelePage })) },
              { path: "fideles/:id/modifier", lazy: () => import("@/features/fideles/FideleFormPage").then((m) => ({ Component: m.FideleFormPage })) },
              {
                path: "organisation/assemblees",
                lazy: () => import("@/features/organisation/AssembleesPage").then((m) => ({ Component: m.AssembleesPage })),
              },
              { path: "parametres/roles", lazy: () => import("@/features/parametres/RolesPage").then((m) => ({ Component: m.RolesPage })) },
              {
                path: "parametres/attributions",
                lazy: () => import("@/features/parametres/AttributionsPage").then((m) => ({ Component: m.AttributionsPage })),
              },
              { path: "parametres/fonctionnalites", lazy: () => import("@/features/parametres/FlagsPage").then((m) => ({ Component: m.FlagsPage })) },
              { path: "pastorale/rendez-vous", lazy: () => import("@/features/pastorale/RendezVousPage").then((m) => ({ Component: m.RendezVousPage })) },
              { path: "pastorale/disponibilites", lazy: () => import("@/features/pastorale/DisponibilitesPage").then((m) => ({ Component: m.DisponibilitesPage })) },
              { path: "solidarite", lazy: () => import("@/features/solidarite/DemandesPage").then((m) => ({ Component: m.DemandesPage })) },
              { path: "solidarite/benevolat", lazy: () => import("@/features/solidarite/BenevolatPage").then((m) => ({ Component: m.BenevolatPage })) },
              { path: "finances/campagnes", lazy: () => import("@/features/finances/CampagnesPage").then((m) => ({ Component: m.CampagnesPage })) },
              { path: "finances/dons", lazy: () => import("@/features/finances/DonsPage").then((m) => ({ Component: m.DonsPage })) },
              { path: "vision/themes", lazy: () => import("@/features/vision/ThemesPage").then((m) => ({ Component: m.VisionThemesPage })) },
              { path: "vision/parole", lazy: () => import("@/features/vision/ParolePage").then((m) => ({ Component: m.VisionParolePage })) },
              { path: "vision/temps-forts", lazy: () => import("@/features/vision/AgendaReferentielPages").then((m) => ({ Component: m.VisionTempsFortsPage })) },
              { path: "vision/referentiel", lazy: () => import("@/features/vision/AgendaReferentielPages").then((m) => ({ Component: m.VisionReferentielPage })) },
              { path: "mediatheque/plans", lazy: () => import("@/features/mediatheque/PlansPage").then((m) => ({ Component: m.PlansPage })) },
              { path: "mediatheque/bible", lazy: () => import("@/features/mediatheque/BiblePage").then((m) => ({ Component: m.BiblePage })) },
              { path: "mediatheque/predications", lazy: () => import("@/features/ia/PredicationsPage").then((m) => ({ Component: m.PredicationsPage })) },
              { path: "evenements/salons", lazy: () => import("@/features/evenements/SalonsPage").then((m) => ({ Component: m.SalonsPage })) },
              { path: "evenements/billetterie", lazy: () => import("@/features/evenements/BilletteriePage").then((m) => ({ Component: m.BilletteriePage })) },
              { path: "emploi/offres", lazy: () => import("@/features/emploi/ModerationPages").then((m) => ({ Component: m.OffresEmploiPage })) },
              { path: "emploi/annuaire", lazy: () => import("@/features/emploi/ModerationPages").then((m) => ({ Component: m.AnnuaireBusinessPage })) },
              { path: "emploi/competences", lazy: () => import("@/features/emploi/ModerationPages").then((m) => ({ Component: m.CompetencesPage })) },
              { path: "mediatheque", lazy: () => import("@/features/mediatheque/MediathequePage").then((m) => ({ Component: m.MediathequePage })) },
              { path: "communication/parametres", lazy: () => import("@/features/communication/ParametresPortailPage").then((m) => ({ Component: m.ParametresPortailPage })) },
              { path: "communication/pages", lazy: () => import("@/features/communication/PagesPortailPage").then((m) => ({ Component: m.PagesPortailPage })) },
              { path: "communication/eglise", lazy: () => import("@/features/communication/ConnaisEglisePage").then((m) => ({ Component: m.ConnaisEglisePage })) },
              { path: "parametres/mobile", lazy: () => import("@/features/parametres/MobilePage").then((m) => ({ Component: m.MobilePage })) },
              { path: "parametres/journal", lazy: () => import("@/features/parametres/JournalPage").then((m) => ({ Component: m.JournalPage })) },
              { path: "evenements", lazy: () => import("@/features/evenements/EvenementsPage").then((m) => ({ Component: m.EvenementsPage })) },
              { path: "evenements/nouveau", lazy: () => import("@/features/evenements/EvenementFormPage").then((m) => ({ Component: m.EvenementFormPage })) },
              { path: "evenements/:id", lazy: () => import("@/features/evenements/EvenementPage").then((m) => ({ Component: m.EvenementPage })) },
              { path: "evenements/:id/modifier", lazy: () => import("@/features/evenements/EvenementFormPage").then((m) => ({ Component: m.EvenementFormPage })) },
              { path: "formations", lazy: () => import("@/features/formations/FormationsPage").then((m) => ({ Component: m.FormationsPage })) },
              { path: "formations/academy", lazy: () => import("@/features/formations/AcademyPage").then((m) => ({ Component: m.AcademyPage })) },
              { path: "formations/quiz", lazy: () => import("@/features/formations/QuizPage").then((m) => ({ Component: m.QuizPage })) },
              { path: "formations/kids", lazy: () => import("@/features/formations/KidsPage").then((m) => ({ Component: m.KidsPage })) },
              { path: "pastorale/mentorat", lazy: () => import("@/features/pastorale/MentoratPage").then((m) => ({ Component: m.MentoratPage })) },
              { path: "pastorale/plans-lecture", lazy: () => import("@/features/pastorale/PlansValidationPage").then((m) => ({ Component: m.PlansValidationPage })) },
              { path: "ia/copilote", lazy: () => import("@/features/ia/IaPages").then((m) => ({ Component: m.CopilotePage })) },
              { path: "ia/consommation", lazy: () => import("@/features/ia/IaPages").then((m) => ({ Component: m.ConsommationPage })) },
              { path: "formations/:id", lazy: () => import("@/features/formations/FormationPage").then((m) => ({ Component: m.FormationPage })) },
              { path: "formations/sessions/:id", lazy: () => import("@/features/formations/SessionPage").then((m) => ({ Component: m.SessionPage })) },
              { path: "pastorale/besoins", lazy: () => import("@/features/pastorale/BesoinsPage").then((m) => ({ Component: m.BesoinsPage })) },
              { path: "pastorale/prieres", lazy: () => import("@/features/pastorale/PrieresPage").then((m) => ({ Component: m.PrieresPage })) },
              { path: "pastorale/eden", lazy: () => import("@/features/pastorale/EdenPage").then((m) => ({ Component: m.EdenPage })) },
              { path: "rapports", lazy: () => import("@/features/rapports/RapportsPage").then((m) => ({ Component: m.RapportsPage })) },
              { path: "*", element: <NotFound /> },
            ],
          },
        ],
      },
    ],
  },
];
