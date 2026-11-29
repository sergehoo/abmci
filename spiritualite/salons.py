"""Salons de prière 2.0 (INN-12) : API membre (application en JWT, portail en session).

Tout membre peut organiser un salon (immédiat, programmé ou récurrent ; public, assemblée, groupe ou privé),
inviter, modérer. Salle intégrée LiveKit (audio d'abord, vidéo facultative) : Django délivre des jetons
temporaires et pilote la modération ; **aucun micro ni caméra n'est jamais activé à distance** (on peut seulement
couper, ou autoriser la prise de parole que le participant active lui-même) ; **aucun enregistrement**.
Compatibilité : les salons à lien externe et le format de la liste restent inchangés pour l'application publiée
(pour une salle intégrée, `lien` mène à la page web du salon)."""
import logging
from datetime import date, timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import signing
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import livekit
from .api import Base
from .models import EvenementSalon, InscriptionSalon, SalonPriere

logger = logging.getLogger(__name__)

AVANT_OUVERTURE = timedelta(minutes=15)  # ouverture aux participants (lien, salle) 15 min avant le début
AVANT_ANIMATEURS = timedelta(minutes=60)
APRES_FIN = timedelta(minutes=30)  # une séance qui déborde reste joignable
MAX_PROGRAMMES = 20  # salons à venir par organisateur
MAX_INVITATIONS = 200
SEL_PROJECTION = "spiritualite.projection-salon"
DUREE_PROJECTION = 6 * 3600
S = SalonPriere


def nom(u):
    return ((u.get_full_name() or u.username) if u else "Membre").strip()


def photo(u):
    """Chemin relatif de la photo de profil (résolu par chaque client sur son origine), ou chaîne vide."""
    f = getattr(u, "fidele", None) if u else None
    try:
        return f.photo.url if f and f.photo else ""
    except ValueError:
        return ""


def est_mineur(user):
    f = getattr(user, "fidele", None)
    naissance = getattr(f, "birthdate", None) if f else None
    if not naissance:
        return False
    aujourd_hui = date.today()
    return (aujourd_hui.year - naissance.year - ((aujourd_hui.month, aujourd_hui.day) < (naissance.month, naissance.day))) < 18


def notifier(ids, titre, corps, data):
    ids = set(ids)
    if not ids:
        return

    def envoyer():
        try:
            from abmci.services.notifications import push_inapp_notification
            push_inapp_notification(ids, type="SALON_PRIERE", title=titre, body=corps, data=data)
        except Exception:
            logger.exception("Notification de salon non envoyée (%s)", data)
    transaction.on_commit(envoyer)


def tracer(s, type, acteur=None, cible=None, **details):
    EvenementSalon.objects.create(salon=s, type=type, acteur=acteur, cible=cible, details=details)


def participants_ids(s):
    return set(s.inscriptions.filter(statut__in=[InscriptionSalon.Statut.INSCRIT, InscriptionSalon.Statut.ACCEPTE],
                                     exclu=False).values_list("user_id", flat=True))


class SalonsBase(Base):
    flag = "salons_priere"
    message_ferme = "Les salons de prière ne sont pas encore ouverts."

    def visibles(self):
        u = self.request.user
        from communaute.models import Adhesion
        regles = Q(visibilite=S.Visibilite.TOUS)
        if self.eglise_id:
            regles |= Q(visibilite=S.Visibilite.ASSEMBLEE, eglise_id=self.eglise_id)
        regles |= Q(visibilite=S.Visibilite.GROUPE, groupe_id__in=Adhesion.objects.filter(
            user=u, statut=Adhesion.Statut.ACTIF).values("groupe_id"))
        regles |= Q(organisateur=u) | Q(moderateurs=u) | Q(inscriptions__user=u)
        exclus = InscriptionSalon.objects.filter(user=u, exclu=True).values("salon_id")
        return S.objects.filter(regles, annule=False).exclude(pk__in=exclus).distinct()

    def detail(self, pk):
        return get_object_or_404(self.visibles().select_related("eglise", "groupe", "organisateur")
                                 .prefetch_related("moderateurs"), pk=pk)

    def exiger_animateur(self, s):
        if not s.est_animateur(self.request.user):
            raise PermissionDenied("Réservé à l'organisateur et aux co-organisateurs du salon.")


def fenetre(s, animateur=False):
    maintenant = timezone.now()
    avance = AVANT_ANIMATEURS if animateur else AVANT_OUVERTURE
    fin = s.fin + (APRES_FIN if s.statut == S.Statut.EN_DIRECT else timedelta())
    return s.debut - avance <= maintenant <= fin and s.statut != S.Statut.TERMINE


def lien_web(s):
    return f"{getattr(settings, 'SITE_ORIGIN', '').rstrip('/')}/portail/espace/salons/{s.pk}"


def salon(request, s, mes):
    """`mes` : {salon_id: InscriptionSalon} de l'utilisateur."""
    maintenant = timezone.now()
    insc = mes.get(s.pk)
    inscrit = bool(insc and insc.participe)
    animateur = s.est_animateur(request.user)
    ouvert = s.debut - AVANT_OUVERTURE <= maintenant <= s.fin
    if s.mode == S.Mode.EXTERNE:
        lien = s.lien_audio if (inscrit or animateur) and (ouvert or animateur) else None
    else:
        lien = lien_web(s) if (inscrit or animateur) and fenetre(s, animateur) else None
    return {
        "id": s.pk, "titre": s.titre, "sujets": s.sujets, "debut": s.debut, "fin": s.fin,
        "eglise": s.eglise.name if s.eglise_id else None, "visibilite": s.visibilite,
        "moderateurs": [nom(m) for m in s.moderateurs.all()],
        "inscrits": getattr(s, "nb_inscrits", None), "inscrit": inscrit, "en_cours": s.debut <= maintenant <= s.fin,
        "lien": lien, "ouverture": s.debut - AVANT_OUVERTURE,
        # Salon de prière 2.0
        "mode": s.mode, "statut": "annule" if s.annule else s.statut,
        "organisateur": nom(s.organisateur) if s.organisateur_id else None, "animateur": animateur,
        "organise": s.organisateur_id == request.user.pk,  # seul l'organisateur annule (les co-organisateurs non)
        "groupe": {"id": s.groupe_id, "nom": s.groupe.nom} if s.groupe_id else None,
        "video": s.video, "partage_ecran": s.partage_ecran, "discussion": s.discussion, "parole_libre": s.parole_libre,
        "capacite": s.capacite, "recurrence": s.recurrence, "serie": str(s.serie),
        "mon_statut": insc.statut if insc else None,
        # Refonte mobile : présence réelle (webhooks LiveKit), organisateur, partage, rappels, cycle de vie
        "connectes": _connectes(s), "organisateur_photo": photo(s.organisateur) if s.organisateur_id else None,
        "partage": lien_web(s) if s.mode == S.Mode.INTEGRE else None, "duree_minutes": s.duree_minutes,
        "demarre_le": s.demarre_le, "termine_le": s.termine_le,
        "rappel": insc.rappel_actif if insc and insc.participe else None,
        "salle_ouverte": s.mode == S.Mode.INTEGRE and fenetre(s, animateur) and (inscrit or animateur or (
            s.visibilite != S.Visibilite.PRIVE)),
    }


def _connectes(s):
    """Personnes réellement présentes dans la salle (participant_joined / participant_left), pas les inscrits."""
    n = getattr(s, "nb_connectes", None)
    if n is not None:
        return n
    if s.mode != S.Mode.INTEGRE or s.statut != S.Statut.EN_DIRECT:
        return 0
    return s.inscriptions.filter(connecte_depuis__isnull=False).count()


def _mes(user, salons):
    return {i.salon_id: i for i in InscriptionSalon.objects.filter(user=user, salon__in=[s.pk for s in salons])}


class CreationSerializer(serializers.Serializer):
    titre = serializers.CharField(max_length=160)
    sujets = serializers.CharField(required=False, allow_blank=True, max_length=4000, default="")
    debut = serializers.DateTimeField(required=False, allow_null=True, default=None, help_text="Vide : immédiat")
    duree_minutes = serializers.IntegerField(min_value=15, max_value=480, default=60)
    visibilite = serializers.ChoiceField(choices=S.Visibilite.choices, default=S.Visibilite.PRIVE)
    groupe = serializers.IntegerField(required=False, allow_null=True, default=None)
    video = serializers.BooleanField(default=False)
    partage_ecran = serializers.BooleanField(default=False)
    discussion = serializers.BooleanField(default=True)
    parole_libre = serializers.BooleanField(default=True)
    capacite = serializers.IntegerField(min_value=2, max_value=500, default=100)
    recurrence = serializers.ChoiceField(choices=S.Recurrence.choices, default=S.Recurrence.AUCUNE)
    occurrences = serializers.IntegerField(min_value=1, max_value=12, default=1)
    invites = serializers.ListField(child=serializers.EmailField(), required=False, default=list, max_length=50)


def _decalage(recurrence, i):
    if recurrence == S.Recurrence.QUOTIDIENNE:
        return timedelta(days=i)
    if recurrence == S.Recurrence.HEBDOMADAIRE:
        return timedelta(weeks=i)
    if recurrence == S.Recurrence.MENSUELLE:
        return timedelta(days=28 * i)  # même jour de la semaine, toutes les 4 semaines
    return timedelta()


def inviter(s, auteur, emails):
    """Invitations (sans révéler si une adresse correspond à un compte) ; renvoie le nombre de comptes invités."""
    User = get_user_model()
    if s.inscriptions.count() + len(emails) > MAX_INVITATIONS:
        raise serializers.ValidationError({"invites": [f"{MAX_INVITATIONS} participants au plus."]})
    nouveaux = set()
    filtre = Q(pk__in=[])
    for e in emails:
        filtre |= Q(email__iexact=e.strip())
    for u in User.objects.filter(filtre, is_active=True).exclude(pk=auteur.pk):
        if est_mineur(u) and s.visibilite == S.Visibilite.PRIVE:
            continue  # protection des mineurs : pas d'invitation dans un salon privé
        insc, cree = InscriptionSalon.objects.get_or_create(
            salon=s, user=u, defaults={"statut": InscriptionSalon.Statut.INVITE, "invite_par": auteur})
        if not cree and insc.statut == InscriptionSalon.Statut.DECLINE:
            insc.statut, insc.invite_par = InscriptionSalon.Statut.INVITE, auteur
            insc.save(update_fields=["statut", "invite_par"])
            cree = True
        if cree and not insc.exclu:
            nouveaux.add(u.pk)
    notifier(nouveaux, f"Invitation : {s.titre}",
             f"{nom(auteur)} vous invite à prier le {timezone.localtime(s.debut):%d/%m à %H:%M}.",
             {"type": "SALON_PRIERE", "salon_id": str(s.pk), "action": "invitation"})
    if nouveaux:
        tracer(s, "invitation", acteur=auteur, invites=len(nouveaux))
    return len(nouveaux)


class SalonsView(SalonsBase):
    throttle_scope = "salons-creation"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        maintenant = timezone.now()
        if request.query_params.get("vue") == "historique":
            return Response(self.historique(request, maintenant))
        qs = [s for s in self.visibles().filter(debut__gte=maintenant - timedelta(hours=6), debut__lte=maintenant + timedelta(days=60))
              .select_related("eglise", "groupe", "organisateur").prefetch_related("moderateurs")
              .annotate(nb_inscrits=Count("inscriptions", filter=Q(inscriptions__statut__in=["inscrit", "accepte"]),
                                          distinct=True),
                        nb_connectes=Count("inscriptions", filter=Q(inscriptions__connecte_depuis__isnull=False),
                                           distinct=True))
              if s.fin + (APRES_FIN if s.statut == S.Statut.EN_DIRECT else timedelta()) >= maintenant]
        return Response([salon(request, s, _mes(request.user, qs)) for s in qs[:100]])

    def historique(self, request, maintenant):
        """Séances passées ou annulées de l'utilisateur (organisées, co-animées ou suivies), 6 derniers mois.
        Jamais les salons d'autrui auxquels il n'a pas pris part ; une exclusion reste une exclusion."""
        u = request.user
        participe = InscriptionSalon.objects.filter(
            user=u, exclu=False, statut__in=[InscriptionSalon.Statut.INSCRIT, InscriptionSalon.Statut.ACCEPTE]
        ).values("salon_id")
        qs = (S.objects.filter(Q(organisateur=u) | Q(moderateurs=u) | Q(pk__in=participe),
                               Q(debut__lte=maintenant) | Q(annule=True), debut__gte=maintenant - timedelta(days=183))
              .exclude(pk__in=InscriptionSalon.objects.filter(user=u, exclu=True).values("salon_id"))
              .select_related("eglise", "groupe", "organisateur").prefetch_related("moderateurs")
              .annotate(nb_inscrits=Count("inscriptions", filter=Q(inscriptions__statut__in=["inscrit", "accepte"]),
                                          distinct=True))
              .distinct().order_by("-debut"))
        passes = [s for s in qs[:200] if s.annule or s.statut == S.Statut.TERMINE or s.fin < maintenant][:50]
        mes = _mes(u, passes)
        return [salon(request, s, mes) | {"connectes": 0} for s in passes]

    def post(self, request):
        from communaute.models import Adhesion
        from connais_eglise.balisage import est_spam
        if est_mineur(request.user):
            raise PermissionDenied("Les salons sont organisés par des membres majeurs.")
        ser = CreationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        if est_spam(f"{v['titre']} {v['sujets']}"):
            return Response({"titre": ["Contenu refusé."]}, status=400)
        maintenant = timezone.now()
        debut = v["debut"] or maintenant
        if debut < maintenant - timedelta(minutes=5) or debut > maintenant + timedelta(days=365):
            return Response({"debut": ["Date de début invalide."]}, status=400)
        a_venir = S.objects.filter(organisateur=request.user, annule=False, debut__gte=maintenant).count()
        if a_venir + v["occurrences"] > MAX_PROGRAMMES:
            return Response({"detail": f"{MAX_PROGRAMMES} salons à venir au plus par organisateur."}, status=400)
        groupe = None
        if v["visibilite"] == S.Visibilite.GROUPE:
            adhesion = Adhesion.objects.filter(user=request.user, groupe_id=v["groupe"], statut=Adhesion.Statut.ACTIF,
                                               groupe__actif=True).select_related("groupe").first()
            if adhesion is None:
                return Response({"groupe": ["Vous n'êtes pas membre de ce groupe."]}, status=400)
            groupe = adhesion.groupe
        if v["visibilite"] == S.Visibilite.ASSEMBLEE and not self.eglise_id:
            return Response({"visibilite": ["Aucune assemblée rattachée à votre compte."]}, status=400)
        occurrences = v["occurrences"] if v["recurrence"] != S.Recurrence.AUCUNE else 1
        crees = []
        with transaction.atomic():
            for i in range(occurrences):
                s = S(titre=v["titre"].strip(), sujets=v["sujets"].strip(), debut=debut + _decalage(v["recurrence"], i),
                      duree_minutes=v["duree_minutes"], visibilite=v["visibilite"], groupe=groupe,
                      eglise_id=self.eglise_id if v["visibilite"] == S.Visibilite.ASSEMBLEE else None,
                      mode=S.Mode.INTEGRE, organisateur=request.user, created_by=request.user, video=v["video"],
                      partage_ecran=v["partage_ecran"], discussion=v["discussion"], parole_libre=v["parole_libre"],
                      capacite=v["capacite"], recurrence=v["recurrence"])
                if crees:
                    s.serie = crees[0].serie
                s.save()
                InscriptionSalon.objects.create(salon=s, user=request.user)
                tracer(s, "creation", acteur=request.user)
                crees.append(s)
            if v["invites"]:
                for s in crees:
                    inviter(s, request.user, v["invites"])
            if groupe is not None:
                ids = set(Adhesion.objects.filter(groupe=groupe, statut=Adhesion.Statut.ACTIF)
                          .exclude(user=request.user).values_list("user_id", flat=True))
                notifier(ids, f"Salon de prière : {crees[0].titre}",
                         f"{groupe.nom} · {timezone.localtime(crees[0].debut):%d/%m à %H:%M}",
                         {"type": "SALON_PRIERE", "salon_id": str(crees[0].pk), "action": "publication"})
        s = self.detail(crees[0].pk)
        return Response({**salon(request, s, _mes(request.user, [s])), "occurrences": len(crees)},
                        status=status.HTTP_201_CREATED)


class ModificationSerializer(serializers.Serializer):
    titre = serializers.CharField(max_length=160)
    sujets = serializers.CharField(allow_blank=True, max_length=4000)
    debut = serializers.DateTimeField()
    duree_minutes = serializers.IntegerField(min_value=15, max_value=480)
    video = serializers.BooleanField()
    partage_ecran = serializers.BooleanField()
    discussion = serializers.BooleanField()
    parole_libre = serializers.BooleanField()
    capacite = serializers.IntegerField(min_value=2, max_value=500)


class SalonView(SalonsBase):
    def get(self, request, pk):
        s = self.detail(pk)
        data = salon(request, s, _mes(request.user, [s]))
        if data["animateur"]:
            data["participants"] = [
                {"id": i.user_id, "nom": nom(i.user), "photo": photo(i.user), "statut": i.statut, "exclu": i.exclu,
                 "connecte": i.connecte_depuis is not None, "moderateur": s.moderateurs.filter(pk=i.user_id).exists()}
                for i in s.inscriptions.select_related("user__fidele").order_by("created_at")[:MAX_INVITATIONS]]
        return Response(data)

    def patch(self, request, pk):
        s = self.detail(pk)
        self.exiger_animateur(s)
        ser = ModificationSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        horaire = any(k in ser.validated_data and ser.validated_data[k] != getattr(s, k) for k in ("debut", "duree_minutes"))
        for champ, valeur in ser.validated_data.items():
            setattr(s, champ, valeur)
        s.save()
        tracer(s, "modification", acteur=request.user, champs=sorted(ser.validated_data))
        if horaire:
            InscriptionSalon.objects.filter(salon=s).update(rappels=[], rappel_envoye=False)
            notifier(participants_ids(s) - {request.user.pk}, f"Salon modifié : {s.titre}",
                     f"Nouvel horaire : {timezone.localtime(s.debut):%d/%m à %H:%M}.",
                     {"type": "SALON_PRIERE", "salon_id": str(s.pk), "action": "modification"})
        return Response(salon(request, s, _mes(request.user, [s])))

    def delete(self, request, pk):
        """Annulation par l'organisateur (les participants sont prévenus ; la salle en cours est fermée)."""
        s = self.detail(pk)
        if s.organisateur_id != request.user.pk:
            raise PermissionDenied("Seul l'organisateur peut annuler le salon.")
        s.annule = True
        s.save(update_fields=["annule", "modifie_le"])
        tracer(s, "annulation", acteur=request.user)
        notifier(participants_ids(s) - {request.user.pk}, f"Salon annulé : {s.titre}",
                 f"Le salon du {timezone.localtime(s.debut):%d/%m à %H:%M} est annulé.",
                 {"type": "SALON_PRIERE", "salon_id": str(s.pk), "action": "annulation"})
        if s.mode == S.Mode.INTEGRE and s.statut == S.Statut.EN_DIRECT:
            try:
                livekit.fermer(s.salle)
            except livekit.ServiceIndisponible:
                logger.warning("Salle %s non fermée (serveur injoignable)", s.salle)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InscriptionSalonView(SalonsBase):
    def post(self, request, pk):
        s = self.detail(pk)
        if s.fin < timezone.now() or s.statut == S.Statut.TERMINE:
            return Response({"detail": "Ce salon est terminé."}, status=400)
        insc = InscriptionSalon.objects.filter(salon=s, user=request.user).first()
        if s.visibilite == S.Visibilite.PRIVE and insc is None and not s.est_animateur(request.user):
            raise PermissionDenied("Salon privé : sur invitation.")
        if insc is None:
            InscriptionSalon.objects.create(salon=s, user=request.user)
        elif insc.statut in (InscriptionSalon.Statut.INVITE, InscriptionSalon.Statut.DECLINE):
            insc.statut = InscriptionSalon.Statut.ACCEPTE
            insc.save(update_fields=["statut"])
        s = self.visibles().select_related("eglise", "groupe", "organisateur").prefetch_related("moderateurs").annotate(
            nb_inscrits=Count("inscriptions")).get(pk=pk)
        return Response(salon(request, s, _mes(request.user, [s])), status=status.HTTP_201_CREATED)

    def patch(self, request, pk):
        """Rappels de la séance (veille, 1 h, 15 min, 5 min, début) : activés par défaut, désactivables."""
        s = self.detail(pk)
        rappel = request.data.get("rappel")
        if not isinstance(rappel, bool):
            return Response({"rappel": ["Valeur booléenne attendue."]}, status=400)
        insc = InscriptionSalon.objects.filter(salon=s, user=request.user, exclu=False).first()
        if insc is None or not insc.participe:
            return Response({"detail": "Inscrivez-vous d'abord à la séance."}, status=400)
        insc.rappel_actif = rappel
        insc.save(update_fields=["rappel_actif"])
        return Response({"rappel": rappel})

    def delete(self, request, pk):
        InscriptionSalon.objects.filter(salon_id=pk, user=request.user, exclu=False).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class InviterSalonView(SalonsBase):
    throttle_scope = "salons-invitation"

    def post(self, request, pk):
        s = self.detail(pk)
        self.exiger_animateur(s)
        emails = request.data.get("emails") or []
        ser = serializers.ListField(child=serializers.EmailField(), max_length=50)
        try:
            emails = ser.to_internal_value(emails)
        except serializers.ValidationError as e:
            return Response({"emails": e.detail}, status=400)
        inviter(s, request.user, emails)
        return Response({"detail": "Invitations envoyées aux comptes correspondants."}, status=202)


class ReponseSalonView(SalonsBase):
    def post(self, request, pk):
        s = self.detail(pk)
        insc = get_object_or_404(InscriptionSalon, salon=s, user=request.user, exclu=False)
        accepter = request.data.get("accepter") in (True, "true", "1", 1)
        insc.statut = InscriptionSalon.Statut.ACCEPTE if accepter else InscriptionSalon.Statut.DECLINE
        insc.save(update_fields=["statut"])
        if s.organisateur_id and s.organisateur_id != request.user.pk:
            notifier({s.organisateur_id}, f"{nom(request.user)} {'participera' if accepter else 'ne pourra pas participer'}",
                     s.titre, {"type": "SALON_PRIERE", "salon_id": str(s.pk), "action": "reponse"})
        return Response(salon(request, s, _mes(request.user, [s])))


def sources_autorisees(s, user, animateur, parole=None):
    """Ce que le participant peut publier (il décide lui-même de l'activer)."""
    sources = set()
    if animateur or (s.parole_libre if parole is None else parole):
        sources.add("microphone")
    if s.video and not est_mineur(user):
        sources.add("camera")
    if s.partage_ecran and animateur:
        sources |= {"screen_share", "screen_share_audio"}
    return sources


class JetonView(SalonsBase):
    """Jeton d'entrée dans la salle intégrée (10 min pour rejoindre ; aucun droit d'administration)."""
    throttle_scope = "salons-jeton"

    def post(self, request, pk):
        s = self.detail(pk)
        if s.mode != S.Mode.INTEGRE:
            return Response({"detail": "Ce salon utilise un lien externe."}, status=400)
        if not livekit.configure():
            return Response({"detail": "La salle intégrée n'est pas encore disponible sur ce serveur."}, status=503)
        animateur = s.est_animateur(request.user)
        if not fenetre(s, animateur):
            return Response({"detail": "La salle ouvre 15 minutes avant le début."}, status=400)
        insc = InscriptionSalon.objects.filter(salon=s, user=request.user).first()
        if insc and insc.exclu:
            raise PermissionDenied("Vous ne pouvez plus rejoindre ce salon.")
        if s.visibilite == S.Visibilite.PRIVE and not animateur and insc is None:
            raise PermissionDenied("Salon privé : sur invitation.")
        if s.visibilite == S.Visibilite.PRIVE and est_mineur(request.user) and not animateur:
            raise PermissionDenied("Salon privé indisponible.")
        connectes = s.inscriptions.filter(connecte_depuis__isnull=False).exclude(user=request.user).count()
        if connectes >= s.capacite and not animateur:
            return Response({"detail": "Salon complet."}, status=409)
        if insc is None:
            insc = InscriptionSalon.objects.create(salon=s, user=request.user)
        elif insc.statut in (InscriptionSalon.Statut.INVITE, InscriptionSalon.Statut.DECLINE):
            insc.statut = InscriptionSalon.Statut.ACCEPTE
            insc.save(update_fields=["statut"])
        role = "organisateur" if s.organisateur_id == request.user.pk else ("moderateur" if animateur else "participant")
        sources = sources_autorisees(s, request.user, animateur)
        jeton = livekit.jeton_acces(user=request.user, nom=nom(request.user), salle=s.salle, sources=sources,
                                    metadata={"role": role, "photo": photo(request.user)})
        tracer(s, "jeton", acteur=request.user, role=role)
        return Response({"url": settings.LIVEKIT_URL, "jeton": jeton, "salle": s.salle, "photo": photo(request.user),
                         "identite": livekit.identite(request.user), "role": role, "sources": sorted(sources),
                         "discussion": s.discussion, "enregistrement": False})


class ModerationView(SalonsBase):
    """Modération par l'organisateur et les co-organisateurs : couper (jamais rallumer), retirer, exclure,
    donner ou retirer la parole, promouvoir co-organisateur, terminer la séance."""
    throttle_scope = "salons-moderation"
    ACTIONS = {"couper_micro", "couper_camera", "retirer", "exclure", "donner_parole", "retirer_parole",
               "promouvoir", "terminer"}

    def post(self, request, pk):
        s = self.detail(pk)
        self.exiger_animateur(s)
        action = request.data.get("action")
        if action not in self.ACTIONS:
            return Response({"action": [f"Parmi : {', '.join(sorted(self.ACTIONS))}."]}, status=400)
        if s.mode != S.Mode.INTEGRE:
            return Response({"detail": "Modération disponible dans les salles intégrées."}, status=400)
        cible = None
        if action != "terminer":
            cible = get_object_or_404(get_user_model(), pk=request.data.get("cible"))
            if cible.pk == s.organisateur_id and request.user.pk != s.organisateur_id:
                raise PermissionDenied("L'organisateur ne peut pas être modéré.")
            if not s.inscriptions.filter(user=cible).exists() and not s.est_animateur(cible):
                return Response({"cible": ["Ce membre ne participe pas au salon."]}, status=400)
        ident = livekit.identite(cible) if cible else None
        try:
            if action == "couper_micro":
                livekit.couper(s.salle, ident, "MICROPHONE")
            elif action == "couper_camera":
                livekit.couper(s.salle, ident, "CAMERA")
            elif action in ("retirer", "exclure"):
                if action == "exclure":
                    InscriptionSalon.objects.filter(salon=s, user=cible).update(exclu=True, connecte_depuis=None)
                    s.moderateurs.remove(cible)
                    from .live_bible import exclure_du_direct
                    exclure_du_direct(s.pk, cible.pk)
                livekit.retirer(s.salle, ident)
            elif action == "donner_parole":
                livekit.permissions(s.salle, ident, sources_autorisees(s, cible, s.est_animateur(cible), parole=True))
            elif action == "retirer_parole":
                livekit.permissions(s.salle, ident, sources_autorisees(s, cible, False, parole=False) - {"microphone"})
                livekit.couper(s.salle, ident, "MICROPHONE")
            elif action == "promouvoir":
                if request.user.pk != s.organisateur_id:
                    raise PermissionDenied("Seul l'organisateur nomme les co-organisateurs.")
                s.moderateurs.add(cible)
                # rôle visible tout de suite dans la salle (sans attendre un nouveau jeton)
                livekit.permissions(s.salle, ident, sources_autorisees(s, cible, True),
                                    metadata={"role": "moderateur", "photo": photo(cible)})
            elif action == "terminer":
                livekit.fermer(s.salle)
                s.statut, s.termine_le = S.Statut.TERMINE, timezone.now()
                s.save(update_fields=["statut", "termine_le", "modifie_le"])
        except livekit.ServiceIndisponible as e:
            if action not in ("exclure", "promouvoir"):
                return Response({"detail": str(e)}, status=503)
        tracer(s, f"moderation_{action}", acteur=request.user, cible=cible)
        return Response({"action": action, "cible": cible.pk if cible else None})


class ProjectionView(SalonsBase):
    """Lien de projection temporaire (lecture seule de la Live Bible, sans compte) pour un écran de salle."""

    def post(self, request, pk):
        s = self.detail(pk)
        self.exiger_animateur(s)
        jeton = signing.TimestampSigner(salt=SEL_PROJECTION).sign(str(s.pk))
        tracer(s, "projection", acteur=request.user)
        return Response({"url": f"{getattr(settings, 'SITE_ORIGIN', '').rstrip('/')}/portail/projection/{jeton}",
                         "jeton": jeton, "expire_dans": DUREE_PROJECTION})


def salon_de_projection(jeton):
    try:
        pk = int(signing.TimestampSigner(salt=SEL_PROJECTION).unsign(jeton, max_age=DUREE_PROJECTION))
    except (signing.BadSignature, ValueError):
        return None
    return S.objects.filter(pk=pk, annule=False).first()


@method_decorator(csrf_exempt, name="dispatch")
class WebhookLiveKitView(APIView):
    """Événements du serveur LiveKit (signés) : démarrage et fin de séance, présences. Idempotent."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        evenement = livekit.verifier_webhook(request.body, request.headers.get("Authorization", ""))
        if evenement is None:
            return Response(status=401)
        traiter_webhook(evenement)
        return Response({"ok": True})


def traiter_webhook(e):
    type_ = e.get("event", "")
    salle = (e.get("room") or {}).get("name")
    s = S.objects.filter(salle=salle).first() if salle else None
    if s is None:
        return False
    cle = e.get("id") or None
    try:
        with transaction.atomic():
            EvenementSalon.objects.create(salon=s, type=f"livekit_{type_}", cle_externe=cle,
                                          details={k: e.get(k) for k in ("createdAt",) if e.get(k)})
    except IntegrityError:
        return False  # déjà traité
    maintenant = timezone.now()
    uid = livekit.utilisateur_de((e.get("participant") or {}).get("identity"))
    if type_ == "room_started":
        S.objects.filter(pk=s.pk).update(statut=S.Statut.EN_DIRECT, demarre_le=s.demarre_le or maintenant)
    elif type_ == "room_finished":
        # Salle vidée : séance terminée seulement après l'heure de fin (sinon on peut revenir dans le créneau)
        if maintenant >= s.fin:
            S.objects.filter(pk=s.pk).update(statut=S.Statut.TERMINE, termine_le=maintenant)
        elif s.statut != S.Statut.TERMINE:
            S.objects.filter(pk=s.pk).update(statut=S.Statut.PROGRAMME)
        for i in s.inscriptions.filter(connecte_depuis__isnull=False):
            i.duree_presence += int((maintenant - i.connecte_depuis).total_seconds())
            i.connecte_depuis = None
            i.save(update_fields=["duree_presence", "connecte_depuis"])
    elif type_ == "participant_joined" and uid:
        i = s.inscriptions.filter(user_id=uid).first()
        if i:
            i.present_le = i.present_le or maintenant
            i.connecte_depuis = maintenant
            i.save(update_fields=["present_le", "connecte_depuis"])
        if s.statut == S.Statut.PROGRAMME:
            S.objects.filter(pk=s.pk).update(statut=S.Statut.EN_DIRECT, demarre_le=maintenant)
    elif type_ == "participant_left" and uid:
        i = s.inscriptions.filter(user_id=uid, connecte_depuis__isnull=False).first()
        if i:
            i.duree_presence += int((maintenant - i.connecte_depuis).total_seconds())
            i.connecte_depuis = None
            i.save(update_fields=["duree_presence", "connecte_depuis"])
        from .live_bible import participant_parti
        participant_parti(s.pk, uid)
    return True
