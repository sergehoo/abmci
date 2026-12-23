"""Console : onglet « Invitations et mobilisation » d'un événement, accueil (pass), paramètres et modèles.

Droits : consulter = `evenements.view` (périmètre de l'événement) ; préparer, envoyer, relancer, pointer =
`evenements.update` sur l'assemblée de l'événement (national pour un événement national) ; export =
`evenements.export`. Les coordonnées des invités externes ne sont visibles que dans les campagnes gérables.
"""
import csv
import io
import re
import unicodedata

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.exceptions import PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from console.evenements import EvenementBase
from console.listes import ConsolePagination, export_csv, tracer
from console.views import ConsoleAPIView

from . import ciblage, liens, pointage, services, spirituel
from .models import (CampagneInvitation, CibleInvitation, EnvoiInvitation, InviteExterne, Invitation, ModeleMessage,
                     ParametresMobilisation, PresenceExterne)

S = Invitation.Statut
IMPORT_MAX_LIGNES = 2000
IMPORT_MAX_OCTETS = 2 * 1024 * 1024
COLONNES = {
    "prenom": ("prenom", "first name", "firstname", "given name"),
    "nom": ("nom", "last name", "lastname", "name", "surname", "nom de famille"),
    "email": ("email", "e-mail", "courriel", "mail", "adresse e-mail", "adresse email"),
    "telephone": ("telephone", "tel", "phone", "mobile", "portable", "numero"),
    "organisation": ("organisation", "organization", "entreprise", "structure", "eglise", "societe", "institution"),
}


def _liste(erreurs):
    """Erreurs au format DRF (liste par champ), lues champ par champ par la console."""
    return {k: v if isinstance(v, list) else [str(v)] for k, v in erreurs.items()}


def _sans_accents(t):
    return "".join(c for c in unicodedata.normalize("NFD", str(t or "").strip().lower()) if unicodedata.category(c) != "Mn")


def _entiers(valeur, minimum, maximum, champ):
    if valeur is None:
        return None
    if not isinstance(valeur, list) or any(not str(v).lstrip("-").replace(".", "", 1).isdigit() for v in valeur):
        raise ValidationError({champ: "Liste de nombres attendue."})
    nombres = sorted({float(v) if "." in str(v) else int(v) for v in valeur})
    if any(n < minimum or n > maximum for n in nombres) or len(nombres) > 8:
        raise ValidationError({champ: f"Valeurs de {minimum} à {maximum} (8 au plus)."})
    return nombres


def _ref_cible(c):
    return {"type": c.type, "id": c.objet_id, "libelle": c.libelle}


def kpis(campagne):
    from event.models import ParticipationEvenement
    ev = campagne.evenement
    qs = campagne.invitations.all()
    envoyees = qs.filter(envoyee_le__isnull=False).exclude(statut=S.ANNULEE)

    def compter(sous):
        d = dict(sous.values_list("statut").annotate(n=Count("id")))
        return {s: d.get(s, 0) for s in (S.EN_ATTENTE, S.ACCEPTEE, S.PEUT_ETRE, S.DECLINEE)}

    membres, externes = envoyees.filter(fidele__isnull=False), envoyees.filter(fidele__isnull=True)
    presents_m = ParticipationEvenement.objects.filter(evenement=ev, qr_code_scanned=True,
                                                       fidele_id__in=membres.values("fidele_id")).count()
    inscrits_m = ParticipationEvenement.objects.filter(evenement=ev, fidele_id__in=membres.values("fidele_id")).count()
    presents_x = PresenceExterne.objects.filter(evenement=ev, externe_id__in=externes.values("externe_id")).count()
    total = envoyees.count()
    c = compter(envoyees)
    presents = presents_m + presents_x
    repondu = c[S.ACCEPTEE] + c[S.PEUT_ETRE] + c[S.DECLINEE]
    par_canal = {}
    for canal, statut_envoi, n in (EnvoiInvitation.objects.filter(invitation__campagne=campagne)
                                   .values_list("canal", "statut").annotate(n=Count("id"))):
        par_canal.setdefault(canal, {})[statut_envoi] = n
    pct = (lambda n: round(100 * n / total, 1) if total else None)  # noqa: E731
    return {
        "invites": total, "a_envoyer": qs.filter(envoyee_le__isnull=True).exclude(statut=S.ANNULEE).count(),
        "acceptes": c[S.ACCEPTEE], "peut_etre": c[S.PEUT_ETRE], "declines": c[S.DECLINEE],
        "sans_reponse": c[S.EN_ATTENTE], "annulees": qs.filter(statut=S.ANNULEE).count(),
        "inscrits": inscrits_m + compter(externes)[S.ACCEPTEE],  # membres inscrits + externes ayant accepté
        "presents": presents, "vues": envoyees.filter(vue_le__isnull=False).count(),
        "taux_reponse": pct(repondu), "taux_mobilisation": pct(c[S.ACCEPTEE]), "taux_participation": pct(presents),
        "membres": {"invites": membres.count(), **compter(membres), "presents": presents_m, "inscrits": inscrits_m},
        "externes": {"invites": externes.count(), **compter(externes), "presents": presents_x},
        "envois": {
            "push": {"envoyes": par_canal.get("push", {}).get("envoye", 0), "echecs": par_canal.get("push", {}).get("echec", 0),
                     "prevus": par_canal.get("push", {}).get("prevu", 0)},
            "email": {"envoyes": par_canal.get("email", {}).get("envoye", 0), "echecs": par_canal.get("email", {}).get("echec", 0),
                      "prevus": par_canal.get("email", {}).get("prevu", 0)},
        },
    }


def presenter_campagne(campagne, ev, droits):
    params = ParametresMobilisation.courant()
    c = campagne
    data = {
        "existe": c.pk is not None, "statut": c.statut, "acces": c.acces, "envoi": c.envoi, "envoi_le": c.envoi_le,
        "organisateur": c.organisateur, "organisateur_defaut": ev.eglise.name if ev.eglise_id else "L'ABMCI",
        "modele": c.modele_id, "titre": c.titre, "message": c.message, "exhortation_ia": c.exhortation_ia,
        "versets": c.versets or [], "partage_autorise": c.partage_autorise,
        "relances_sans_reponse": c.relances_sans_reponse, "rappels_acceptes": c.rappels_acceptes,
        "relances_peut_etre": c.relances_peut_etre, "remerciement": c.remerciement,
        "message_remerciement": c.message_remerciement, "lien_medias": c.lien_medias,
        "valide_le": c.valide_le, "envoyee_le": c.envoyee_le, "annulee_le": c.annulee_le,
        "cibles": [_ref_cible(x) for x in c.cibles.all()] if c.pk else [],
        "generaux": {"relances_sans_reponse": params.relances_sans_reponse, "rappels_acceptes": params.rappels_acceptes,
                     "relances_peut_etre": params.relances_peut_etre, "remerciement": params.remerciement},
        "apercu_notification": {"titre": spirituel.titre_notification(c) if c.pk or c.titre else "",
                                "message": spirituel.message(c) if c.message else ""},
        # Valeurs réelles des variables, pour l'aperçu en cours de saisie (mêmes formats que l'envoi)
        "valeurs": {k: v for k, v in spirituel.valeurs(c).items() if k in ("evenement", "date", "heure", "lieu", "assemblee")},
        "evenement_public": ev.public or bool(ev.parent_id and ev.parent.public),
        "droits": droits,
    }
    data["kpis"] = kpis(c) if c.pk else None
    return data


class Base(EvenementBase):
    def campagne(self, ev, creer=False):
        c = CampagneInvitation.objects.filter(evenement=ev).first()
        if c is None:
            c = CampagneInvitation(evenement=ev, titre="Invitation · {evenement}")
            if creer:
                c.cree_par = self.request.user
                c.save()
        return c

    def droits(self, ev):
        g = self.request.grants
        ok = (lambda a: g.has(f"evenements.{a}", ev.eglise_id)) if ev.eglise_id else (
            lambda a: g.is_national(f"evenements.{a}"))
        return {"gerer": ok("update"), "exporter": ok("export") or g.is_national("evenements.export")}

    def gerable(self, pk):
        ev = self.objet(pk)
        self.exiger("update", ev.eglise_id)
        return ev


# ------------------------------------------------------------------------------------------------ campagne
class CampagneView(Base):
    def get(self, request, pk):
        ev = self.objet(pk)
        return Response(presenter_campagne(self.campagne(ev), ev, self.droits(ev)))

    def put(self, request, pk):
        ev = self.gerable(pk)
        c = self.campagne(ev, creer=True)
        if c.statut == CampagneInvitation.Statut.ANNULEE:
            return Response({"detail": "Campagne annulée."}, status=status.HTTP_409_CONFLICT)
        d, erreurs = request.data, {}
        for champ, choix in (("acces", CampagneInvitation.Acces), ("envoi", CampagneInvitation.Envoi)):
            if champ in d:
                if d[champ] not in choix.values:
                    erreurs[champ] = "Valeur invalide."
                else:
                    setattr(c, champ, d[champ])
        if "envoi_le" in d:
            c.envoi_le = parse_datetime(str(d["envoi_le"])) if d["envoi_le"] else None
        for champ, longueur in (("organisateur", 120), ("titre", 160), ("message", 2000),
                                ("message_remerciement", 1000)):
            if champ in d:
                setattr(c, champ, str(d[champ] or "")[:longueur])
        if "lien_medias" in d:
            valeur = str(d["lien_medias"] or "").strip()
            if valeur and not re.match(r"^https?://", valeur):
                erreurs["lien_medias"] = "Adresse web (https://…) attendue."
            else:
                c.lien_medias = valeur
        if "partage_autorise" in d:
            c.partage_autorise = bool(d["partage_autorise"])
        if "exhortation_ia" in d:
            c.exhortation_ia = bool(d["exhortation_ia"])
        if "remerciement" in d:
            c.remerciement = None if d["remerciement"] is None else bool(d["remerciement"])
        if "modele" in d:
            c.modele = ModeleMessage.objects.filter(pk=d["modele"]).first() if str(d["modele"] or "").isdigit() else None
        try:
            if "relances_sans_reponse" in d:
                c.relances_sans_reponse = _entiers(d["relances_sans_reponse"], 0.5, 30, "relances_sans_reponse")
            if "rappels_acceptes" in d:
                c.rappels_acceptes = _entiers(d["rappels_acceptes"], 5, 30 * 1440, "rappels_acceptes")
            if "relances_peut_etre" in d:
                c.relances_peut_etre = _entiers(d["relances_peut_etre"], 0.5, 30, "relances_peut_etre")
        except ValidationError as e:
            erreurs.update(e.message_dict)
        if "versets" in d:
            versets, err = spirituel.valider_versets(d["versets"])
            if err:
                erreurs["versets"] = " ".join(err)
            c.versets = versets
        if c.acces == CampagneInvitation.Acces.INVITATION and (ev.public or (ev.parent_id and ev.parent.public)):
            erreurs["acces"] = "Un événement sur invitation ne peut pas être publié sur le portail public."
        cibles = None
        if "cibles" in d:
            cibles, err = ciblage.normaliser(d["cibles"])
            if err:
                erreurs["cibles"] = " ".join(err)
        if erreurs:
            return Response(_liste(erreurs), status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            c.save()
            if cibles is not None:
                services.enregistrer_cibles(c, cibles)
        tracer(request, "invitations_campagne", ev)
        return Response(presenter_campagne(c, ev, self.droits(ev)))


class ApercuView(Base):
    def post(self, request, pk):
        ev = self.gerable(pk)
        cibles, err = ciblage.normaliser(request.data.get("cibles") or [])
        if err:
            return Response(_liste({"cibles": " ".join(err)}), status=status.HTTP_400_BAD_REQUEST)
        c = CampagneInvitation.objects.filter(evenement=ev).first()
        deja = c.invitations.filter(fidele__isnull=False).values_list("fidele_id", flat=True) if c else []
        deja_x = c.invitations.filter(fidele__isnull=True).values_list("externe_id", flat=True) if c else []
        return Response(ciblage.apercu(cibles, request.grants, deja, deja_x))


class ValiderView(Base):
    def post(self, request, pk):
        ev = self.gerable(pk)
        c = self.campagne(ev, creer=True)
        try:
            n = services.valider(c, request.user, request.grants)
        except services.ErreurInvitation as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        tracer(request, "invitations_validation", ev, nouvelles=n, envoi=c.envoi)
        c.refresh_from_db()
        return Response({"nouvelles": n, **presenter_campagne(c, ev, self.droits(ev))})


class AnnulerView(Base):
    def post(self, request, pk):
        ev = self.gerable(pk)
        c = get_object_or_404(CampagneInvitation, evenement=ev)
        n = services.annuler_campagne(c, request.user)
        tracer(request, "invitations_annulation", ev, prevenus=n)
        return Response({"prevenus": n, **presenter_campagne(c, ev, self.droits(ev))})


# ------------------------------------------------------------------------------------------------ suivi
def _ligne(inv, presents, presents_x, inscrits, contacts):
    if inv.fidele_id:
        u = inv.fidele.user
        nom, type_ = u.get_full_name() or u.username, "membre"
        assemblee = inv.fidele.eglise.name if inv.fidele.eglise_id else None
        contact = {"email": u.email} if contacts else {}
        present, inscrit = inv.fidele_id in presents, inv.fidele_id in inscrits
    else:
        x = inv.externe
        nom, type_, assemblee = x.nom_complet, "externe", None
        contact = {"email": x.email, "telephone": x.telephone, "organisation": x.organisation,
                   "desinscrit": bool(x.desinscrit_le)} if contacts else {"organisation": x.organisation}
        present, inscrit = inv.externe_id in presents_x, inv.statut == S.ACCEPTEE
    return {"id": inv.pk, "nom": nom, "type": type_, "assemblee": assemblee, "statut": inv.statut,
            "statut_libelle": inv.get_statut_display(), "envoyee_le": inv.envoyee_le, "vue_le": inv.vue_le,
            "repondu_le": inv.repondu_le, "inscrit": inscrit, "present": present, "origines": inv.origines,
            "rappels_actifs": inv.rappels_actifs, **contact}


class ListeView(Base):
    def get(self, request, pk):
        from event.models import ParticipationEvenement
        ev = self.objet(pk)
        c = get_object_or_404(CampagneInvitation, evenement=ev)
        droits = self.droits(ev)
        qs = (c.invitations.select_related("fidele__user", "fidele__eglise", "externe")
              .order_by("fidele__user__last_name", "externe__nom", "pk"))
        p = request.query_params
        if p.get("statut") in S.values:
            qs = qs.filter(statut=p["statut"])
        if p.get("type") == "membre":
            qs = qs.filter(fidele__isnull=False)
        elif p.get("type") == "externe":
            qs = qs.filter(fidele__isnull=True)
        if str(p.get("eglise") or "").isdigit():
            qs = qs.filter(fidele__eglise_id=p["eglise"])
        if (p.get("q") or "").strip():
            q = p["q"].strip()
            qs = qs.filter(Q(fidele__user__first_name__icontains=q) | Q(fidele__user__last_name__icontains=q)
                           | Q(externe__nom__icontains=q) | Q(externe__prenom__icontains=q)
                           | Q(externe__email__icontains=q) | Q(externe__organisation__icontains=q))
        presents = set(ParticipationEvenement.objects.filter(evenement=ev, qr_code_scanned=True)
                       .values_list("fidele_id", flat=True))
        inscrits = set(ParticipationEvenement.objects.filter(evenement=ev).values_list("fidele_id", flat=True))
        presents_x = set(PresenceExterne.objects.filter(evenement=ev).values_list("externe_id", flat=True))
        if p.get("present") in ("0", "1"):
            ids = [i.pk for i in qs if ((i.fidele_id in presents) if i.fidele_id else (i.externe_id in presents_x))]
            qs = qs.filter(pk__in=ids) if p["present"] == "1" else qs.exclude(pk__in=ids)
        if p.get("export") == "csv":
            if not droits["exporter"]:
                raise PermissionDenied("Export non autorisé.")
            tracer(request, "export_invitations", ev)
            lignes = (_ligne(i, presents, presents_x, inscrits, True) for i in qs)
            return export_csv(f"invitations-{ev.code}",
                              ["Nom", "Type", "Assemblée", "Organisation", "E-mail", "Téléphone", "Statut", "Envoyée le",
                               "Vue le", "Répondu le", "Inscrit", "Présent"],
                              ([l["nom"], l["type"], l["assemblee"] or "", l.get("organisation", ""), l.get("email", ""),
                                l.get("telephone", ""), l["statut_libelle"],
                                timezone.localtime(l["envoyee_le"]).strftime("%d/%m/%Y %H:%M") if l["envoyee_le"] else "",
                                timezone.localtime(l["vue_le"]).strftime("%d/%m/%Y %H:%M") if l["vue_le"] else "",
                                timezone.localtime(l["repondu_le"]).strftime("%d/%m/%Y %H:%M") if l["repondu_le"] else "",
                                "oui" if l["inscrit"] else "non", "oui" if l["present"] else "non"] for l in lignes))
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response(
            [_ligne(i, presents, presents_x, inscrits, droits["gerer"]) for i in page])


class StatistiquesView(Base):
    def get(self, request, pk):
        from event.models import ParticipationEvenement
        from communaute.models import Groupe
        from fidele.models import Department
        ev = self.objet(pk)
        c = get_object_or_404(CampagneInvitation, evenement=ev)
        presents = set(ParticipationEvenement.objects.filter(evenement=ev, qr_code_scanned=True)
                       .values_list("fidele_id", flat=True))
        presents_x = set(PresenceExterne.objects.filter(evenement=ev).values_list("externe_id", flat=True))
        groupes = {g.pk: g.nom for g in Groupe.objects.all().only("nom")}
        departements = {d.pk: d.name for d in Department.objects.all().only("name")}
        axes = {"assemblee": {}, "groupe": {}, "departement": {}, "type": {}}

        def ajouter(axe, cle, inv, present):
            ligne = axes[axe].setdefault(cle, {"libelle": cle, "invites": 0, S.ACCEPTEE: 0, S.PEUT_ETRE: 0,
                                               S.DECLINEE: 0, S.EN_ATTENTE: 0, "presents": 0})
            ligne["invites"] += 1
            if inv.statut in ligne:
                ligne[inv.statut] += 1
            ligne["presents"] += int(present)

        for inv in (c.invitations.filter(envoyee_le__isnull=False).exclude(statut=S.ANNULEE)
                    .select_related("fidele__eglise", "fidele__departement")):
            present = (inv.fidele_id in presents) if inv.fidele_id else (inv.externe_id in presents_x)
            ajouter("type", "Membres" if inv.fidele_id else "Invités externes", inv, present)
            if inv.fidele_id:
                ajouter("assemblee", inv.fidele.eglise.name if inv.fidele.eglise_id else "Sans assemblée", inv, present)
                if inv.fidele.departement_id:
                    ajouter("departement", departements.get(inv.fidele.departement_id, "—"), inv, present)
            else:
                ajouter("assemblee", "Invités externes", inv, present)
            for o in inv.origines or []:
                if o.startswith("groupe:") and o[7:].isdigit():
                    ajouter("groupe", groupes.get(int(o[7:]), f"Groupe {o[7:]}"), inv, present)
        return Response({axe: sorted(v.values(), key=lambda l: -l["invites"]) for axe, v in axes.items()})


class RelancerView(Base):
    def post(self, request, pk):
        ev = self.gerable(pk)
        c = get_object_or_404(CampagneInvitation, evenement=ev)
        statuts = request.data.get("statuts") or [S.EN_ATTENTE]
        ids = [int(i) for i in request.data.get("ids") or [] if str(i).isdigit()]
        n = services.relancer(c, request.user, statuts, ids or None)
        tracer(request, "invitations_relance", ev, relances=n, statuts=statuts)
        return Response({"relances": n})


class HistoriqueView(Base):
    def get(self, request, pk):
        ev = self.objet(pk)
        c = get_object_or_404(CampagneInvitation, evenement=ev)
        lignes = (EnvoiInvitation.objects.filter(invitation__campagne=c)
                  .values("type", "canal", "statut").annotate(n=Count("id")).order_by("type", "canal", "statut"))
        echecs = (EnvoiInvitation.objects.filter(invitation__campagne=c, statut=EnvoiInvitation.Statut.ECHEC)
                  .select_related("invitation__fidele__user", "invitation__externe").order_by("-envoye_le")[:50])
        prochains = (EnvoiInvitation.objects.filter(invitation__campagne=c, statut=EnvoiInvitation.Statut.PREVU)
                     .values("type", "canal").annotate(n=Count("id"), premier=models_min("prevu_le")).order_by("premier"))
        journal = [{"date": d, "action": a, "auteur": str(u or "")} for d, a, u in (
            (c.created_at, "Campagne créée", c.cree_par), (c.valide_le, "Validée", c.valide_par),
            (c.envoyee_le, "Premiers envois", None), (c.annulee_le, "Annulée", None)) if d]
        for r in (EnvoiInvitation.objects.filter(invitation__campagne=c, type=EnvoiInvitation.Type.RELANCE_MANUELLE)
                  .values("cle", "cree_par__first_name", "cree_par__last_name")
                  .annotate(n=Count("id"), date=models_min("created_at")).order_by("-date")[:20]):
            auteur = f"{r['cree_par__first_name'] or ''} {r['cree_par__last_name'] or ''}".strip()
            journal.append({"date": r["date"], "action": f"Relance manuelle ({r['n']})", "auteur": auteur})
        journal.sort(key=lambda j: j["date"], reverse=True)
        types, canaux = dict(EnvoiInvitation.Type.choices), dict(EnvoiInvitation.Canal.choices)
        return Response({
            "envois": [{**l, "type_libelle": types[l["type"]], "canal_libelle": canaux[l["canal"]]} for l in lignes],
            "prochains": [{**p, "type_libelle": types[p["type"]]} for p in prochains],
            "echecs": [{"date": e.envoye_le, "type": types[e.type], "canal": e.canal, "motif": e.motif,
                        "destinataire": (e.invitation.fidele.user.get_full_name() if e.invitation.fidele_id
                                         else e.invitation.externe.nom_complet)} for e in echecs],
            "journal": journal,
        })


def models_min(champ):
    from django.db.models import Min
    return Min(champ)


# ------------------------------------------------------------------------------------------------ spirituel
class VersetsView(Base):
    def get(self, request, pk):
        ev = self.objet(pk)
        return Response({"propositions": spirituel.proposer_versets(ev)})


class ExhortationView(Base):
    def post(self, request, pk):
        from ia.client import IAIndisponible
        ev = self.gerable(pk)
        c = self.campagne(ev, creer=True)
        try:
            texte = spirituel.proposer_exhortation(c, request.user)
        except IAIndisponible as e:
            return Response({"detail": str(e)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        if not texte:
            return Response({"detail": "Proposition écartée (référence ou citation biblique glissée) : réessayez ou "
                                       "rédigez le message."}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
        tracer(request, "invitations_exhortation_ia", ev)
        return Response({"proposition": texte})


# ------------------------------------------------------------------------------------------------ externes
def _valider_contact(d):
    email = str(d.get("email") or "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        return None, "Adresse e-mail invalide."
    telephone = re.sub(r"[^\d+ ]", "", str(d.get("telephone") or ""))[:30].strip()
    return {"email": email, "prenom": str(d.get("prenom") or "").strip()[:80], "nom": str(d.get("nom") or "").strip()[:80],
            "telephone": telephone, "organisation": str(d.get("organisation") or "").strip()[:120]}, None


def _ajouter_externe(campagne, contact, user):
    """Contact dédupliqué par e-mail (les champs vides seulement sont complétés) et cible de la campagne."""
    x, cree = InviteExterne.objects.get_or_create(email=contact["email"], defaults={**contact, "cree_par": user})
    if not cree:
        maj = {k: v for k, v in contact.items() if v and not getattr(x, k)}
        if maj:
            InviteExterne.objects.filter(pk=x.pk).update(**maj)
            for k, v in maj.items():
                setattr(x, k, v)
    CibleInvitation.objects.get_or_create(campagne=campagne, type=CibleInvitation.Type.EXTERNE, objet_id=x.pk,
                                          defaults={"libelle": x.nom_complet})
    return x, cree


class ExterneView(Base):
    def post(self, request, pk):
        ev = self.gerable(pk)
        contact, erreur = _valider_contact(request.data)
        if erreur:
            return Response(_liste({"email": erreur}), status=status.HTTP_400_BAD_REQUEST)
        c = self.campagne(ev, creer=True)
        x, cree = _ajouter_externe(c, contact, request.user)
        tracer(request, "invitations_externe", ev, externe=x.pk)
        return Response({"id": x.pk, "libelle": x.nom_complet, "nouveau": cree,
                         "desinscrit": bool(x.desinscrit_le)}, status=status.HTTP_201_CREATED)


def lire_fichier(fichier):
    """Lignes (dict) d'un fichier CSV (séparateur , ou ;) ou Excel (.xlsx), en-têtes reconnus en français ou anglais."""
    nom = (fichier.name or "").lower()
    if nom.endswith(".xlsx"):
        from openpyxl import load_workbook
        classeur = load_workbook(fichier, read_only=True, data_only=True)
        lignes = [["" if v is None else str(v).strip() for v in r] for r in classeur.worksheets[0].iter_rows(values_only=True)]
    elif nom.endswith(".csv") or nom.endswith(".txt"):
        brut = fichier.read()
        try:
            texte = brut.decode("utf-8-sig")
        except UnicodeDecodeError:
            texte = brut.decode("latin-1")
        separateur = ";" if texte.split("\n", 1)[0].count(";") > texte.split("\n", 1)[0].count(",") else ","
        lignes = [[v.strip() for v in r] for r in csv.reader(io.StringIO(texte), delimiter=separateur)]
    else:
        raise ValidationError("Format non pris en charge : fichier .csv ou .xlsx attendu.")
    lignes = [l for l in lignes if any(l)]
    if not lignes:
        raise ValidationError("Fichier vide.")
    entetes = [_sans_accents(e) for e in lignes[0]]
    index = {}
    for champ, noms in COLONNES.items():
        for i, e in enumerate(entetes):
            if e in noms and champ not in index:
                index[champ] = i
    if "email" not in index:
        raise ValidationError("Colonne « email » introuvable (en-têtes attendus : prénom, nom, email, téléphone, "
                              "organisation).")
    if len(lignes) - 1 > IMPORT_MAX_LIGNES:
        raise ValidationError(f"{IMPORT_MAX_LIGNES} lignes au plus par import.")
    return [{champ: (l[i] if i < len(l) else "") for champ, i in index.items()} for l in lignes[1:]]


class ImportView(Base):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request, pk):
        ev = self.gerable(pk)
        fichier = request.FILES.get("fichier")
        if not fichier:
            return Response(_liste({"fichier": "Fichier requis."}), status=status.HTTP_400_BAD_REQUEST)
        if fichier.size > IMPORT_MAX_OCTETS:
            return Response(_liste({"fichier": "Fichier trop volumineux (2 Mo au plus)."}), status=status.HTTP_400_BAD_REQUEST)
        try:
            lignes = lire_fichier(fichier)
        except ValidationError as e:
            return Response(_liste({"fichier": " ".join(e.messages)}), status=status.HTTP_400_BAD_REQUEST)
        except Exception:
            return Response(_liste({"fichier": "Fichier illisible."}), status=status.HTTP_400_BAD_REQUEST)
        valides, invalides, vus, doublons = [], [], set(), 0
        for n, l in enumerate(lignes, start=2):
            contact, erreur = _valider_contact(l)
            if erreur:
                invalides.append({"ligne": n, "motif": erreur, "valeur": l.get("email", "")[:80]})
                continue
            if contact["email"] in vus:
                doublons += 1
                continue
            vus.add(contact["email"])
            valides.append(contact)
        perimetre = ciblage.eligibles()
        membres = set(e.lower() for e in request.grants.filter(perimetre, ciblage.PERMISSION)
                      .filter(user__email__in=list(vus)).values_list("user__email", flat=True))
        desinscrits = set(InviteExterne.objects.filter(email__in=list(vus), desinscrit_le__isnull=False)
                          .values_list("email", flat=True))
        bilan = {"lignes": len(lignes), "valides": len(valides), "invalides": invalides[:50],
                 "nb_invalides": len(invalides), "doublons": doublons, "deja_membres": len(membres),
                 "desinscrits": len(desinscrits),
                 "apercu": [{**v, "membre": v["email"] in membres, "desinscrit": v["email"] in desinscrits}
                            for v in valides[:20]]}
        if str(request.data.get("confirmer") or "") not in ("1", "true", "True"):
            return Response(bilan)
        c = self.campagne(ev, creer=True)
        crees = 0
        with transaction.atomic():
            for contact in valides:
                crees += int(_ajouter_externe(c, contact, request.user)[1])
        tracer(request, "invitations_import", ev, valides=len(valides), crees=crees)
        return Response({**bilan, "importes": len(valides), "nouveaux_contacts": crees,
                         "cibles": [_ref_cible(x) for x in c.cibles.all()]}, status=status.HTTP_201_CREATED)


class InvitationActionView(Base):
    """Une invitation : nouveau lien (révocation de l'ancien), lien à copier, présence saisie à l'accueil, annulation."""

    def post(self, request, pk, invitation):
        ev = self.gerable(pk)
        inv = get_object_or_404(Invitation.objects.select_related("externe", "fidele__user", "evenement", "campagne"),
                                pk=invitation, evenement=ev)
        action = request.data.get("action")
        if action == "lien":
            if inv.fidele_id:
                return Response({"detail": "Les membres répondent dans l'application."}, status=status.HTTP_409_CONFLICT)
            return Response({"lien": liens.url_invitation(inv)})
        if action == "revoquer":
            liens.revoquer(inv)
            tracer(request, "invitations_revocation", ev, invitation=inv.pk)
            return Response({"lien": None if inv.fidele_id else liens.url_invitation(inv)})
        if action == "presence":
            try:
                pointage.verifier_fenetre(ev)
            except pointage.PointageRefuse as e:
                return Response({"detail": e.message}, status=status.HTTP_409_CONFLICT)
            nouvelle, quand = pointage.marquer_present(ev, fidele=inv.fidele, externe=inv.externe, invitation=inv,
                                                       methode=PresenceExterne.Methode.CONSOLE, agent=request.user)
            tracer(request, "invitations_presence", ev, invitation=inv.pk)
            return Response({"deja": not nouvelle, "pointe_le": quand})
        if action == "annuler":
            with transaction.atomic():
                services.annuler_prevus(inv, list(EnvoiInvitation.Type), "invitation annulée")
                Invitation.objects.filter(pk=inv.pk).update(statut=S.ANNULEE, updated_at=timezone.now())
            tracer(request, "invitations_annulation_unitaire", ev, invitation=inv.pk)
            return Response({"statut": S.ANNULEE})
        return Response(_liste({"action": "Action inconnue."}), status=status.HTTP_400_BAD_REQUEST)


# ------------------------------------------------------------------------------------------------ accueil
class PointageView(Base):
    """Agent d'accueil : pass scanné (caméra, lecteur ou saisie) ; GET : compteurs et derniers pointages."""

    def get(self, request, pk):
        from event.models import ParticipationEvenement
        ev = self.objet(pk)
        derniers = [{"nom": p.externe.nom_complet, "type": "externe", "date": p.pointe_le,
                     "methode": p.get_methode_display()}
                    for p in PresenceExterne.objects.filter(evenement=ev).select_related("externe")
                    .order_by("-pointe_le")[:15]]
        return Response({"membres": ParticipationEvenement.objects.filter(evenement=ev, qr_code_scanned=True).count(),
                         "externes": PresenceExterne.objects.filter(evenement=ev).count(), "derniers": derniers})

    def post(self, request, pk):
        ev = self.gerable(pk)
        try:
            r = pointage.pointer_pass(ev, request.data.get("contenu") or "", request.user)
        except pointage.PointageRefuse as e:
            return Response({"ok": False, "code": e.code, "message": e.message}, status=status.HTTP_200_OK)
        tracer(request, "invitations_pointage", ev, invitation=r["invitation"], deja=r["deja"])
        message = "Déjà pointé" if r["deja"] else "Présence enregistrée"
        if r["statut_invitation"] == S.DECLINEE:
            message += " (avait décliné l'invitation)"
        return Response({"ok": True, "message": message, **r})


# ------------------------------------------------------------------------------------------------ paramètres
class ParametresView(ConsoleAPIView):
    required_permission = "evenements.view"

    def get(self, request):
        p = ParametresMobilisation.courant()
        return Response(self._presenter(p, request))

    def put(self, request):
        if not request.grants.is_national("evenements.update"):
            raise PermissionDenied("Paramétrage national réservé.")
        p = ParametresMobilisation.courant()
        d, erreurs = request.data, {}
        try:
            for champ, mini, maxi in (("relances_sans_reponse", 0.5, 30), ("rappels_acceptes", 5, 30 * 1440),
                                      ("relances_peut_etre", 0.5, 30)):
                if champ in d:
                    setattr(p, champ, _entiers(d[champ], mini, maxi, champ) or [])
        except ValidationError as e:
            erreurs.update(e.message_dict)
        from django.utils.dateparse import parse_time
        for champ in ("silence_debut", "silence_fin"):
            if champ in d:
                t = parse_time(str(d[champ] or ""))
                if t is None:
                    erreurs[champ] = "Heure HH:MM attendue."
                else:
                    setattr(p, champ, t)
        for champ, mini, maxi in (("max_par_jour", 1, 10), ("delai_remerciement_h", 0, 72)):
            if champ in d:
                try:
                    setattr(p, champ, max(mini, min(maxi, int(d[champ]))))
                except (TypeError, ValueError):
                    erreurs[champ] = "Nombre entier attendu."
        if "remerciement" in d:
            p.remerciement = bool(d["remerciement"])
        if erreurs:
            return Response(_liste(erreurs), status=status.HTTP_400_BAD_REQUEST)
        p.modifie_par = request.user
        p.save()
        tracer(request, "invitations_parametres")
        return Response(self._presenter(p, request))

    @staticmethod
    def _presenter(p, request):
        return {"relances_sans_reponse": p.relances_sans_reponse, "rappels_acceptes": p.rappels_acceptes,
                "relances_peut_etre": p.relances_peut_etre, "remerciement": p.remerciement,
                "delai_remerciement_h": p.delai_remerciement_h, "silence_debut": p.silence_debut.strftime("%H:%M"),
                "silence_fin": p.silence_fin.strftime("%H:%M"), "max_par_jour": p.max_par_jour,
                "modifiable": request.grants.is_national("evenements.update")}


def _presenter_modele(m):
    return {"id": m.pk, "nom": m.nom, "categorie": m.categorie, "titre": m.titre, "corps": m.corps,
            "eglise": {"id": m.eglise_id, "name": m.eglise.name} if m.eglise_id else None, "actif": m.actif,
            "defaut": False}


class ModelesView(ConsoleAPIView):
    required_permission = "evenements.view"

    def visibles(self):
        scope = self.request.grants.eglises_for("evenements.view")
        qs = ModeleMessage.objects.select_related("eglise").filter(actif=True)
        from rbac.services import NATIONAL
        return qs if scope is NATIONAL else qs.filter(Q(eglise__isnull=True) | Q(eglise_id__in=scope or []))

    def get(self, request):
        return Response({"modeles": [_presenter_modele(m) for m in self.visibles()],
                         "defauts": [{**d, "defaut": True} for d in spirituel.MODELES_DEFAUT],
                         "categories": [{"id": k, "name": v} for k, v in ModeleMessage.Categorie.choices],
                         "variables": list(spirituel.PLACEHOLDERS)})

    def post(self, request):
        return self._enregistrer(request, ModeleMessage(cree_par=request.user))

    def _enregistrer(self, request, m):
        d = request.data
        eglise = d.get("eglise")
        eglise_id = int(eglise["id"] if isinstance(eglise, dict) else eglise) if str(
            (eglise or {}).get("id") if isinstance(eglise, dict) else (eglise or "")).isdigit() else None
        g = request.grants
        if not (g.has("evenements.update", eglise_id) if eglise_id else g.is_national("evenements.update")):
            raise PermissionDenied("Modèle hors de votre périmètre.")
        erreurs = {}
        m.nom = str(d.get("nom") or "").strip()[:120]
        m.titre = str(d.get("titre") or "Invitation · {evenement}").strip()[:160]
        m.corps = str(d.get("corps") or "").strip()[:2000]
        m.categorie = d.get("categorie") if d.get("categorie") in ModeleMessage.Categorie.values else "autre"
        m.eglise_id = eglise_id
        if not m.nom:
            erreurs["nom"] = "Nom requis."
        if not m.corps:
            erreurs["corps"] = "Message requis."
        if erreurs:
            return Response(_liste(erreurs), status=status.HTTP_400_BAD_REQUEST)
        m.save()
        tracer(request, "invitations_modele", m)
        return Response(_presenter_modele(m), status=status.HTTP_201_CREATED)


class ModeleView(ModelesView):
    def get(self, request, pk):
        return Response(_presenter_modele(get_object_or_404(self.visibles(), pk=pk)))

    def put(self, request, pk):
        m = get_object_or_404(self.visibles(), pk=pk)
        return self._enregistrer(request, m)

    def delete(self, request, pk):
        m = get_object_or_404(self.visibles(), pk=pk)
        g = request.grants
        if not (g.has("evenements.update", m.eglise_id) if m.eglise_id else g.is_national("evenements.update")):
            raise PermissionDenied("Modèle hors de votre périmètre.")
        m.actif = False
        m.save(update_fields=["actif", "updated_at"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class DestinatairesView(ConsoleAPIView):
    """Recherche des cibles dans le périmètre : ?type=individu|groupe|departement|assemblee|externe&q=…"""
    required_permission = "evenements.update"

    def get(self, request):
        from communaute.models import Groupe
        from fidele.models import Department, Eglise
        type_, q = request.query_params.get("type"), (request.query_params.get("q") or "").strip()
        g = request.grants
        scope = g.eglises_for(ciblage.PERMISSION)
        from rbac.services import NATIONAL
        national = scope is NATIONAL
        if type_ == "individu":
            if len(q) < 2:
                return Response([])
            qs = g.filter(ciblage.eligibles(), ciblage.PERMISSION).filter(
                Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__email__icontains=q)
            ).select_related("user", "eglise")[:15]
            return Response([{"type": type_, "id": f.pk, "libelle": f.user.get_full_name() or f.user.username,
                              "detail": f.eglise.name if f.eglise_id else ""} for f in qs])
        if type_ == "groupe":
            qs = Groupe.objects.filter(actif=True)
            qs = qs if national else qs.filter(eglise_id__in=scope or [])
            if q:
                qs = qs.filter(nom__icontains=q)
            qs = qs.annotate(n=Count("adhesions", filter=Q(adhesions__statut="actif"))).select_related("eglise")[:30]
            return Response([{"type": type_, "id": x.pk, "libelle": x.nom,
                              "detail": f"{x.n} membre(s)" + (f" · {x.eglise.name}" if x.eglise_id else " · national")}
                             for x in qs])
        if type_ == "departement":
            qs = Department.objects.all().order_by("name")
            if q:
                qs = qs.filter(name__icontains=q)
            return Response([{"type": type_, "id": d.pk, "libelle": d.name or f"Département {d.pk}", "detail": ""}
                             for d in qs[:30]])
        if type_ == "assemblee":
            qs = Eglise.objects.order_by("name")
            qs = qs if national else qs.filter(pk__in=scope or [])
            if q:
                qs = qs.filter(name__icontains=q)
            return Response([{"type": type_, "id": e.pk, "libelle": e.name, "detail": e.ville or ""} for e in qs[:30]])
        if type_ == "externe":
            if len(q) < 2:
                return Response([])
            gerables = CampagneInvitation.objects.all()
            if not national:
                gerables = gerables.filter(evenement__eglise_id__in=scope or [])
            qs = InviteExterne.objects.filter(cibles_campagnes_q(gerables)).filter(
                Q(email__icontains=q) | Q(nom__icontains=q) | Q(prenom__icontains=q)).distinct()[:15]
            return Response([{"type": type_, "id": x.pk, "libelle": x.nom_complet, "detail": x.organisation or x.email}
                             for x in qs])
        return Response([])


def cibles_campagnes_q(campagnes):
    """Contacts externes déjà ciblés dans des campagnes gérables (jamais l'annuaire complet)."""
    ids = CibleInvitation.objects.filter(campagne__in=campagnes, type=CibleInvitation.Type.EXTERNE).values("objet_id")
    return Q(pk__in=ids)
