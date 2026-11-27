"""Copilote administratif (INN-30) : questions en langage naturel sur les données que la personne est déjà
autorisée à consulter, rapports, synthèses et brouillons de communication.

Les outils s'exécutent avec les droits RBAC de la personne (request.grants) et ne renvoient que des agrégats
(jamais de liste nominative) ; le copilote ne modifie rien et n'envoie rien."""
import json
from datetime import timedelta
from types import SimpleNamespace

from django.utils import timezone

from . import client as ia

MAX_TOURS_OUTILS = 5

SYSTEME = """Tu es le copilote administratif de la console Alliance Connect de l'ABMCI (Église évangélique de Côte \
d'Ivoire). Tu aides les responsables à comprendre leurs données, à préparer des rapports et à rédiger des \
communications.

Règles :
- Pour toute donnée chiffrée, appelle d'abord un outil ; n'invente aucun chiffre. Indique la période et le \
périmètre (assemblées) des chiffres donnés.
- Les outils respectent les droits de la personne : si un outil répond « non autorisé », dis-le simplement.
- Tu n'as accès à aucune donnée nominative et tu ne modifies rien : tu proposes, la personne décide.
- Pour une communication (annonce, message, compte rendu), rédige un brouillon prêt à relire, sans inventer \
de faits ; signale les informations à compléter entre crochets.
- Réponds en français, de façon structurée et concise (titres courts, listes ou tableaux simples en Markdown)."""


def _outil(nom, description, proprietes, requis):
    return {"name": nom, "description": description, "strict": True,
            "input_schema": {"type": "object", "additionalProperties": False, "required": requis, "properties": proprietes}}


OUTILS = [
    _outil("tableau_de_bord", "Indicateurs clés et alertes du tableau de bord (effectifs, nouveaux, dons, prières, "
           "rendez-vous, événements…) sur une période.",
           {"periode_jours": {"type": "integer", "enum": [7, 30, 90, 365]}}, ["periode_jours"]),
    _outil("rapport_assemblees", "Rapport d'activité par assemblée entre deux dates (au plus un an) : fidèles, "
           "nouveaux, transferts, événements, participations, présences, formations, prières, dons.",
           {"debut": {"type": "string", "format": "date"}, "fin": {"type": "string", "format": "date"}}, ["debut", "fin"]),
    _outil("evenements_a_venir", "Événements à venir des assemblées autorisées (titre, date, lieu, inscrits).",
           {"jours": {"type": "integer", "enum": [7, 30, 90]}}, ["jours"]),
    _outil("elements_a_traiter", "Nombre d'éléments en attente par module (modération, validations, demandes).",
           {}, []),
]


class Outils:
    def __init__(self, request):
        self.request = request
        self.g = request.grants
        self.utilises = []

    def executer(self, nom, entree):
        self.utilises.append(nom)
        try:
            return json.dumps(getattr(self, nom)(**entree), ensure_ascii=False, default=str)
        except PermissionError as e:
            return f"Non autorisé : {e}"
        except (ValueError, TypeError) as e:
            return f"Erreur : {e}"

    def tableau_de_bord(self, periode_jours):
        if not self.g.has("dashboard.view"):
            raise PermissionError("tableau de bord")
        from console.dashboard import Dashboard
        d = Dashboard(self.g, periode_jours)
        return {"periode_jours": periode_jours,
                "indicateurs": [{k: v for k, v in x.items() if k in ("label", "value", "previous")} for x in d.kpis()],
                "alertes": [{k: v for k, v in a.items() if k in ("label", "level", "count", "message", "title")}
                            for a in d.alerts()]}

    def rapport_assemblees(self, debut, fin):
        if not self.g.has("rapports.view"):
            raise PermissionError("rapports")
        from console.rapports import RapportAssembleesView
        faux = SimpleNamespace(grants=self.g, query_params={"debut": debut, "fin": fin})
        try:
            r = RapportAssembleesView().calculer(faux)
        except Exception as e:  # période invalide
            raise ValueError(getattr(e, "detail", str(e)))
        colonnes = {c["code"]: c["label"] for c in r["colonnes"]}
        return {"debut": r["debut"], "fin": r["fin"], "colonnes": colonnes,
                "lignes": [{"assemblee": l["eglise"]["name"], **{colonnes[k]: v for k, v in l.items() if k in colonnes}}
                           for l in r["lignes"]][:80],
                "totaux": {colonnes[k]: v for k, v in r["totaux"].items()}}

    def evenements_a_venir(self, jours):
        if not self.g.has("evenements.view"):
            raise PermissionError("événements")
        from django.db.models import Count
        from event.models import Evenement
        maintenant = timezone.now()
        qs = (self.g.filter(Evenement.objects.all(), "evenements.view")
              .filter(date_debut__gte=maintenant, date_debut__lte=maintenant + timedelta(days=jours))
              .select_related("eglise").annotate(inscrits=Count("participationevenement")).order_by("date_debut")[:40])
        return [{"titre": e.titre, "debut": timezone.localtime(e.date_debut).strftime("%d/%m/%Y %H:%M"), "lieu": e.lieu,
                 "assemblee": e.eglise.name if e.eglise_id else "National", "inscrits": e.inscrits} for e in qs]

    def elements_a_traiter(self):
        g, r = self.g, {}
        if g.has("solidarite.view"):
            from solidarite.models import DemandeAide
            r["demandes_aide_deposees"] = g.filter(DemandeAide.objects.filter(statut="deposee"), "solidarite.view").count()
        if g.has("pastorale.view"):
            from mentorat.models import Demande
            from pastorale.models import RendezVous
            r["rendez_vous_demandes"] = g.filter(RendezVous.objects.filter(statut="demande"), "pastorale.view").count()
            r["demandes_mentorat"] = g.filter(Demande.objects.filter(statut="nouvelle"), "pastorale.view").count()
        if g.has("emploi_business.view"):
            from business.models import Entreprise
            from emploi.models import Offre
            r["offres_emploi_a_moderer"] = Offre.objects.filter(statut="moderation").count()
            r["fiches_business_a_verifier"] = Entreprise.objects.filter(statut="verification").count()
        if g.has("formation.manage"):
            from kids.models import Contenu
            from quiz.models import Question
            r["questions_quiz_a_valider"] = Question.objects.filter(statut="proposee").count()
            r["contenus_kids_a_valider"] = Contenu.objects.filter(statut="propose").count()
        if g.has("finances.view"):
            from billetterie.models import Commande
            r["commandes_billets_a_rembourser"] = Commande.objects.filter(statut="a_rembourser").count()
        return r or {"information": "Aucun module de suivi autorisé pour ce compte."}


def repondre(request, historique, question):
    """historique : [{"role": "user"|"assistant", "texte": …}] (côté client) ; renvoie (texte, outils utilisés)."""
    messages = [{"role": m["role"], "content": m["texte"]} for m in historique[-12:]
                if m.get("role") in ("user", "assistant") and m.get("texte")]
    # La date (contenu variable) va dans la question, après le préfixe stable mis en cache (système + outils)
    messages.append({"role": "user", "content": f"(Date du jour : {timezone.localdate().isoformat()})\n{question}"})
    systeme = [{"type": "text", "text": SYSTEME}]
    outils = Outils(request)
    reponse = None
    for _ in range(MAX_TOURS_OUTILS + 1):
        reponse = ia.appeler("copilote", request.user, system=systeme, messages=messages, tools=OUTILS, effort_defaut="medium",
                             max_tokens=8000)
        if reponse.stop_reason != "tool_use":
            break
        messages.append({"role": "assistant", "content": reponse.content})
        messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": b.id, "content": outils.executer(b.name, b.input)}
            for b in reponse.content if getattr(b, "type", "") == "tool_use"]})
    if reponse.stop_reason == "refusal":
        return "Je ne peux pas traiter cette demande.", outils.utilises
    return ia.texte(reponse) or "Je n'ai pas pu formuler de réponse.", outils.utilises
