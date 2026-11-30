"""API v2 mobile du réseau social (JWT). Tout est conditionné au flag « reseau_social » de l'utilisateur.

Visibilité d'une publication : non masquée (sauf pour son auteur), auteur non bloqué (dans les deux sens), et
- hors groupe : « toute la communauté », ou « mon assemblée » si l'auteur et le lecteur partagent l'assemblée ;
- dans un groupe : groupe public actif, ou groupe dont le lecteur est membre actif."""
from django.db import transaction
from django.db.models import Count, IntegerField, OuterRef, Prefetch, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from django.conf import settings
from rest_framework.pagination import CursorPagination, PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from rbac.services import flags_for

from . import apercus, partage_universel
from .models import (Adhesion, Blocage, Commentaire, Groupe, PartagePublication, PreferencesCommunaute, Publication,
                     PublicationImage, PublicationMedia, Reaction, ReactionCommentaire, Signalement, VuePublication)

MAX_IMAGES = 4
MAX_IMAGE_OCTETS = 5 * 1024 * 1024
FORMATS = {"jpeg", "jpg", "png", "webp"}
MAX_MEDIAS = 1  # une vidéo, un audio ou un PDF par publication


def _limite_mo(type_):
    return {"video": getattr(settings, "COMMUNAUTE_VIDEO_MAX_MO", 50), "audio": getattr(settings, "COMMUNAUTE_AUDIO_MAX_MO", 20),
            "pdf": getattr(settings, "COMMUNAUTE_PDF_MAX_MO", 15)}[type_]


# Extension → (type, MIME) ; la signature binaire est vérifiée en plus (un fichier renommé est refusé)
MEDIAS = {"mp4": ("video", "video/mp4"), "m4v": ("video", "video/mp4"), "mov": ("video", "video/quicktime"),
          "webm": ("video", "video/webm"), "mp3": ("audio", "audio/mpeg"), "m4a": ("audio", "audio/mp4"),
          "aac": ("audio", "audio/aac"), "ogg": ("audio", "audio/ogg"), "wav": ("audio", "audio/wav"), "pdf": ("pdf", "application/pdf")}


def signature_valide(extension, entete):
    """Contrôle des premiers octets du fichier envoyé selon son extension."""
    if extension in ("mp4", "m4v", "mov", "m4a"):
        return entete[4:8] == b"ftyp"
    if extension == "webm":
        return entete[:4] == b"\x1a\x45\xdf\xa3"
    if extension == "mp3":
        return entete[:3] == b"ID3" or (len(entete) > 1 and entete[0] == 0xFF and entete[1] & 0xE0 == 0xE0)
    if extension == "aac":
        return len(entete) > 1 and entete[0] == 0xFF and entete[1] & 0xF0 == 0xF0
    if extension == "ogg":
        return entete[:4] == b"OggS"
    if extension == "wav":
        return entete[:4] == b"RIFF" and entete[8:12] == b"WAVE"
    if extension == "pdf":
        return entete[:5] == b"%PDF-"
    return False


def _nom(u):
    return (u.get_full_name() or u.username).strip() if u else None


def bloques_de(user):
    """Utilisateurs avec qui `user` a un blocage, dans un sens ou dans l'autre."""
    ids = set()
    for a, b in Blocage.objects.filter(Q(bloqueur=user) | Q(bloque=user)).values_list("bloqueur_id", "bloque_id"):
        ids.add(b if a == user.pk else a)
    return ids


def groupes_de(user):
    return set(Adhesion.objects.filter(user=user, statut=Adhesion.Statut.ACTIF).values_list("groupe_id", flat=True))


def publications_visibles(user):
    f = getattr(user, "fidele", None)
    eglise = f.eglise_id if f else None
    regles = (Q(groupe__isnull=True, visibilite__in=[Publication.Visibilite.TOUS, Publication.Visibilite.PUBLIC])
              | Q(groupe__visibilite=Groupe.Visibilite.PUBLIC, groupe__actif=True)
              | Q(groupe_id__in=groupes_de(user)))
    if eglise:
        regles |= Q(groupe__isnull=True, visibilite=Publication.Visibilite.ASSEMBLEE, eglise_id=eglise)
    return (Publication.objects.filter(Q(masque=False) | Q(auteur=user))
            .exclude(auteur_id__in=bloques_de(user)).filter(regles | Q(auteur=user)))


class CommunauteView(APIView):
    permission_classes = [IsAuthenticated]
    flags_requis = ("reseau_social",)  # l'un d'eux suffit

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        flags = flags_for(request.user)
        if not any(flags.get(f) for f in self.flags_requis):
            raise PermissionDenied("Le réseau social n'est pas encore ouvert pour votre assemblée.")


# Signaler et bloquer doivent rester possibles dès qu'un espace d'échange est ouvert (messagerie seule, par exemple)
ESPACES_SOCIAUX = ("reseau_social", "messagerie", "stories")


def _auteur(request, u):
    f = getattr(u, "fidele", None)
    return {"id": u.pk, "nom": _nom(u), "photo": request.build_absolute_uri(f.photo.url) if f and f.photo else None,
            "eglise": f.eglise.name if f and f.eglise_id else None}


def lien_publication(p):
    """Lien permanent : ouvre l'application (lien d'application Android vérifié) ou, à défaut, le portail web —
    lisible sans compte si la publication est publique, sinon après connexion (visibilité vérifiée)."""
    return f"{getattr(settings, 'SITE_ORIGIN', '').rstrip('/')}/portail/p/{p.pk}"


def reseau_ouvert():
    from rbac.models import FeatureFlag
    return FeatureFlag.objects.filter(code="reseau_social", enabled=True).exists()


def publications_publiques():
    """Lisibles sans compte : choix explicite « Public » de l'auteur, hors groupe, non masquées, auteur actif.
    Jamais : « Toute la communauté » (membres), assemblée, groupes, demandes de prière."""
    return Publication.objects.filter(visibilite=Publication.Visibilite.PUBLIC, groupe__isnull=True, masque=False,
                                      auteur__is_active=True)


def _compte(modele, **filtre):
    return Coalesce(Subquery(modele.objects.filter(publication=OuterRef("pk"), **filtre).order_by().values("publication")
                             .annotate(n=Count("pk")).values("n")[:1], output_field=IntegerField()), 0)


def _origine(request, o, visibles):
    """Publication d'origine d'une republication : présentée seulement si le lecteur peut la voir."""
    if o is None:
        return {"indisponible": True, "motif": "La publication d'origine a été supprimée."}
    if o.pk not in visibles:
        return {"indisponible": True, "motif": "La publication d'origine n'est pas visible pour vous."}
    return {"id": o.pk, "auteur": _auteur(request, o.auteur), "texte": o.texte,
            "images": [request.build_absolute_uri(i.image.url) for i in o.images.all()],
            "medias": [{"type": m.type, "url": request.build_absolute_uri(m.fichier.url), "nom": m.nom, "taille": m.taille,
                        "mime": m.mime} for m in o.medias.all()],
            "liens": apercus.apercus_pour([o.texte])[o.texte], "created_at": o.created_at, "visibilite": o.visibilite,
            "groupe": {"id": o.groupe_id, "nom": o.groupe.nom} if o.groupe_id else None, "lien": lien_publication(o)}


def presenter(request, p, liens=None, origines=None, visibles=None):
    compteurs = {}
    ma_reaction = None
    for r in p.reactions.all():
        compteurs[r.type] = compteurs.get(r.type, 0) + 1
        if r.user_id == request.user.pk:
            ma_reaction = r.type
    return {
        "id": p.pk, "auteur": _auteur(request, p.auteur), "texte": p.texte,
        "images": [request.build_absolute_uri(i.image.url) for i in p.images.all()],
        "groupe": {"id": p.groupe_id, "nom": p.groupe.nom} if p.groupe_id else None,
        "visibilite": p.visibilite, "created_at": p.created_at, "reactions": compteurs, "ma_reaction": ma_reaction,
        "commentaires": getattr(p, "nb_commentaires", None), "est_auteur": p.auteur_id == request.user.pk,
        "masque": p.masque if p.auteur_id == request.user.pk else False,
        # Fil modernisé : aperçus des liens du texte, pièces jointes, lien partageable
        "liens": apercus.apercus_pour([p.texte])[p.texte] if liens is None else liens,
        "medias": [{"type": m.type, "url": request.build_absolute_uri(m.fichier.url), "nom": m.nom, "taille": m.taille,
                    "mime": m.mime} for m in p.medias.all()],
        "lien": lien_publication(p),
        # Compteurs réels : vues (membres et visiteurs du lien public, une fois chacun), republications, actions de
        # partage (internes effectives + ouvertures d'applications externes, dont l'envoi n'est pas mesurable)
        "compteurs": {"vues": getattr(p, "nb_vues", 0), "republications": getattr(p, "nb_republications", 0),
                      "partages": getattr(p, "nb_partages", 0)},
        "partageable_public": p.visibilite == Publication.Visibilite.PUBLIC and not p.groupe_id,
        # Partage universel : carte du contenu partagé, recalculée avec les droits du lecteur
        "contenu": partage_universel.carte(request, p.contenu) if p.contenu else None,
        "origine": (_origine(request, (_origines(request, [p]) if origines is None else origines).get(p.origine_id),
                             _visibles_pour(request, [p]) if visibles is None else visibles)
                    if p.republication else None),
    }


def _origines(request, publications):
    ids = {p.origine_id for p in publications if p.origine_id}
    if not ids:
        return {}
    return {o.pk: o for o in _avec_details(Publication.objects.filter(pk__in=ids))}


def _visibles_pour(request, publications):
    ids = {p.origine_id for p in publications if p.origine_id}
    if not ids or not request.user.is_authenticated:
        return set(publications_publiques().filter(pk__in=ids).values_list("pk", flat=True)) if ids else set()
    return set(publications_visibles(request.user).filter(pk__in=ids).values_list("pk", flat=True))


def presenter_page(request, publications):
    """Page du fil : aperçus des liens et publications d'origine en un minimum de requêtes."""
    liens = apercus.apercus_pour([p.texte for p in publications])
    origines = _origines(request, publications)
    visibles = _visibles_pour(request, publications)
    return [presenter(request, p, liens[p.texte], origines, visibles) for p in publications]


class FilPagination(PageNumberPagination):
    """Pagination par numéro de page : versions publiées de l'application (ordre stable néanmoins)."""
    page_size = 20
    max_page_size = 50
    page_size_query_param = "page_size"


class FilCurseur(CursorPagination):
    """Défilement infini : curseur sur (created_at DESC, id DESC), aucun doublon ni saut quand le fil bouge."""
    page_size = 20
    max_page_size = 50
    page_size_query_param = "page_size"
    ordering = ("-created_at", "-id")


def pagination_fil(request):
    q = request.query_params
    return FilCurseur() if "cursor" in q or q.get("pagination") == "curseur" else FilPagination()


def _requete_fil(request, qs):
    groupe = request.query_params.get("groupe")
    if groupe and groupe.isdigit():
        qs = qs.filter(groupe_id=int(groupe))
    elif request.query_params.get("auteur", "").isdigit():
        qs = qs.filter(auteur_id=int(request.query_params["auteur"]))
    return qs


def _avec_details(qs):
    return (qs.select_related("auteur__fidele__eglise", "groupe")
            .prefetch_related("images", "reactions", "medias")
            .annotate(nb_commentaires=Count("commentaires", filter=Q(commentaires__masque=False), distinct=True),
                      nb_vues=_compte(VuePublication), nb_partages=_compte(PartagePublication),
                      nb_republications=Coalesce(Subquery(Publication.objects.filter(origine=OuterRef("pk"), masque=False)
                                                          .order_by().values("origine").annotate(n=Count("pk")).values("n")[:1],
                                                          output_field=IntegerField()), 0)))


class PublicationSerializer(serializers.Serializer):
    texte = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
    visibilite = serializers.ChoiceField(Publication.Visibilite.choices, required=False,
                                         default=Publication.Visibilite.TOUS)
    groupe = serializers.PrimaryKeyRelatedField(queryset=Groupe.objects.filter(actif=True), required=False,
                                                allow_null=True)
    images = serializers.ListField(child=serializers.ImageField(), required=False, default=list,
                                   max_length=MAX_IMAGES)
    medias = serializers.ListField(child=serializers.FileField(), required=False, default=list, max_length=MAX_MEDIAS)

    def validate_medias(self, fichiers):
        for f in fichiers:
            extension = (f.name.rsplit(".", 1)[-1] if "." in f.name else "").lower()
            if extension not in MEDIAS:
                raise serializers.ValidationError("Formats acceptés : MP4, MOV, WebM, MP3, M4A, AAC, OGG, WAV, PDF.")
            type_, _mime = MEDIAS[extension]
            if f.size > _limite_mo(type_) * 1024 * 1024:
                raise serializers.ValidationError(f"Fichier trop volumineux ({_limite_mo(type_)} Mo au plus).")
            entete = f.read(16)
            f.seek(0)
            if not signature_valide(extension, entete):
                raise serializers.ValidationError("Le contenu du fichier ne correspond pas à son format.")
        return fichiers

    def validate_images(self, images):
        for img in images:
            if img.size > MAX_IMAGE_OCTETS:
                raise serializers.ValidationError("Chaque photo doit faire moins de 5 Mo.")
            if (img.name.rsplit(".", 1)[-1] or "").lower() not in FORMATS:
                raise serializers.ValidationError("Formats acceptés : JPEG, PNG, WebP.")
        return images

    def validate(self, data):
        if not data.get("texte", "").strip() and not data.get("images") and not data.get("medias"):
            raise serializers.ValidationError("Écrivez un message ou ajoutez une photo, une vidéo, un audio ou un PDF.")
        return data


class FilView(CommunauteView):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request):
        qs = _avec_details(_requete_fil(request, publications_visibles(request.user))).order_by("-created_at", "-id")
        pagination = pagination_fil(request)
        page = pagination.paginate_queryset(qs, request, view=self)
        return pagination.get_paginated_response(presenter_page(request, page))

    def post(self, request):
        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        images = request.FILES.getlist("images") if hasattr(request.FILES, "getlist") else []
        medias = request.FILES.getlist("medias") if hasattr(request.FILES, "getlist") else []
        ser = PublicationSerializer(data={**{k: data.get(k) for k in ("texte", "visibilite", "groupe") if k in data},
                                          "images": images, "medias": medias})
        ser.is_valid(raise_exception=True)
        v = ser.validated_data
        groupe = v.get("groupe")
        if groupe and not Adhesion.objects.filter(groupe=groupe, user=request.user,
                                                  statut=Adhesion.Statut.ACTIF).exists():
            raise PermissionDenied("Rejoignez ce groupe pour y publier.")
        f = getattr(request.user, "fidele", None)
        with transaction.atomic():
            p = Publication.objects.create(auteur=request.user, texte=v["texte"].strip(), groupe=groupe,
                                           visibilite=v["visibilite"], eglise_id=f.eglise_id if f else None)
            for i, img in enumerate(v["images"]):
                PublicationImage.objects.create(publication=p, image=img, ordre=i)
            for i, f in enumerate(v["medias"]):
                type_, mime = MEDIAS[f.name.rsplit(".", 1)[-1].lower()]
                PublicationMedia.objects.create(publication=p, type=type_, fichier=f, nom=f.name[:200], taille=f.size,
                                                mime=mime, ordre=i)
        p = _avec_details(Publication.objects.all()).get(pk=p.pk)
        return Response(presenter(request, p), status=status.HTTP_201_CREATED)


class FilNouveautesView(CommunauteView):
    """Nombre de publications plus récentes que `apres` (identifiant de la première publication affichée)."""

    def get(self, request):
        apres = request.query_params.get("apres", "")
        if not apres.isdigit():
            return Response({"apres": ["Identifiant attendu."]}, status=400)
        qs = _requete_fil(request, publications_visibles(request.user))
        ancre = Publication.objects.filter(pk=int(apres)).values("created_at", "id").first()
        if ancre is None:
            return Response({"nouvelles": 0})
        n = qs.filter(Q(created_at__gt=ancre["created_at"]) | Q(created_at=ancre["created_at"], id__gt=ancre["id"])) \
            .exclude(auteur=request.user).count()
        return Response({"nouvelles": min(n, 99)})


class ApercuView(CommunauteView):
    """Aperçu d'un lien pendant la rédaction (récupération immédiate, mise en cache)."""
    throttle_scope = "communaute-apercu"

    def post(self, request):
        from .models import ApercuLien
        try:
            url = apercus.normaliser(str(request.data.get("url") or "")[:2000])
        except apercus.LienRefuse as e:
            return Response({"url": [str(e)]}, status=400)
        k = apercus.cle(url)
        o, _ = ApercuLien.objects.get_or_create(cle=k, defaults={"url": url, "type": apercus.classer(url)["type"]})
        if o.statut != ApercuLien.Statut.OK or apercus.a_rafraichir(o):
            o = apercus.actualiser(k)
        if o.statut != ApercuLien.Statut.OK:
            return Response(apercus.provisoire(url, "erreur") | {"erreur": o.erreur})
        return Response(apercus.depuis_modele(o))


class PublicationView(CommunauteView):
    def objet(self, request, pk):
        return get_object_or_404(publications_visibles(request.user), pk=pk)

    def get(self, request, pk):
        """Publication seule (lien partagé, notification) : mêmes règles de visibilité que le fil ; compte une vue."""
        p = get_object_or_404(_avec_details(publications_visibles(request.user)), pk=pk)
        if p.auteur_id != request.user.pk:
            VuePublication.objects.get_or_create(publication=p, user=request.user)
            p = _avec_details(Publication.objects.all()).get(pk=pk)
        return Response(presenter(request, p))

    def delete(self, request, pk):
        p = self.objet(request, pk)
        if p.auteur_id != request.user.pk:
            raise PermissionDenied("Seul l'auteur peut supprimer sa publication.")
        p.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def notifier_republication(origine, auteur):
    """L'auteur d'origine est prévenu d'une republication interne (prénom seulement), s'il ne l'a pas désactivé."""
    from django.db import transaction

    from abmci.services.notifications import push_inapp_notification
    if origine.auteur_id == auteur.pk or not PreferencesCommunaute.de(origine.auteur_id).notif_republications:
        return
    prenom = (auteur.first_name or "Un membre").strip()

    def envoyer():
        try:
            push_inapp_notification([origine.auteur_id], type="REPUBLICATION", title="Publication republiée",
                                    body=f"{prenom} a republié votre publication.",
                                    data={"type": "REPUBLICATION", "publication": origine.pk})
        except Exception:  # la republication est enregistrée même si la notification échoue
            pass
    transaction.on_commit(envoyer)


def republier(user, o, texte="", groupe=None, visibilite=None, compter=True):
    """Republication de `o` par `user` (avec commentaire, éventuellement dans un groupe). L'auteur et la publication
    d'origine sont conservés ; la visibilité ne peut jamais être plus large que celle de l'original. Lève
    PermissionDenied (règle non respectée) ; renvoie la republication créée."""
    if o.republication and o.origine_id:
        # Republier une republication : l'original, à condition que le lecteur puisse le voir lui-même
        o = publications_visibles(user).filter(pk=o.origine_id).select_related("groupe").first()
        if o is None:
            raise PermissionDenied("La publication d'origine n'est pas disponible.")
    if o.republication or o.masque:
        raise PermissionDenied("Cette publication ne peut pas être republiée.")
    if groupe is not None and not Adhesion.objects.filter(groupe=groupe, user=user, statut=Adhesion.Statut.ACTIF).exists():
        raise PermissionDenied("Rejoignez ce groupe pour y partager.")
    visibilite = visibilite or Publication.Visibilite.TOUS
    f = getattr(user, "fidele", None)
    eglise = f.eglise_id if f else None
    # Règles : jamais plus large que l'original
    if o.groupe_id and (o.groupe.visibilite != Groupe.Visibilite.PUBLIC or not o.groupe.actif):
        if not groupe or groupe.pk != o.groupe_id:
            raise PermissionDenied("Publication d'un groupe restreint : partage possible seulement dans ce groupe.")
    if o.visibilite == Publication.Visibilite.ASSEMBLEE:
        if groupe or o.eglise_id != eglise:
            raise PermissionDenied("Publication réservée à son assemblée : republication possible seulement dans cette assemblée.")
        visibilite = Publication.Visibilite.ASSEMBLEE
    if visibilite == Publication.Visibilite.PUBLIC and (o.visibilite != Publication.Visibilite.PUBLIC or o.groupe_id):
        visibilite = Publication.Visibilite.TOUS  # une publication réservée aux membres ne devient jamais publique
    if groupe:
        visibilite = Publication.Visibilite.TOUS
    from django.db import transaction
    with transaction.atomic():
        r = Publication.objects.create(auteur=user, texte=texte, groupe=groupe, visibilite=visibilite,
                                       eglise_id=eglise, origine=o, republication=True)
        if compter:
            PartagePublication.objects.create(publication=o, user=user,
                                              canal=PartagePublication.Canal.GROUPE if groupe else PartagePublication.Canal.REPUBLICATION)
    notifier_republication(o, user)
    return r


class RepublierView(PublicationView):
    """Republier (avec ou sans commentaire), éventuellement dans un groupe (voir `republier`)."""
    throttle_scope = "communaute-ecriture"

    def post(self, request, pk):
        o = self.objet(request, pk)
        texte = str(request.data.get("texte") or "").strip()[:5000]
        groupe_id = request.data.get("groupe")
        groupe = None
        if groupe_id not in (None, "", 0, "0"):
            groupe = get_object_or_404(Groupe, pk=groupe_id, actif=True)
        visibilite = request.data.get("visibilite") or Publication.Visibilite.TOUS
        if visibilite not in Publication.Visibilite.values:
            return Response({"visibilite": ["Visibilité inconnue."]}, status=400)
        r = republier(request.user, o, texte, groupe, visibilite)
        return Response(presenter(request, _avec_details(Publication.objects.all()).get(pk=r.pk)), status=status.HTTP_201_CREATED)


class PartageView(PublicationView):
    """Action de partage (envoi en message, ou ouverture d'une application externe / copie du lien). L'envoi réel hors
    d'Alliance Connect n'est pas confirmé : le compteur présente des actions de partage, pas des envois."""
    throttle_scope = "communaute-partage"
    EXTERNES = {"whatsapp", "facebook", "telegram", "sms", "copie", "natif"}

    def post(self, request, pk):
        o = self.objet(request, pk)
        canal = str(request.data.get("canal") or "")
        if canal not in self.EXTERNES | {"messagerie"}:
            return Response({"canal": ["Canal inconnu."]}, status=400)
        if canal in self.EXTERNES and o.groupe_id and o.groupe.visibilite != Groupe.Visibilite.PUBLIC:
            raise PermissionDenied("Publication d'un groupe restreint : pas de partage hors de l'application.")
        PartagePublication.objects.create(publication=o, user=request.user, canal=canal)
        return Response({"partages": PartagePublication.objects.filter(publication=o).count()}, status=status.HTTP_201_CREATED)


class VuesView(CommunauteView):
    """Publications vues dans le fil (au moins une seconde à l'écran) : une vue par membre et par publication."""

    def post(self, request):
        brut = request.data.get("ids")
        ids = [int(i) for i in (brut if isinstance(brut, list) else [])[:50] if str(i).isdigit()]
        visibles = publications_visibles(request.user).filter(pk__in=ids).exclude(auteur=request.user).values_list("pk", flat=True)
        VuePublication.objects.bulk_create([VuePublication(publication_id=i, user=request.user) for i in visibles],
                                           ignore_conflicts=True)
        return Response({"enregistrees": len(visibles)})


class PreferencesView(CommunauteView):
    """Notifications du réseau social (republications, commentaires de mes publications)."""
    CHAMPS = ("notif_republications", "notif_commentaires")

    def get(self, request):
        p = PreferencesCommunaute.de(request.user.pk)
        return Response({c: getattr(p, c) for c in self.CHAMPS})

    def patch(self, request):
        p = PreferencesCommunaute.de(request.user.pk)
        for c in self.CHAMPS:
            if isinstance(request.data.get(c), bool):
                setattr(p, c, request.data[c])
        p.save()
        return Response({c: getattr(p, c) for c in self.CHAMPS})


class PublicationPubliqueView(APIView):
    """Lien permanent ouvert sans compte : publications « Public » seulement (choix explicite de l'auteur). Les
    autres répondent 404 sans rien révéler (ni auteur, ni existence)."""
    permission_classes = []
    authentication_classes = []
    throttle_scope = "portail-public"

    def get(self, request, pk):
        if not reseau_ouvert():
            raise Http404
        p = get_object_or_404(_avec_details(publications_publiques()), pk=pk)
        cle_ = (request.headers.get("X-Visiteur") or "")[:64]
        if len(cle_) >= 16:  # identifiant aléatoire du navigateur (aucune donnée personnelle), une vue par visiteur
            import hashlib
            VuePublication.objects.get_or_create(publication=p, user=None,
                                                 cle=hashlib.sha256(f"{p.pk}:{cle_}".encode()).hexdigest())
            p = _avec_details(publications_publiques()).get(pk=pk)
        d = presenter(request, p)
        for prive in ("ma_reaction", "est_auteur", "masque"):
            d.pop(prive, None)
        d["auteur"] = {k: d["auteur"][k] for k in ("nom", "photo", "eglise")}
        if isinstance(d.get("origine"), dict) and "auteur" in d["origine"]:
            d["origine"]["auteur"] = {k: d["origine"]["auteur"][k] for k in ("nom", "photo", "eglise")}
        return Response(d)


class ReactionView(PublicationView):
    def post(self, request, pk):
        p = self.objet(request, pk)
        type_ = request.data.get("type", Reaction.Type.AMEN)
        if type_ not in Reaction.Type.values:
            return Response({"type": ["Réaction inconnue."]}, status=400)
        Reaction.objects.update_or_create(publication=p, user=request.user, defaults={"type": type_})
        return Response({"ma_reaction": type_})

    def delete(self, request, pk):
        p = self.objet(request, pk)
        Reaction.objects.filter(publication=p, user=request.user).delete()
        return Response({"ma_reaction": None})


def notifier_commentaire(publication, auteur):
    """L'auteur de la publication est prévenu d'un nouveau commentaire (prénom seulement, sans le contenu)."""
    from django.db import transaction

    from abmci.services.notifications import push_inapp_notification

    prenom = (auteur.first_name or "Un membre").strip()
    if not PreferencesCommunaute.de(publication.auteur_id).notif_commentaires:
        return

    def envoyer():
        try:
            push_inapp_notification([publication.auteur_id], type="COMMENTAIRE", title="Nouveau commentaire",
                                    body=f"{prenom} a commenté votre publication.",
                                    data={"type": "COMMENTAIRE", "publication": publication.pk})
        except Exception:  # le commentaire est enregistré même si la notification échoue
            pass
    transaction.on_commit(envoyer)


class CommentairesView(PublicationView):
    throttle_scope = "communaute-ecriture"

    def get_throttles(self):
        return super().get_throttles() if self.request.method == "POST" else []

    def get(self, request, pk):
        p = self.objet(request, pk)
        qs = (p.commentaires.filter(Q(masque=False) | Q(auteur=request.user))
              .exclude(auteur_id__in=bloques_de(request.user)).select_related("auteur__fidele__eglise")
              .prefetch_related("reactions"))
        return Response([{"id": c.pk, "auteur": _auteur(request, c.auteur), "texte": c.texte, "created_at": c.created_at,
                          "supprimable": c.auteur_id == request.user.pk or p.auteur_id == request.user.pk,
                          **_reactions_commentaire(request, c)}
                         for c in qs])

    def post(self, request, pk):
        p = self.objet(request, pk)
        texte = (request.data.get("texte") or "").strip()
        if not texte or len(texte) > 2000:
            return Response({"texte": ["Commentaire vide ou trop long (2 000 caractères au plus)."]}, status=400)
        c = Commentaire.objects.create(publication=p, auteur=request.user, texte=texte)
        if p.auteur_id != request.user.pk:
            notifier_commentaire(p, request.user)
        return Response({"id": c.pk, "auteur": _auteur(request, request.user), "texte": c.texte,
                         "created_at": c.created_at, "supprimable": True}, status=status.HTTP_201_CREATED)


def _reactions_commentaire(request, c):
    compteurs, mienne = {}, None
    for r in c.reactions.all():
        compteurs[r.type] = compteurs.get(r.type, 0) + 1
        if r.user_id == request.user.pk:
            mienne = r.type
    return {"reactions": compteurs, "ma_reaction": mienne}


class ReactionCommentaireView(CommunauteView):
    """Réagir à un commentaire visible (POST {type}) ou retirer sa réaction (DELETE)."""

    def _commentaire(self, request, pk):
        return get_object_or_404(Commentaire.objects.filter(Q(masque=False) | Q(auteur=request.user))
                                 .exclude(auteur_id__in=bloques_de(request.user)), pk=pk,
                                 publication__in=publications_visibles(request.user))

    def post(self, request, pk):
        c = self._commentaire(request, pk)
        type_ = request.data.get("type")
        if type_ not in Reaction.Type.values:
            return Response({"type": ["Réaction inconnue."]}, status=400)
        ReactionCommentaire.objects.update_or_create(commentaire=c, user=request.user, defaults={"type": type_})
        return Response(_reactions_commentaire(request, c))

    def delete(self, request, pk):
        c = self._commentaire(request, pk)
        ReactionCommentaire.objects.filter(commentaire=c, user=request.user).delete()
        return Response(_reactions_commentaire(request, c))


class CommentaireView(CommunauteView):
    def delete(self, request, pk):
        c = get_object_or_404(Commentaire.objects.select_related("publication"), pk=pk,
                              publication__in=publications_visibles(request.user))
        if request.user.pk not in (c.auteur_id, c.publication.auteur_id):
            raise PermissionDenied("Vous ne pouvez pas supprimer ce commentaire.")
        c.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class SignalementView(CommunauteView):
    throttle_scope = "communaute-ecriture"
    flags_requis = ESPACES_SOCIAUX

    def post(self, request):
        motif = request.data.get("motif")
        if motif not in Signalement.Motif.values:
            return Response({"motif": ["Choisissez un motif."]}, status=400)
        cible = {}
        if str(request.data.get("publication", "")).isdigit():
            cible["publication"] = get_object_or_404(publications_visibles(request.user),
                                                     pk=int(request.data["publication"]))
        elif str(request.data.get("commentaire", "")).isdigit():
            cible["commentaire"] = get_object_or_404(Commentaire, pk=int(request.data["commentaire"]),
                                                     publication__in=publications_visibles(request.user))
        elif str(request.data.get("message", "")).isdigit():
            from messagerie.models import Message
            cible["message"] = get_object_or_404(Message, pk=int(request.data["message"]),
                                                 conversation__participants__user=request.user)
        elif str(request.data.get("story", "")).isdigit():
            from .stories import stories_visibles
            cible["story"] = get_object_or_404(stories_visibles(request.user), pk=int(request.data["story"]))
        elif str(request.data.get("utilisateur", "")).isdigit():
            from django.contrib.auth import get_user_model
            cible["utilisateur"] = get_object_or_404(get_user_model(), pk=int(request.data["utilisateur"]))
        else:
            return Response({"detail": "Précisez ce que vous signalez."}, status=400)
        deja = Signalement.objects.filter(auteur=request.user, statut=Signalement.Statut.OUVERT, **cible).exists()
        if not deja:
            Signalement.objects.create(auteur=request.user, motif=motif,
                                       details=(request.data.get("details") or "")[:1000], **cible)
        return Response({"detail": "Merci : un modérateur va examiner ce signalement."}, status=status.HTTP_201_CREATED)


class BlocagesView(CommunauteView):
    flags_requis = ESPACES_SOCIAUX

    def get(self, request):
        return Response([{"id": b.bloque_id, "nom": _nom(b.bloque), "depuis": b.created_at}
                         for b in Blocage.objects.filter(bloqueur=request.user).select_related("bloque")])

    def post(self, request):
        from django.contrib.auth import get_user_model
        cible = get_object_or_404(get_user_model(), pk=request.data.get("utilisateur") or 0)
        if cible.pk == request.user.pk:
            return Response({"utilisateur": ["Vous ne pouvez pas vous bloquer vous-même."]}, status=400)
        Blocage.objects.get_or_create(bloqueur=request.user, bloque=cible)
        return Response({"detail": f"{_nom(cible)} est bloqué(e) : vous ne verrez plus ses contenus."},
                        status=status.HTTP_201_CREATED)


class BlocageView(CommunauteView):
    flags_requis = ESPACES_SOCIAUX

    def delete(self, request, user_id):
        Blocage.objects.filter(bloqueur=request.user, bloque_id=user_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


def _groupe(g, statut=None, role=None):
    return {"id": g.pk, "nom": g.nom, "description": g.description, "categorie": g.categorie,
            "categorie_label": g.get_categorie_display(), "visibilite": g.visibilite,
            "eglise": g.eglise.name if g.eglise_id else None, "membres": getattr(g, "nb_membres", None),
            "mon_statut": statut, "mon_role": role}


class GroupesView(CommunauteView):
    def get(self, request):
        f = getattr(request.user, "fidele", None)
        qs = Groupe.objects.filter(actif=True).filter(Q(eglise__isnull=True) | Q(eglise_id=getattr(f, "eglise_id", None))
                                                      | Q(adhesions__user=request.user)).distinct()
        if request.query_params.get("q"):
            qs = qs.filter(nom__icontains=request.query_params["q"])
        if request.query_params.get("categorie") in Groupe.Categorie.values:
            qs = qs.filter(categorie=request.query_params["categorie"])
        qs = qs.select_related("eglise").annotate(
            nb_membres=Count("adhesions", filter=Q(adhesions__statut=Adhesion.Statut.ACTIF), distinct=True))
        miennes = {a.groupe_id: a for a in Adhesion.objects.filter(user=request.user)}
        return Response({
            "categories": [{"id": k, "name": v} for k, v in Groupe.Categorie.choices],
            "results": [_groupe(g, getattr(miennes.get(g.pk), "statut", None), getattr(miennes.get(g.pk), "role", None))
                        for g in qs],
        })


class AdhesionView(CommunauteView):
    def post(self, request, pk, action):
        g = get_object_or_404(Groupe, pk=pk, actif=True)
        if action == "rejoindre":
            statut = Adhesion.Statut.ACTIF if g.visibilite == Groupe.Visibilite.PUBLIC else Adhesion.Statut.EN_ATTENTE
            a, _ = Adhesion.objects.get_or_create(groupe=g, user=request.user, defaults={"statut": statut})
            return Response({"mon_statut": a.statut, "mon_role": a.role})
        if action == "quitter":
            Adhesion.objects.filter(groupe=g, user=request.user).delete()
            return Response({"mon_statut": None, "mon_role": None})
        return Response(status=404)
