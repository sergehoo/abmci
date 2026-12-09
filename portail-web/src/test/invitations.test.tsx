import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { routes } from "@/app/routes";
import { mockApi, renderRoutes } from "./utils";

const invitation = (statut = "en_attente") => ({
  id: 4, statut, statut_libelle: statut, peut_repondre: true, envoyee_le: "2026-12-10T09:00:00Z", repondu_le: null, titre: "Invitation · Convention",
  message: "Bonjour Paul, venez à la Convention.", versets: [{ reference: "Jean 4:35", texte: "Levez les yeux" }], organisateur: "ABMCI Cocody", acces: "public",
  partage_autorise: true, inscrit: statut === "acceptee", present: false, termine: false,
  evenement: { id: 9, code: "EV42", titre: "Convention de la moisson", date_debut: "2026-12-20T09:00:00Z", date_fin: "2026-12-20T12:00:00Z", lieu: "Cathédrale", assemblee: "ABMCI Cocody", type: null, image: null, date: "dimanche 20 décembre 2026", heure: "09:00", public: false },
  itineraire: "https://maps.example", calendrier_google: "https://calendar.example", lien_medias: "", partage: null,
  invite: { prenom: "Paul", nom: "Kra", desinscrit: false }, rappels_actifs: true, expire_le: "2026-12-27T12:00:00Z", pass_disponible: statut === "acceptee",
});

describe("Invitation d'un invité externe (sans compte)", () => {
  it("ouvrir le lien n'enregistre aucune réponse ; la confirmation explicite l'envoie", async () => {
    const posts: { url: string; body: unknown }[] = [];
    mockApi((url, init) => {
      if (init?.method === "POST") posts.push({ url, body: init.body ? JSON.parse(String(init.body)) : null });
      if (url.includes("/reponse/")) return { body: invitation("acceptee") };
      if (url.includes("/vue/")) return { status: 204 };
      if (url.includes("/invitations/publique/")) return { body: invitation() };
      return undefined;
    });
    renderRoutes(routes, "/invitation/jeton-test?choix=acceptee");
    expect(await screen.findByText("Convention de la moisson")).toBeInTheDocument();
    expect(screen.getByText("« Levez les yeux »")).toBeInTheDocument();
    await waitFor(() => expect(posts.map((p) => p.url.split("/").slice(-2)[0])).toEqual(["vue"]));
    expect(posts.some((p) => p.url.includes("/reponse/"))).toBe(false);  // aucune réponse à l'ouverture
    expect(localStorage.getItem("abmci.invitation.EV42")).toBe("jeton-test");
    await userEvent.click(screen.getByRole("button", { name: "Confirmer ma réponse" }));
    await waitFor(() => expect(posts.find((p) => p.url.includes("/reponse/"))?.body).toEqual({ statut: "acceptee" }));
    expect(await screen.findByRole("link", { name: /Mon pass d'entrée/ })).toHaveAttribute("href", "/api/v2/invitations/publique/jeton-test/pass.pdf");
  });

  it("pointage web : code reçu par e-mail puis présence confirmée", async () => {
    localStorage.clear();
    mockApi((url, init) => {
      if (url.endsWith("/presence-web/EV42/")) return { body: { evenement: { code: "EV42", titre: "Convention de la moisson", lieu: "Cathédrale", date: "dimanche 20 décembre", heure: "09:00", assemblee: null, image: null }, pointage: "ouvert", ouverture: "2026-12-20T08:45:00Z", fermeture: "2026-12-20T18:00:00Z", qr_dynamique: false, sans_invitation: true, application: "" } };
      if (url.endsWith("/code/")) return { body: { detail: "ok" } };
      if (url.endsWith("/confirmer/")) {
        expect(JSON.parse(String(init?.body))).toMatchObject({ email: "paul@exemple.org", code: "123456" });
        return { body: { type: "externe", nom: "Paul Kra", deja: false, pointe_le: "2026-12-20T09:01:00Z", evenement: "Convention de la moisson" } };
      }
      return undefined;
    });
    renderRoutes(routes, "/presence/EV42");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Adresse e-mail"), "paul@exemple.org");
    await user.click(screen.getByRole("button", { name: "Recevoir un code" }));
    await user.type(await screen.findByLabelText("Code reçu par e-mail"), "123456");
    await user.click(screen.getByRole("button", { name: "Confirmer ma présence" }));
    expect(await screen.findByText("Présence confirmée")).toBeInTheDocument();
  });
});
