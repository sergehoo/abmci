"""API des membres (application et portail, JWT) : « Mes invitations », réponse, calendrier, pass, préférences."""
from django.http import HttpResponse
from django.utils import timezone
from dj_rest_auth.jwt_auth import JWTCookieAuthentication
from rest_framework import status
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from . import liens, passe, services, spirituel
from .envoi import url_absolue
from .models import CampagneInvitation, Invitation, PreferencesInvitations

LIBELLES = dict(Invitation.Statut.choices)


def presenter(inv, publique=False):
    """Invitation telle qu'affichée (application, portail, page publique d'un invité externe)."""
    c, ev = inv.campagne, inv.evenement
    maintenant = timezone.now()
    v = spirituel.valeurs(c, inv.fidele)
    if inv.fidele_id is None:
        v["prenom"] = inv.externe.prenom
    from event.models import ParticipationEvenement

    from .models import PresenceExterne
    if inv.fidele_id:
        p = ParticipationEvenement.objects.filter(fidele_id=inv.fidele_id, evenement=ev).first()
        inscrit, present = p is not None, bool(p and p.qr_code_scanned)
    else:
        inscrit, present = inv.statut == Invitation.Statut.ACCEPTEE, PresenceExterne.objects.filter(
            evenement=ev, externe_id=inv.externe_id).exists()
    repondre = (inv.statut != Invitation.Statut.ANNULEE and c.statut != CampagneInvitation.Statut.ANNULEE
                and ev.date_fin > maintenant and inv.envoyee_le is not None)
    public_portail = ev.public or bool(ev.parent_id and ev.parent.public)
    donnees = {
        "id": inv.pk, "statut": inv.statut, "statut_libelle": LIBELLES[inv.statut], "peut_repondre": repondre,
        "envoyee_le": inv.envoyee_le, "repondu_le": inv.repondu_le, "vue_le": inv.vue_le,
        "titre": spirituel.titre_notification(c, inv.fidele), "message": spirituel.rendre(c.message, v),
        "versets": [{"reference": x["reference"], "texte": x["texte"]} for x in c.versets or []],
        "organisateur": v["organisateur"], "acces": c.acces, "partage_autorise": c.partage_autorise,
        "evenement": {
            "id": ev.pk, "code": ev.code, "titre": ev.titre, "date_debut": ev.date_debut, "date_fin": ev.date_fin,
            "lieu": ev.lieu, "assemblee": ev.eglise.name if ev.eglise_id else None,
            "type": ev.type.name if ev.type_id else None, "description": ev.description,
            "image": url_absolue(ev.banner.url) if ev.banner else None, "date": v["date"], "heure": v["heure"],
            "public": public_portail,
        },
        "inscrit": inscrit, "present": present, "termine": ev.date_fin <= maintenant,
        "itineraire": liens.itineraire(ev), "calendrier_google": liens.calendrier_google(inv),
        "lien_medias": c.lien_medias if ev.date_fin <= maintenant else "",
        "partage": {
            "texte": f"{ev.titre} — {v['date']} à {v['heure']}, {ev.lieu}.",
            "lien": f"{liens.base()}/portail/evenements/{ev.code}" if public_portail else f"{liens.base()}/telecharger/",
        } if c.partage_autorise else None,
    }
    if publique:
        x = inv.externe
        donnees.update({"invite": {"prenom": x.prenom, "nom": x.nom, "desinscrit": bool(x.desinscrit_le)}
                        if x else None, "rappels_actifs": inv.rappels_actifs, "expire_le": liens.expire_le(inv),
                        "pass_disponible": inv.statut == Invitation.Statut.ACCEPTEE and not donnees["termine"]})
    return donnees


def _mes(user):
    return (Invitation.objects.filter(fidele__user=user, envoyee_le__isnull=False)
            .select_related("campagne", "evenement__eglise", "evenement__type", "evenement__parent", "fidele__user",
                            "externe"))


def _mienne(user, pk):
    """Invitation du membre, sinon 404 au message lisible (jamais « No Invitation matches the given query »)."""
    from rest_framework.exceptions import NotFound
    inv = _mes(user).filter(pk=pk).first()
    if inv is None:
        raise NotFound("Cette invitation n'existe pas ou ne vous est pas destinée.")
    return inv


class Base(APIView):
    # Application (JWT) et portail web (session, CSRF exigé sur les écritures)
    # JWT en premier : un jeton expiré renvoie 401 (l'application renouvelle alors sa session) ; avec la session en
    # premier, DRF répondait 403. Le portail (sans en-tête Authorization) reste authentifié par sa session.
    authentication_classes = [JWTCookieAuthentication, SessionAuthentication]
    permission_classes = [IsAuthenticated]


class MesInvitationsView(Base):
    """?periode=a_venir (défaut) | passees | toutes ; ?statut=en_attente,…"""

    def get(self, request):
        services.rattacher_si_verifie(request.user)
        qs = _mes(request.user)
        periode = request.query_params.get("periode", "a_venir")
        maintenant = timezone.now()
        if periode == "a_venir":
            qs = qs.filter(evenement__date_fin__gt=maintenant).order_by("evenement__date_debut")
        elif periode == "passees":
            qs = qs.filter(evenement__date_fin__lte=maintenant).order_by("-evenement__date_debut")
        else:
            qs = qs.order_by("-evenement__date_debut")
        statuts = [s for s in request.query_params.get("statut", "").split(",") if s in LIBELLES]
        if statuts:
            qs = qs.filter(statut__in=statuts)
        return Response([presenter(i) for i in qs[:100]])


class CompteurView(Base):
    def get(self, request):
        qs = _mes(request.user).filter(evenement__date_fin__gt=timezone.now())
        return Response({"en_attente": qs.filter(statut=Invitation.Statut.EN_ATTENTE).count(),
                         "peut_etre": qs.filter(statut=Invitation.Statut.PEUT_ETRE).count(),
                         "acceptees": qs.filter(statut=Invitation.Statut.ACCEPTEE).count()})


class InvitationView(Base):
    def get(self, request, pk):
        inv = _mienne(request.user, pk)
        services.marquer_vue(inv)
        return Response(presenter(inv))


class ReponseView(Base):
    def post(self, request, pk):
        try:
            inv, _modifiee = services.repondre(pk, request.user, str(request.data.get("statut") or ""))
        except Invitation.DoesNotExist:
            return Response({"detail": "Invitation introuvable."}, status=status.HTTP_404_NOT_FOUND)
        except services.ErreurInvitation as e:
            return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
        return Response(presenter(inv))


def reponse_ics(inv):
    r = HttpResponse(liens.ics(inv), content_type="text/calendar; charset=utf-8")
    r["Content-Disposition"] = f'attachment; filename="evenement-{inv.evenement.code}.ics"'
    return r


def reponse_pass(inv):
    if inv.statut != Invitation.Statut.ACCEPTEE:
        return Response({"detail": "Le pass est disponible après avoir accepté l'invitation."},
                        status=status.HTTP_409_CONFLICT)
    r = HttpResponse(passe.generer(inv), content_type="application/pdf")
    r["Content-Disposition"] = f'inline; filename="{passe.nom_fichier(inv)}"'
    r["Cache-Control"] = "no-store"
    return r


class IcsView(Base):
    def get(self, request, pk):
        return reponse_ics(_mienne(request.user, pk))


class PassView(Base):
    def get(self, request, pk):
        return reponse_pass(_mienne(request.user, pk))


class PreferencesView(Base):
    def get(self, request):
        p = PreferencesInvitations.de(request.user.pk)
        return Response(self._presenter(p))

    def put(self, request):
        p = PreferencesInvitations.de(request.user.pk)
        d = request.data
        for champ in ("notifications", "rappels"):
            if champ in d:
                setattr(p, champ, bool(d[champ]))
        if "max_par_jour" in d:
            v = d["max_par_jour"]
            p.max_par_jour = None if v in (None, "") else max(1, min(10, int(v)))
        from django.utils.dateparse import parse_time
        for champ in ("silence_debut", "silence_fin"):
            if champ in d:
                setattr(p, champ, parse_time(str(d[champ])) if d[champ] else None)
        p.save()
        return Response(self._presenter(p))

    @staticmethod
    def _presenter(p):
        return {"notifications": p.notifications, "rappels": p.rappels, "max_par_jour": p.max_par_jour,
                "silence_debut": p.silence_debut.strftime("%H:%M") if p.silence_debut else None,
                "silence_fin": p.silence_fin.strftime("%H:%M") if p.silence_fin else None}

