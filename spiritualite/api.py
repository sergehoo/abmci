"""API membre de la vie spirituelle (application en JWT ; portail en session via portail.membre).

Parcours (flag « parcours »), journal (flag « journal »), salons de prière (flag « salons_priere »).
Le suivi de lecture et le journal sont privés : chaque requête est limitée à l'utilisateur connecté."""
import json
from datetime import timedelta

from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from .models import (GroupeLecture, InscriptionPlan, InscriptionSalon, JourLu, JourPlan, MembreGroupeLecture,
                     MessageGroupeLecture, NoteJourPlan, NoteJournal, PlanLecture, SalonPriere)

AVANT_OUVERTURE = timedelta(minutes=15)  # le lien du salon est communiqué 15 min avant le début


class Base(APIView):
    permission_classes = [IsAuthenticated]
    flag = None
    message_ferme = "Cette fonctionnalité n'est pas encore ouverte."

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        if self.flag and not flags_for(request.user).get(self.flag):
            raise PermissionDenied(self.message_ferme)
        f = getattr(request.user, "fidele", None)
        self.eglise_id = f.eglise_id if f else None


# ---- Parcours spirituel -----------------------------------------------------------------------------------
class ParcoursBase(Base):
    flag = "parcours"
    message_ferme = "Le parcours spirituel n'est pas encore ouvert."

    def plans(self):
        """Plans publiés (et dont la publication programmée est passée), nationaux ou de l'assemblée."""
        return (PlanLecture.objects.filter(publie=True)
                .filter(Q(publication_le__isnull=True) | Q(publication_le__lte=timezone.now()))
                .filter(Q(eglise__isnull=True) | Q(eglise_id=self.eglise_id)))


PASTORAL = ("meditation", "priere", "question", "application")


def jour(j, lu=None, plan=None):
    """Une journée : lectures et intitulé ; méditation, prière, question et application seulement si les
    enseignements du plan ont été validés pastoralement."""
    plan = plan or j.plan
    visibles = plan.enseignements_visibles
    data = {"numero": j.numero, "titre": j.titre, "libelle": j.libelle, "lectures": j.lectures,
            **{k: (getattr(j, k) if visibles else "") for k in PASTORAL}}
    if lu is not None:
        data["lu"] = lu
    return data


def suivi(inscription, total, aujourd_hui=None):
    """Progression privée : jour du calendrier, jours lus, retard."""
    aujourd_hui = aujourd_hui or timezone.localdate()
    lus = set(inscription.jours_lus.values_list("numero", flat=True))
    jour_calendrier = min(max((aujourd_hui - inscription.debut).days + 1, 1), total) if total else 0
    a_lire = next((n for n in range(1, total + 1) if n not in lus), None)
    du_jour = inscription.plan.jours.filter(numero=jour_calendrier).first() if total else None
    return {
        "debut": inscription.debut, "heure_rappel": inscription.heure_rappel.strftime("%H:%M") if inscription.heure_rappel else None,
        "total": total, "lus": len(lus), "termine": total > 0 and len(lus) >= total,
        "jour_calendrier": jour_calendrier, "prochain_a_lire": a_lire,
        "retard": max(jour_calendrier - len([n for n in lus if n <= jour_calendrier]), 0),
        "du_jour": jour(du_jour, du_jour.numero in lus, inscription.plan) if du_jour else None,
        "jours_lus": sorted(lus),
        "version": inscription.version or inscription.plan.version,
        "groupe": ({"id": inscription.groupe_id, "nom": inscription.groupe.nom} if inscription.groupe_id else None),
        "campagne": inscription.plan.campagne,
        "notes": sorted(inscription.notes.values_list("numero", flat=True)),
    }


def plan_resume(p, inscrit=False):
    return {"slug": p.slug, "titre": p.titre, "description": p.description, "version": p.version,
            "jours": getattr(p, "nb_jours", None), "eglise": p.eglise.name if p.eglise_id else None, "inscrit": inscrit,
            "categorie": p.categorie, "categorie_label": p.get_categorie_display(), "theme": p.theme,
            "public": p.public, "public_label": p.get_public_display(), "campagne": p.campagne,
            "campagne_debut": p.campagne_debut, "enseignements": p.enseignements_visibles}


class PlansView(ParcoursBase):
    def get(self, request):
        mes = set(InscriptionPlan.objects.filter(user=request.user, active=True).values_list("plan_id", flat=True))
        qs = self.plans().select_related("eglise").annotate(nb_jours=Count("jours"))
        if request.query_params.get("categorie"):
            qs = qs.filter(categorie=request.query_params["categorie"])
        return Response([plan_resume(p, p.pk in mes) for p in qs.order_by("-campagne", "categorie", "titre")])


class PlanView(ParcoursBase):
    def get(self, request, slug):
        p = get_object_or_404(self.plans().select_related("eglise").annotate(nb_jours=Count("jours")), slug=slug)
        insc = InscriptionPlan.objects.filter(user=request.user, plan=p, active=True).first()
        lus = set(insc.jours_lus.values_list("numero", flat=True)) if insc else set()
        return Response({**plan_resume(p, bool(insc)),
                         "programme": [jour(j, j.numero in lus, p) for j in p.jours.all()],
                         "suivi": suivi(insc, p.nb_jours) if insc else None})


class InscriptionSerializer(serializers.Serializer):
    debut = serializers.DateField(required=False)
    heure_rappel = serializers.TimeField(required=False, allow_null=True)
    version = serializers.CharField(required=False, allow_blank=True, max_length=16)

    def validate_version(self, v):
        from fidele.models import BibleVersion
        if v and not BibleVersion.objects.filter(code=v, publiee=True).exists():
            raise serializers.ValidationError("Édition indisponible.")
        return v


class InscriptionPlanView(ParcoursBase):
    def post(self, request, slug):
        p = get_object_or_404(self.plans(), slug=slug)
        ser = InscriptionSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        if p.campagne and p.campagne_debut:
            v["debut"] = p.campagne_debut  # campagne : tout le monde lit la même journée le même jour
        insc, cree = InscriptionPlan.objects.get_or_create(
            user=request.user, plan=p, defaults={"debut": v.get("debut") or timezone.localdate(),
                                                 "heure_rappel": v.get("heure_rappel"), "version": v.get("version", "")})
        if not cree:
            insc.active = True
            if "debut" in v and not insc.groupe_id:
                insc.debut = v["debut"]
            for champ in ("heure_rappel", "version"):
                if champ in v:
                    setattr(insc, champ, v[champ])
            insc.save()
        return Response(suivi(insc, p.jours.count()), status=status.HTTP_201_CREATED if cree else 200)

    def delete(self, request, slug):
        """Se désinscrire efface la progression (données personnelles)."""
        InscriptionPlan.objects.filter(user=request.user, plan__slug=slug).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class JourLuView(ParcoursBase):
    def objet(self, request, slug, numero):
        insc = get_object_or_404(InscriptionPlan.objects.select_related("plan"), user=request.user, plan__slug=slug,
                                 active=True)
        get_object_or_404(JourPlan, plan=insc.plan, numero=numero)
        return insc

    def post(self, request, slug, numero):
        insc = self.objet(request, slug, numero)
        JourLu.objects.get_or_create(inscription=insc, numero=numero)
        return Response(suivi(insc, insc.plan.jours.count()))

    def delete(self, request, slug, numero):
        insc = self.objet(request, slug, numero)
        JourLu.objects.filter(inscription=insc, numero=numero).delete()
        return Response(suivi(insc, insc.plan.jours.count()))


class RattraperView(ParcoursBase):
    """Rattrapage : décale le début pour que la prochaine journée non lue devienne celle du jour (lecture
    individuelle seulement ; dans un groupe ou une campagne, on rattrape en lisant les journées en retard)."""

    def post(self, request, slug):
        insc = get_object_or_404(InscriptionPlan.objects.select_related("plan"), user=request.user, plan__slug=slug,
                                 active=True)
        if insc.groupe_id or insc.plan.campagne:
            return Response({"detail": "Lecture commune : lisez les journées en retard pour rattraper le groupe."},
                            status=400)
        total = insc.plan.jours.count()
        etat = suivi(insc, total)
        if etat["prochain_a_lire"] is None:
            return Response(etat)
        insc.debut = timezone.localdate() - timedelta(days=etat["prochain_a_lire"] - 1)
        insc.save(update_fields=["debut"])
        return Response(suivi(insc, total))


class NoteJourView(ParcoursBase):
    """Note personnelle sur une journée : visible par son seul auteur."""

    def objet(self, request, slug, numero):
        insc = get_object_or_404(InscriptionPlan, user=request.user, plan__slug=slug, active=True)
        get_object_or_404(JourPlan, plan_id=insc.plan_id, numero=numero)
        return insc

    def get(self, request, slug, numero):
        n = NoteJourPlan.objects.filter(inscription=self.objet(request, slug, numero), numero=numero).first()
        return Response({"numero": numero, "texte": n.texte if n else "", "modifie_le": n.modifie_le if n else None})

    def put(self, request, slug, numero):
        insc = self.objet(request, slug, numero)
        texte = str(request.data.get("texte") or "").strip()[:5000]
        if not texte:
            NoteJourPlan.objects.filter(inscription=insc, numero=numero).delete()
            return Response({"numero": numero, "texte": "", "modifie_le": None})
        n, _ = NoteJourPlan.objects.update_or_create(inscription=insc, numero=numero, defaults={"texte": texte})
        return Response({"numero": numero, "texte": n.texte, "modifie_le": n.modifie_le})

    def delete(self, request, slug, numero):
        NoteJourPlan.objects.filter(inscription=self.objet(request, slug, numero), numero=numero).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AujourdhuiView(ParcoursBase):
    """« Lecture du jour » (accueil, widget) : la journée du calendrier de chaque plan suivi."""

    def get(self, request):
        sortie = []
        for i in (InscriptionPlan.objects.filter(user=request.user, active=True, plan__publie=True)
                  .select_related("plan").annotate(nb_jours=Count("plan__jours"))):
            etat = suivi(i, i.nb_jours)
            if etat["du_jour"] and not etat["termine"]:
                sortie.append({"plan": {"slug": i.plan.slug, "titre": i.plan.titre}, "version": etat["version"],
                               "numero": etat["du_jour"]["numero"], "titre": etat["du_jour"]["titre"],
                               "libelle": etat["du_jour"]["libelle"], "lectures": etat["du_jour"]["lectures"],
                               "lu": etat["du_jour"]["lu"], "retard": etat["retard"]})
        return Response(sortie)


class MonParcoursView(ParcoursBase):
    def get(self, request):
        qs = (InscriptionPlan.objects.filter(user=request.user, active=True, plan__publie=True)
              .select_related("plan").annotate(nb_jours=Count("plan__jours")))
        return Response([{"plan": {"slug": i.plan.slug, "titre": i.plan.titre, "version": i.plan.version},
                          **suivi(i, i.nb_jours)} for i in qs])


# ---- Lecture collective : groupes, invitations, discussions ------------------------------------------------
MAX_MEMBRES_GROUPE = 200


def _code_invitation():
    import secrets
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        code = "".join(secrets.choice(alphabet) for _ in range(8))
        if not GroupeLecture.objects.filter(code=code).exists():
            return code


def _nom(u):
    return ((u.get_full_name() or u.username) if u else "Membre supprimé").strip()


def _rejoindre(user, groupe, invite_par=None):
    m, _ = MembreGroupeLecture.objects.update_or_create(
        groupe=groupe, user=user, defaults={"statut": MembreGroupeLecture.Statut.MEMBRE})
    insc, _ = InscriptionPlan.objects.get_or_create(user=user, plan=groupe.plan, defaults={"debut": groupe.debut})
    insc.active, insc.groupe, insc.debut = True, groupe, groupe.debut
    insc.save()
    return m


class GroupeBase(ParcoursBase):
    def membre(self, request, pk, invite_accepte=False):
        """Seuls les membres (ou invités, pour répondre) accèdent à un groupe."""
        m = (MembreGroupeLecture.objects.select_related("groupe__plan")
             .filter(groupe_id=pk, user=request.user, groupe__archive=False).first())
        if m is None or (m.statut != MembreGroupeLecture.Statut.MEMBRE and not invite_accepte):
            from django.http import Http404
            raise Http404
        return m


def _groupe(g, m, detail=False):
    data = {"id": g.pk, "nom": g.nom, "debut": g.debut, "plan": {"slug": g.plan.slug, "titre": g.plan.titre},
            "statut": m.statut, "animateur": m.animateur,
            "membres": g.membres.filter(statut=MembreGroupeLecture.Statut.MEMBRE).count()}
    if m.statut == MembreGroupeLecture.Statut.MEMBRE:
        data["code"] = g.code
    if detail:
        total = g.plan.jours.count()
        jour_calendrier = min(max((timezone.localdate() - g.debut).days + 1, 0), total)
        lus = dict(JourLu.objects.filter(inscription__groupe=g, inscription__active=True)
                   .values_list("numero").annotate(n=Count("id")))
        # progression agrégée uniquement (aucune progression individuelle)
        data["progression"] = [{"numero": n, "lecteurs": lus.get(n, 0)} for n in range(1, jour_calendrier + 1)]
        data["jour_calendrier"] = jour_calendrier
        data["total"] = total
        qs = g.messages.select_related("auteur").order_by("-created_at")
        if not m.animateur:
            qs = qs.filter(masque=False)
        data["messages"] = [{"id": x.pk, "auteur": _nom(x.auteur), "moi": x.auteur_id == m.user_id, "numero": x.numero,
                             "texte": "" if x.masque else x.texte, "masque": x.masque, "date": x.created_at}
                            for x in reversed(list(qs[:100]))]
    return data


class GroupesView(GroupeBase):
    def get(self, request):
        ms = (MembreGroupeLecture.objects.select_related("groupe__plan")
              .filter(user=request.user, groupe__archive=False)
              .exclude(statut=MembreGroupeLecture.Statut.REFUSE))
        return Response([_groupe(m.groupe, m) for m in ms])

    def post(self, request):
        p = get_object_or_404(self.plans(), slug=str(request.data.get("plan") or ""))
        nom = str(request.data.get("nom") or "").strip()[:120]
        if not nom:
            return Response({"nom": ["Nom du groupe obligatoire."]}, status=400)
        if p.campagne:
            return Response({"plan": ["Plan de campagne : rejoignez la campagne nationale."]}, status=400)
        try:
            debut = serializers.DateField().to_internal_value(request.data["debut"]) if request.data.get("debut") \
                else timezone.localdate()
        except serializers.ValidationError:
            return Response({"debut": ["Date invalide."]}, status=400)
        if GroupeLecture.objects.filter(createur=request.user, archive=False).count() >= 10:
            return Response({"detail": "Dix groupes actifs au plus par personne."}, status=400)
        g = GroupeLecture.objects.create(plan=p, nom=nom, debut=debut, code=_code_invitation(), createur=request.user)
        m = _rejoindre(request.user, g)
        m.animateur = True
        m.save(update_fields=["animateur"])
        return Response(_groupe(g, m, detail=True), status=status.HTTP_201_CREATED)


class GroupeView(GroupeBase):
    def get(self, request, pk):
        m = self.membre(request, pk)
        return Response(_groupe(m.groupe, m, detail=True))

    def delete(self, request, pk):
        """Un membre quitte le groupe (sa lecture continue seule) ; l'animateur créateur archive le groupe."""
        m = self.membre(request, pk, invite_accepte=True)
        g = m.groupe
        if g.createur_id == request.user.pk and request.query_params.get("archiver") == "1":
            g.archive = True
            g.save(update_fields=["archive"])
            InscriptionPlan.objects.filter(groupe=g).update(groupe=None)
        else:
            InscriptionPlan.objects.filter(user=request.user, groupe=g).update(groupe=None)
            m.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InviterView(GroupeBase):
    throttle_scope = "parcours-groupe"

    def post(self, request, pk):
        from django.contrib.auth import get_user_model
        m = self.membre(request, pk)
        g = m.groupe
        email = str(request.data.get("email") or "").strip()
        invite = get_user_model().objects.filter(email__iexact=email, is_active=True).first() if email else None
        if invite is None:
            # réponse identique que le compte existe ou non (pas d'énumération des adresses)
            return Response({"detail": "Si un compte correspond, l'invitation a été envoyée."}, status=202)
        if g.membres.filter(statut=MembreGroupeLecture.Statut.MEMBRE).count() >= MAX_MEMBRES_GROUPE:
            return Response({"detail": "Groupe complet."}, status=400)
        existant = g.membres.filter(user=invite).first()
        if existant is None or existant.statut == MembreGroupeLecture.Statut.REFUSE:
            MembreGroupeLecture.objects.update_or_create(
                groupe=g, user=invite, defaults={"statut": MembreGroupeLecture.Statut.INVITE, "invite_par": request.user})
            from .tasks import _notifier
            _notifier({invite.pk}, f"Invitation : {g.nom}",
                      f"{_nom(request.user)} vous invite à lire « {g.plan.titre} » ensemble.",
                      {"type": "PARCOURS_GROUPE", "groupe_id": str(g.pk), "plan": g.plan.slug})
        return Response({"detail": "Si un compte correspond, l'invitation a été envoyée."}, status=202)


class ReponseInvitationView(GroupeBase):
    def post(self, request, pk):
        m = self.membre(request, pk, invite_accepte=True)
        if m.statut != MembreGroupeLecture.Statut.INVITE:
            return Response(_groupe(m.groupe, m))
        if request.data.get("accepter") in (True, "true", "1", 1):
            m = _rejoindre(request.user, m.groupe)
        else:
            m.statut = MembreGroupeLecture.Statut.REFUSE
            m.save(update_fields=["statut"])
        return Response(_groupe(m.groupe, m))


class RejoindreView(GroupeBase):
    throttle_scope = "parcours-groupe"

    def post(self, request):
        code = str(request.data.get("code") or "").strip().upper()[:12]
        g = GroupeLecture.objects.select_related("plan").filter(code=code, archive=False).first()
        if g is None or not self.plans().filter(pk=g.plan_id).exists():
            return Response({"code": ["Code invalide."]}, status=400)
        if g.membres.filter(statut=MembreGroupeLecture.Statut.MEMBRE).count() >= MAX_MEMBRES_GROUPE:
            return Response({"detail": "Groupe complet."}, status=400)
        m = _rejoindre(request.user, g)
        return Response(_groupe(g, m, detail=True))


class MessagesGroupeView(GroupeBase):
    throttle_scope = "parcours-messages"

    def post(self, request, pk):
        from connais_eglise.balisage import est_spam
        m = self.membre(request, pk)
        texte = str(request.data.get("texte") or "").strip()
        if not texte:
            return Response({"texte": ["Message vide."]}, status=400)
        if len(texte) > 2000:
            return Response({"texte": ["2 000 caractères au plus."]}, status=400)
        if est_spam(texte):
            return Response({"texte": ["Message refusé."]}, status=400)
        numero = request.data.get("numero")
        try:
            numero = int(numero) if numero not in (None, "") else None
        except (TypeError, ValueError):
            numero = None
        MessageGroupeLecture.objects.create(groupe=m.groupe, auteur=request.user, numero=numero, texte=texte)
        return Response(_groupe(m.groupe, m, detail=True), status=status.HTTP_201_CREATED)


class MessageGroupeView(GroupeBase):
    def delete(self, request, pk, message):
        """L'auteur supprime son message ; un animateur masque un message (modération)."""
        m = self.membre(request, pk)
        x = get_object_or_404(MessageGroupeLecture, groupe=m.groupe, pk=message)
        if x.auteur_id == request.user.pk:
            x.delete()
        elif m.animateur:
            x.masque = True
            x.save(update_fields=["masque"])
        else:
            raise PermissionDenied("Seul l'auteur ou un animateur peut retirer ce message.")
        return Response(status=status.HTTP_204_NO_CONTENT)


# ---- Journal spirituel ------------------------------------------------------------------------------------
class JournalBase(Base):
    flag = "journal"
    message_ferme = "Le journal spirituel n'est pas encore ouvert."


class NoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = NoteJournal
        fields = ["id", "titre", "texte", "references", "favori", "created_at", "updated_at"]
        read_only_fields = ["id", "created_at", "updated_at"]
        extra_kwargs = {"texte": {"max_length": 20000}}


class Pagination(PageNumberPagination):
    page_size = 20
    max_page_size = 100
    page_size_query_param = "taille"

    def get_paginated_response(self, data):
        return Response({"count": self.page.paginator.count, "page": self.page.number,
                         "pages": self.page.paginator.num_pages, "results": data})


class JournalView(JournalBase):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        qs = NoteJournal.objects.filter(user=request.user)
        if request.query_params.get("favoris") == "1":
            qs = qs.filter(favori=True)
        q = (request.query_params.get("q") or "").strip()[:80]
        if q:
            qs = qs.filter(Q(titre__icontains=q) | Q(texte__icontains=q) | Q(references__icontains=q))
        pagination = Pagination()
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response(NoteSerializer(page, many=True).data)

    def post(self, request):
        ser = NoteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        ser.save(user=request.user)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class NoteView(JournalBase):
    def objet(self, request, pk):
        return get_object_or_404(NoteJournal, pk=pk, user=request.user)

    def get(self, request, pk):
        return Response(NoteSerializer(self.objet(request, pk)).data)

    def patch(self, request, pk):
        ser = NoteSerializer(self.objet(request, pk), data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        ser.save()
        return Response(ser.data)

    def delete(self, request, pk):
        self.objet(request, pk).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExportJournalView(JournalBase):
    """Export personnel : JSON (réutilisable) ou texte (lisible) — `?export=json|texte`."""

    def get(self, request):
        notes = list(NoteJournal.objects.filter(user=request.user).order_by("created_at"))
        jour = timezone.localdate().isoformat()
        if request.query_params.get("export") == "texte":
            blocs = []
            for n in notes:
                entete = f"{timezone.localtime(n.created_at):%d/%m/%Y %H:%M}" + (f" — {n.titre}" if n.titre else "")
                blocs.append("\n".join(x for x in [entete, f"Références : {n.references}" if n.references else "",
                                                   "", n.texte] if x is not None))
            corps = (f"Journal spirituel — export du {jour}\n\n" + "\n\n" + ("\n\n" + "-" * 40 + "\n\n").join(blocs))
            resp = HttpResponse(corps, content_type="text/plain; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="journal-spirituel-{jour}.txt"'
        else:
            resp = HttpResponse(json.dumps(NoteSerializer(notes, many=True).data, ensure_ascii=False, indent=2,
                                           default=str), content_type="application/json; charset=utf-8")
            resp["Content-Disposition"] = f'attachment; filename="journal-spirituel-{jour}.json"'
        resp["Cache-Control"] = "no-store"
        return resp


# ---- Salons de prière -------------------------------------------------------------------------------------
class SalonsBase(Base):
    flag = "salons_priere"
    message_ferme = "Les salons de prière ne sont pas encore ouverts."

    def visibles(self):
        regles = Q(visibilite=SalonPriere.Visibilite.TOUS)
        if self.eglise_id:
            regles |= Q(visibilite=SalonPriere.Visibilite.ASSEMBLEE, eglise_id=self.eglise_id)
        return SalonPriere.objects.filter(regles, annule=False)


def salon(request, s, inscrits_ids):
    maintenant = timezone.now()
    fin = s.debut + timedelta(minutes=s.duree_minutes)
    inscrit = s.pk in inscrits_ids
    moderateur = any(m.pk == request.user.pk for m in s.moderateurs.all())
    ouvert = s.debut - AVANT_OUVERTURE <= maintenant <= fin
    return {
        "id": s.pk, "titre": s.titre, "sujets": s.sujets, "debut": s.debut, "fin": fin,
        "eglise": s.eglise.name if s.eglise_id else None, "visibilite": s.visibilite,
        "moderateurs": [(m.get_full_name() or m.username).strip() for m in s.moderateurs.all()],
        "inscrits": getattr(s, "nb_inscrits", None), "inscrit": inscrit, "en_cours": s.debut <= maintenant <= fin,
        # Lien communiqué aux inscrits (et aux modérateurs) seulement, et peu avant le début
        "lien": s.lien_audio if (inscrit or moderateur) and (ouvert or moderateur) else None,
        "ouverture": s.debut - AVANT_OUVERTURE,
    }


class SalonsView(SalonsBase):
    def get(self, request):
        maintenant = timezone.now()
        qs = [s for s in self.visibles().filter(debut__gte=maintenant - timedelta(hours=6), debut__lte=maintenant + timedelta(days=60))
              .select_related("eglise").prefetch_related("moderateurs").annotate(nb_inscrits=Count("inscriptions"))
              if s.debut + timedelta(minutes=s.duree_minutes) >= maintenant]
        mes = set(InscriptionSalon.objects.filter(user=request.user, salon__in=[s.pk for s in qs])
                  .values_list("salon_id", flat=True))
        return Response([salon(request, s, mes) for s in qs[:100]])


class InscriptionSalonView(SalonsBase):
    def post(self, request, pk):
        s = get_object_or_404(self.visibles(), pk=pk)
        if s.debut + timedelta(minutes=s.duree_minutes) < timezone.now():
            return Response({"detail": "Ce salon est terminé."}, status=400)
        InscriptionSalon.objects.get_or_create(salon=s, user=request.user)
        s = self.visibles().select_related("eglise").prefetch_related("moderateurs").annotate(
            nb_inscrits=Count("inscriptions")).get(pk=pk)
        return Response(salon(request, s, {s.pk}), status=status.HTTP_201_CREATED)

    def delete(self, request, pk):
        InscriptionSalon.objects.filter(salon_id=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
