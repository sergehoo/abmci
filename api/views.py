from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import os
import re
import uuid
from datetime import timedelta
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib.gis.geos import Point
from django.contrib.gis.measure import Distance, D

from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import IntegrityError, transaction, models
from django.db.models import Q, Prefetch
from django.http import JsonResponse, HttpRequest, HttpResponseRedirect, HttpResponse, response
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.utils.decorators import method_decorator
from django.utils.html import escape
from django.utils.http import http_date
from django.utils.timezone import now
from django.views import View
from django.views.decorators.cache import cache_page
from django.views.decorators.csrf import csrf_exempt
from rest_framework import generics, permissions, status, viewsets, mixins, pagination, filters, decorators
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import NotFound
from rest_framework.pagination import PageNumberPagination, LimitOffsetPagination
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly, AllowAny
from rest_framework.response import Response
from django.contrib.auth import get_user_model
from allauth.account.models import EmailAddress, EmailConfirmation, EmailConfirmationHMAC
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
from rest_framework.views import APIView
from django.contrib.gis.db.models.functions import Distance

from abmci.services.notifications import notify_new_comment
from abmci.services.paystack import ps_verify, verify_webhook_signature
from api.serializers import UserSerializer, FideleSerializer, FideleCreateUpdateSerializer, \
    UserProfileCompletionSerializer, ParticipationEvenementSerializer, VerseDuJourSerializer, EvenementListSerializer, \
    PrayerCommentSerializer, PrayerCategorySerializer, PrayerRequestSerializer, NotificationSerializer, \
    DeviceSerializer, BibleVersionSerializer, BibleVerseSerializer, BibleTagCreateSerializer, BannerSerializer, \
    CreateIntentSerializer, DonationCategorySerializer, EgliseSerializer, EgliseListSerializer, ProblemReportSerializer, \
    ProblemCategorySerializer, UserNotificationSerializer, UserProfileSerializer, AnnuaireSerializer, \
    FormationSerializer, FormationDetailSerializer, MesInscriptionsSerializer
from formation.models import Formation, FormationInscription
from event.models import ParticipationEvenement, Evenement
from fidele.care.permissions import IsReporterOrStaffSameChurch
from fidele.models import Department, Fonction, Location, MembreType, Role
from fidele.models import Fidele, UserProfileCompletion, Eglise, PrayerComment, PrayerRequest, PrayerLike, \
    PrayerCategory, Notification, Device, BibleVersion, BibleVerse, BibleTag, Banner, Donation, DonationCategory, \
    AccountDeletionRequest, VerseOfDay, ProblemReport, ProblemCategory, NotificationUser
from django_filters.rest_framework import DjangoFilterBackend

# from .models import Fidele, UserProfileCompletion
# from .serializers import (
#     UserSerializer,
#     FideleSerializer,
#     FideleCreateUpdateSerializer,
#     UserProfileCompletionSerializer
# )

User = get_user_model()
logger = logging.getLogger(__name__)

schema_view = get_schema_view(
    openapi.Info(
        title="API Documentation",
        default_version='v1',
        description="API for mobile application",
    ),
    public=True,
)


# class UserDetailView(generics.RetrieveUpdateAPIView):
#     serializer_class = UserSerializer
#     permission_classes = [permissions.IsAuthenticated]
#
#     def get_object(self):
#         return self.request.user


class FideleScopedQuerysetMixin:
    """Le staff voit tous les fidèles ; un utilisateur standard ne voit que sa propre fiche."""

    def get_queryset(self):
        qs = Fidele.objects.select_related('user')
        if self.request.user.is_staff:
            return qs.all()
        return qs.filter(user=self.request.user)


class FideleListView(FideleScopedQuerysetMixin, generics.ListAPIView):
    serializer_class = FideleSerializer
    permission_classes = [permissions.IsAuthenticated]


class FideleDetailView(FideleScopedQuerysetMixin, generics.RetrieveUpdateAPIView):
    serializer_class = FideleSerializer
    permission_classes = [permissions.IsAuthenticated]


class FideleCreateView(generics.CreateAPIView):
    queryset = Fidele.objects.all()
    serializer_class = FideleCreateUpdateSerializer
    permission_classes = [permissions.IsAdminUser]

    def perform_create(self, serializer):
        fidele = serializer.save()
        # Créer un profil de complétion pour le nouvel utilisateur
        UserProfileCompletion.objects.get_or_create(user=fidele.user)


class ProfileCompletionView(generics.RetrieveUpdateAPIView):
    serializer_class = UserProfileCompletionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        user = self.request.user
        profile, created = UserProfileCompletion.objects.get_or_create(user=user)
        return profile


class VerifyEmailView(generics.GenericAPIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request, *args, **kwargs):
        key = kwargs.get('key') or ''
        # EmailAddress n'a pas de champ « key » : la clé est celle d'une confirmation allauth (HMAC ou en base)
        confirmation = (EmailConfirmationHMAC.from_key(key)
                        or EmailConfirmation.from_key(key))

        # confirm() renvoie None si l'adresse était déjà vérifiée : c'est aussi un succès
        if confirmation and (confirmation.confirm(request) or confirmation.email_address.verified):
            return Response({'detail': 'Email vérifié avec succès.'}, status=status.HTTP_200_OK)
        return Response({'detail': 'Lien de vérification invalide.'}, status=status.HTTP_400_BAD_REQUEST)


class PasswordResetConfirmRedirectView(View):
    """
    Vue ultra-légère :
    - satisfait reverse('password_reset_confirm') pour dj-rest-auth
    - redirige vers le deeplink mobile (app links) sinon fallback web
    """

    # uidb64 : base64 url-safe ; token Django : "<horodatage base36>-<hash>"
    UID_RE = re.compile(r"^[0-9A-Za-z_\-]{1,64}$")
    TOKEN_RE = re.compile(r"^[0-9A-Za-z]{1,13}-[0-9A-Za-z]{1,128}$")

    def get(self, request, uidb64, token):
        if not (self.UID_RE.match(uidb64) and self.TOKEN_RE.match(token)):
            return HttpResponse("Lien de réinitialisation invalide.", status=400, content_type="text/plain; charset=utf-8")

        query = urlencode({"uid": uidb64, "token": token})
        # Deep link mobile (schéma custom ou app links)
        mobile_deeplink = f"allianceconnect://reset-password?{query}"

        # Fallback web (peut être ta page React/Vue/Template ou une route Flutter Web)
        web_fallback = f"https://administration.abmci.com/app/reset-password?{query}"

        html = f"""
<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <title>Réinitialisation du mot de passe</title>
  <meta http-equiv="refresh" content="0; url={escape(mobile_deeplink)}">
  <script>
    // Tentative immédiate vers l'app, puis fallback web si rien n’ouvre
    setTimeout(function(){{ window.location = {json.dumps(web_fallback)}; }}, 600);
  </script>
</head>
<body>
  <p>Redirection en cours… Si rien ne se passe, <a href="{escape(web_fallback)}">cliquez ici</a>.</p>
</body>
</html>
"""
        return HttpResponse(html)


def _verify_signed_qr(payload_b64: str) -> str | None:
    """
    FACULTATIF : si vous décidez d’encoder dans le QR un payload signé plutôt que le simple code.
    Le QR contiendrait par ex. base64url({"code":"EVT123","exp":1699999999,"sig":<hmac>})
    Retourne event_code si signature OK et non expiré, sinon None.
    """
    try:
        raw = base64.urlsafe_b64decode(payload_b64 + '=' * (-len(payload_b64) % 4))
        data = json.loads(raw.decode('utf-8'))
        msg = f"{data['code']}.{data['exp']}".encode('utf-8')
        sig = base64.urlsafe_b64decode(data['sig'] + '=' * (-len(data['sig']) % 4))
        expected = hmac.new(settings.SECRET_KEY.encode('utf-8'), msg, hashlib.sha256).digest()
        if not hmac.compare_digest(sig, expected):
            return None
        if timezone.now().timestamp() > float(data['exp']):
            return None
        return data['code']
    except Exception:
        return None


class ScanQRCodeAPIView(APIView):
    """
    POST /api/scan-qr/<event_code>/
    (ou POST avec body={"qr":"<payload_b64>"} si vous utilisez la variante signée)
    - QR actif : [start - 15min, end + 6h]
    - idempotent : renvoie 200 si déjà présent
    - throttle scope : qr-scan
    """
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = 'qr-scan'

    # Fenêtres (ajustez si besoin)
    ALLOW_BEFORE_MIN = 15
    ALLOW_AFTER_MIN = 6 * 60

    def post(self, request, event_code=None):
        # Variante SIGNÉE (décommentez pour l’utiliser côté app mobile et ici)
        # if 'qr' in request.data:
        #     decoded_code = _verify_signed_qr(request.data['qr'])
        #     if not decoded_code:
        #         return Response({"detail": "QR invalide ou expiré."}, status=400)
        #     event_code = decoded_code

        evenement = get_object_or_404(Evenement, code=event_code)
        fidele = get_object_or_404(Fidele, user=request.user)

        now = timezone.now()
        start = evenement.date_debut
        end = evenement.date_fin

        # Un QR dont la date n’est pas encore arrivée ne peut pas être scanné
        if now < (start - timedelta(minutes=self.ALLOW_BEFORE_MIN)):
            return Response(
                {"detail": "Le QR code n’est pas encore actif."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Optionnel : interdiction après fin + marge
        if now > (end + timedelta(minutes=self.ALLOW_AFTER_MIN)):
            return Response(
                {"detail": "Le QR code a expiré."},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            with transaction.atomic():
                participation, created = ParticipationEvenement.objects.get_or_create(
                    fidele=fidele,
                    evenement=evenement,
                    defaults={'qr_code_scanned': True}
                )

                if created:
                    # ➜ Ici, abonnez l’utilisateur aux notifications de l’évènement si besoin
                    self._schedule_pre_event_notifications(evenement, fidele)
                    serializer = ParticipationEvenementSerializer(participation, context={'request': request})
                    return Response(serializer.data, status=status.HTTP_201_CREATED)

                # Idempotent : déjà enregistré → 200
                return Response({"detail": "Présence déjà enregistrée."}, status=status.HTTP_200_OK)

        except IntegrityError:
            # Contrainte unique_together : déjà enregistré
            return Response({"detail": "Présence déjà enregistrée."}, status=status.HTTP_200_OK)

    def _schedule_pre_event_notifications(self, evenement: Evenement, fidele: Fidele):
        """
        Hook pour planifier des notifications (24h / 3h / 30min avant).
        Implémentez avec Celery/Beat, django-q, APScheduler, etc.
        Exemple (Celery) :
            from .tasks import notify_one
            for delta in [timedelta(hours=24), timedelta(hours=3), timedelta(minutes=30)]:
                eta = evenement.date_debut - delta
                if eta > timezone.now():
                    notify_one.apply_async(kwargs={'fidele_id': fidele.id, 'event_id': evenement.id}, eta=eta)
        """
        pass


class ParticipationListCreateView(generics.ListCreateAPIView):
    """
    GET /api/participations/  : liste des participations de l’utilisateur
    POST /api/participations/ : crée une participation (cas administratif si besoin)
    """
    serializer_class = ParticipationEvenementSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        fidele = get_object_or_404(Fidele, user=self.request.user)
        return (ParticipationEvenement.objects
                .filter(fidele=fidele)
                .select_related('evenement')
                .order_by('-date'))

    def perform_create(self, serializer):
        fidele = get_object_or_404(Fidele, user=self.request.user)
        serializer.save(fidele=fidele, qr_code_scanned=True)


class VerseDuJourView(generics.RetrieveAPIView):
    serializer_class = VerseDuJourSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        u = self.request.user
        eglise_id = getattr(getattr(u, 'fidele', None), 'eglise_id', None)
        if not eglise_id:
            raise NotFound("Aucune église liée")

        today = timezone.localdate()
        vod = VerseOfDay.objects.filter(eglise_id=eglise_id, date=today).first()
        if vod:
            # Retourner un objet “fake” avec les 3 champs attendus
            vod.verse_du_jour = vod.text
            vod.verse_reference = vod.reference
            vod.verse_date = vod.date
            return vod  # adapter le serializer si besoin

        # fallback sur Eglise si pas de VOD
        return get_object_or_404(Eglise, pk=eglise_id)


DEFAULT_HORIZON_DAYS = 60


class UpcomingEventsView(generics.ListAPIView):
    serializer_class = EvenementListSerializer
    permission_classes = [permissions.IsAuthenticated]  # on filtre par l’église du fidèle
    scope = "upcoming"  # "upcoming" | "past" | "all"

    def get_queryset(self):
        user = self.request.user
        fidele = getattr(user, "fidele", None)

        # Sans église rattachée : liste vide (auparavant ValidationError Django non gérée → 500)
        if not fidele or not fidele.eglise_id:
            return Evenement.objects.none()

        now = timezone.now()
        qs = Evenement.objects.select_related("eglise", "type").filter(eglise_id=fidele.eglise_id)
        if self.scope == "upcoming":
            try:
                days = int(self.request.query_params.get("days", DEFAULT_HORIZON_DAYS))
            except (TypeError, ValueError):
                days = DEFAULT_HORIZON_DAYS
            until = now + timezone.timedelta(days=days)
            qs = qs.filter(
                date_fin__gte=now,  # pas encore fini
                date_debut__lte=until,  # dans l’horizon
            ).order_by("date_debut", "id")
        elif self.scope == "past":
            qs = qs.filter(date_fin__lt=now).order_by("-date_debut", "-id")
        else:
            qs = qs.order_by("-date_debut", "-id")

        # Filtres optionnels
        type_id = self.request.query_params.get("type_id")
        if type_id:
            qs = qs.filter(type_id=type_id)

        q = self.request.query_params.get("q")
        if q:
            qs = qs.filter(Q(titre__icontains=q) | Q(lieu__icontains=q))

        return qs


class PastEventsView(UpcomingEventsView):
    """Événements terminés de l'église du fidèle (plus récents d'abord)."""
    scope = "past"


class AllEventsView(UpcomingEventsView):
    """Tous les événements de l'église du fidèle."""
    scope = "all"


class UpcomingEventsHomeView(UpcomingEventsView):
    """Version allégée pour l’accueil — renvoie les N prochains (3 par défaut)."""

    def list(self, request, *args, **kwargs):
        limit = int(request.query_params.get("limit", 6))
        self.pagination_class = None  # pas de pagination, on limite directement
        queryset = self.filter_queryset(self.get_queryset())[:limit]
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)


class IsOwnerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS: return True
        return getattr(obj, 'user_id', None) == request.user.id


class PrayerCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = PrayerCategory.objects.all()
    serializer_class = PrayerCategorySerializer
    permission_classes = [permissions.AllowAny]


class PrayerRequestViewSet(viewsets.ModelViewSet):
    serializer_class = PrayerRequestSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrReadOnly]
    parser_classes = [MultiPartParser, FormParser]  # pour audio

    def get_queryset(self):
        # Chargement optimal des relations
        user = self.request.user
        # Contenus masqués par la modération : visibles de leur seul auteur
        visibles = models.Q(masque=False) | models.Q(user=user)
        # Demandes privées (réservées aux pasteurs) : jamais sur le mur, sauf pour leur auteur
        qs = PrayerRequest.objects.filter(visibles).filter(models.Q(prive=False) | models.Q(user=user)) \
            .select_related('user', 'category') \
            .prefetch_related(
            'likes',
            Prefetch('comments',
                     queryset=PrayerComment.objects.filter(visibles).select_related('user')
                     .only('id', 'content', 'created_at', 'user_id', 'prayer_id')
                     )
        )

        # Filtres
        t = self.request.query_params.get('type')
        q = self.request.query_params.get('q')
        if t in {'PR', 'EX', 'IN'}:
            qs = qs.filter(prayer_type=t)
        if self.request.query_params.get('exaucees') == '1':
            qs = qs.filter(exaucee=True)
        if q:
            qs = qs.filter(
                models.Q(title__icontains=q) |
                models.Q(content__icontains=q)
            )
        return qs.order_by('-created_at')

    # action comments
    @action(
        detail=True, methods=['get', 'post'],
        permission_classes=[permissions.IsAuthenticated],
        parser_classes=[JSONParser, FormParser, MultiPartParser],
    )
    def comments(self, request, pk=None):
        prayer = self.get_object()

        if request.method == 'GET':
            qs = (PrayerComment.objects
                  .filter(prayer_id=prayer.id)
                  .filter(models.Q(masque=False) | models.Q(user=request.user))
                  .select_related('user')
                  .order_by('created_at'))
            data = PrayerCommentSerializer(qs, many=True).data
            return Response(data)

        # POST
        ser = PrayerCommentSerializer(data=request.data)
        if not ser.is_valid():
            # LOG + réponse explicite
            print('comment validation errors:', ser.errors)  # ou logger.warning(...)
            return Response(ser.errors, status=status.HTTP_400_BAD_REQUEST)
        ser.save(prayer=prayer, user=request.user)
        return Response(ser.data, status=status.HTTP_201_CREATED)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated])
    def like(self, request, pk=None):
        prayer = self.get_object()
        like, created = PrayerLike.objects.get_or_create(prayer=prayer, user=request.user)
        if not created:
            like.delete()
            return Response({
                'status': 'unliked',
                'likes_count': prayer.likes.count(),
                'has_liked': False
            }, status=200)
        return Response({
            'status': 'liked',
            'likes_count': prayer.likes.count(),
            'has_liked': True
        }, status=201)

    @action(detail=True, methods=['post'], permission_classes=[permissions.IsAuthenticated],
            parser_classes=[JSONParser, FormParser, MultiPartParser])
    def exaucee(self, request, pk=None):
        """Témoignage d'exaucement : réservé à l'auteur de la demande."""
        from fidele.temoignages import TEMOIGNAGE_MAX, marquer_exaucee
        prayer = self.get_object()
        if prayer.user_id != request.user.id:
            return Response({'detail': "Seul l'auteur peut témoigner de l'exaucement."}, status=status.HTTP_403_FORBIDDEN)
        temoignage = str(request.data.get('temoignage') or '')
        if len(temoignage) > TEMOIGNAGE_MAX:
            return Response({'temoignage': [f'{TEMOIGNAGE_MAX} caractères au plus.']}, status=status.HTTP_400_BAD_REQUEST)
        marquer_exaucee(prayer, temoignage)
        return Response(self.get_serializer(self.get_queryset().get(pk=prayer.pk)).data)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        return ctx


class PrayerCommentViewSet(viewsets.ModelViewSet):
    serializer_class = PrayerCommentSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwnerOrReadOnly]

    def get_queryset(self):
        return PrayerComment.objects.filter(user=self.request.user).select_related('user', 'prayer')

    def perform_create(self, serializer):
        prayer = get_object_or_404(PrayerRequest, pk=self.request.data.get('prayer'))
        # La notification est envoyée par le signal post_save de PrayerComment
        serializer.save(user=self.request.user, prayer=prayer)


class DeviceViewSet(viewsets.ModelViewSet):
    serializer_class = DeviceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Device.objects.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        # Upsert par token : le validateur d'unicité du serializer renvoyait 400 quand l'app
        # réenregistrait un token déjà connu (réinstallation, changement de compte sur l'appareil).
        token = str(request.data.get('token') or '').strip()
        platform = request.data.get('platform') or 'android'
        if not token:
            return Response({'token': ['Ce champ est obligatoire.']}, status=status.HTTP_400_BAD_REQUEST)
        if platform not in ('android', 'ios'):
            return Response({'platform': ['Valeur invalide.']}, status=status.HTTP_400_BAD_REQUEST)
        device, created = Device.objects.update_or_create(
            token=token, defaults={'user': request.user, 'platform': platform})
        return Response(DeviceSerializer(device).data,
                        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class NotificationPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


# views.py
# class NotificationViewSet(viewsets.ModelViewSet):
#     serializer_class = NotificationSerializer
#     permission_classes = [permissions.IsAuthenticated]
#     pagination_class = NotificationPagination
#     http_method_names = ["get", "post", "delete", "head", "options"]
#
#     def get_queryset(self):
#         qs = Notification.objects.filter(user=self.request.user)
#
#         unread = str(self.request.query_params.get("unread", "")).lower()
#         if unread in ("1", "true", "yes"):
#             qs = qs.filter(is_read=False)
#
#         ntype = self.request.query_params.get("type")
#         if ntype:
#             qs = qs.filter(type=ntype)
#
#         after = self.request.query_params.get("after")
#         before = self.request.query_params.get("before")
#         if after:
#             dt = parse_datetime(after)
#             if dt:
#                 qs = qs.filter(created_at__gte=dt)
#         if before:
#             dt = parse_datetime(before)
#             if dt:
#                 qs = qs.filter(created_at__lte=dt)
#
#         return qs.order_by("-created_at")
#
#     @action(detail=False, methods=["get"], url_path="unread-count")
#     def unread_count(self, request):
#         count = self.get_queryset().filter(is_read=False).count()
#         return Response({"count": count}, status=status.HTTP_200_OK)
#
#     @action(detail=False, methods=["post"], url_path="mark-all-read")
#     def mark_all_read(self, request):
#         count = self.get_queryset().filter(is_read=False).update(is_read=True)
#         return Response({"updated": count}, status=status.HTTP_200_OK)
#
#     @action(detail=True, methods=["post"], url_path="mark-read")
#     def mark_read(self, request, pk=None):
#         notif = self.get_queryset().filter(pk=pk).first()
#         if not notif:
#             return Response(status=status.HTTP_404_NOT_FOUND)
#         if not notif.is_read:
#             notif.is_read = True
#             notif.save(update_fields=["is_read"])
#         return Response({"ok": True}, status=status.HTTP_200_OK)

class UserNotificationViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Liste et actions sur les notifications d'un utilisateur donné
    (basé sur le modèle NotificationUser).
    """

    serializer_class = UserNotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = NotificationPagination  # optionnel, si tu veux la même pagination que l’autre

    def get_queryset(self):
        """
        On part de NotificationUser filtré par user,
        puis on applique les filtres éventuels (?unread, ?type, ?after, ?before).
        """
        qs = (
            NotificationUser.objects
            .filter(user=self.request.user)
            .select_related("notification")
        )

        # ?unread=true / 1 / yes
        unread = str(self.request.query_params.get("unread", "")).lower()
        if unread in ("1", "true", "yes"):
            qs = qs.filter(is_read=False)

        # ?type=COMMENT_NEW, EVENT, ...
        ntype = self.request.query_params.get("type")
        if ntype:
            # le type est sur Notification, pas sur NotificationUser
            qs = qs.filter(notification__type=ntype)

        # Filtres temporels sur la date de création de la "vraie" notif
        after = self.request.query_params.get("after")
        before = self.request.query_params.get("before")
        if after:
            dt = parse_datetime(after)
            if dt:
                qs = qs.filter(notification__created_at__gte=dt)
        if before:
            dt = parse_datetime(before)
            if dt:
                qs = qs.filter(notification__created_at__lte=dt)

        return qs.order_by("-notification__created_at")

    # ---------- Compteur de non-lues ----------

    @decorators.action(detail=False, methods=["get"], url_path="unread-count")
    def unread_count(self, request):
        """
        GET /notifications/unread-count/
        → { "count": 3 }
        """
        count = NotificationUser.objects.filter(
            user=request.user,
            is_read=False,
        ).count()
        return Response({"count": count}, status=status.HTTP_200_OK)

    # ---------- Tout marquer comme lu ----------

    @decorators.action(detail=False, methods=["post"], url_path="mark-all-read")
    def mark_all_read(self, request):
        """
        POST /notifications/mark-all-read/
        """
        updated = NotificationUser.objects.filter(
            user=request.user,
            is_read=False,
        ).update(is_read=True, read_at=timezone.now())
        return Response({"updated": updated}, status=status.HTTP_200_OK)

    # ---------- Une seule notification lue ----------

    @decorators.action(detail=True, methods=["post"], url_path="mark-read")
    def mark_read(self, request, pk=None):
        """
        POST /notifications/{id}/mark-read/
        Ici {id} = id de NotificationUser, pas de Notification.
        """
        try:
            obj = self.get_queryset().get(pk=pk)
        except NotificationUser.DoesNotExist:
            return Response(status=status.HTTP_404_NOT_FOUND)

        if not obj.is_read:
            obj.is_read = True
            obj.read_at = timezone.now()
            obj.save(update_fields=["is_read", "read_at"])

        return Response({"ok": True}, status=status.HTTP_200_OK)

class BibleVersionViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = BibleVersion.objects.all()
    serializer_class = BibleVersionSerializer
    permission_classes = [permissions.AllowAny]

    @action(detail=True, methods=["get"], url_path="verses")
    def verses(self, request, pk=None):
        """/bible/versions/<id>/verses/?updated_after=ISO8601&page=1"""
        version = self.get_object()
        qs = BibleVerse.objects.filter(version=version)

        ua = request.query_params.get("updated_after")
        if ua:
            dt = parse_datetime(ua)
            if dt:
                qs = qs.filter(updated_at__gt=dt)

        # filtres optionnels pour des téléchargements ciblés
        b = request.query_params.get("book")
        if b: qs = qs.filter(book=b)
        ch = request.query_params.get("chapter")
        if ch: qs = qs.filter(chapter=int(ch))

        qs = qs.order_by("book", "chapter", "verse")

        page = self.paginate_queryset(qs)
        ser = BibleVerseSerializer(page, many=True)
        return self.get_paginated_response(ser.data)

    def get_queryset(self):
        return BibleVersion.objects.all().order_by('code')


class BibleVerseViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = BibleVerse.objects.all().select_related("version")
    serializer_class = BibleVerseSerializer
    pagination_class = PageNumberPagination
    permission_classes = [permissions.AllowAny]

    def list(self, request, *args, **kwargs):
        """Endpoint global optionnel: /bible/verses/?version=LSG&updated_after=..."""
        qs = self.get_queryset()
        v = request.query_params.get("version")
        if v: qs = qs.filter(version__code=v)
        ua = request.query_params.get("updated_after")
        if ua:
            dt = parse_datetime(ua)
            if dt:
                qs = qs.filter(updated_at__gt=dt)
        b = request.query_params.get("book")
        if b: qs = qs.filter(book=b)
        ch = request.query_params.get("chapter")
        if ch: qs = qs.filter(chapter=int(ch))

        qs = qs.order_by("book", "chapter", "verse")
        page = self.paginate_queryset(qs)
        ser = self.get_serializer(page, many=True)
        return self.get_paginated_response(ser.data)


class BibleTagViewSet(viewsets.GenericViewSet):
    queryset = BibleTag.objects.select_related('sender', 'recipient')
    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        return BibleTagCreateSerializer

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data, context={'request': request})
        ser.is_valid(raise_exception=True)
        tag = ser.save()
        return Response({'id': tag.id}, status=status.HTTP_201_CREATED)


class BannerPagination(LimitOffsetPagination):
    default_limit = 20
    max_limit = 100


class BannerListView(generics.ListAPIView):
    """
    GET /api/banners/?active=true|false (par défaut true)
    Query params: limit, offset (pagination)
    Renvoie ETag + Cache-Control.
    """
    serializer_class = BannerSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = BannerPagination

    def get_queryset(self):
        qs = Banner.objects.all()
        active_param = self.request.query_params.get("active", "true").lower()
        if active_param in ("1", "true", "yes"):
            qs = qs.filter(active=True)
        return qs.order_by("order", "-updated_at")

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()

        # ETag basé sur le max(updated_at) + count
        last_upd = qs.order_by("-updated_at").values_list("updated_at", flat=True).first()
        count = qs.count()
        base = f"{last_upd.isoformat() if last_upd else 'none'}:{count}"
        etag = hashlib.md5(base.encode("utf-8")).hexdigest()

        # Gestion If-None-Match -> 304 si identique
        if_none_match = request.META.get("HTTP_IF_NONE_MATCH")
        if if_none_match and if_none_match.strip('"') == etag:
            resp = Response(status=304)
            resp["ETag"] = f'"{etag}"'
            resp["Cache-Control"] = "public, max-age=60"  # 1 min côté client
            return resp

        page = self.paginate_queryset(qs)
        serializer = self.get_serializer(page, many=True, context={"request": request})
        resp = self.get_paginated_response(serializer.data)

        # Entêtes cache
        resp["ETag"] = f'"{etag}"'
        resp["Cache-Control"] = "public, max-age=60"
        resp["Last-Modified"] = http_date((last_upd or now()).timestamp())
        return resp


PAYSTACK_SECRET = os.getenv('PAYSTACK_SECRET_KEY', getattr(settings, 'PAYSTACK_SECRET_KEY', ''))


class CategoryListView(generics.ListAPIView):
    # La catégorie « financement participatif » ne s'utilise qu'à travers une campagne (lot 07)
    queryset = DonationCategory.objects.exclude(code='financement-participatif').order_by('name')
    serializer_class = DonationCategorySerializer
    permission_classes = [permissions.IsAuthenticated]


class CreateIntentView(generics.GenericAPIView):
    serializer_class = CreateIntentSerializer
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        if not PAYSTACK_SECRET:
            return Response({'detail': 'Paystack secret non configuré'}, status=500)

        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        data = s.validated_data

        try:
            category = DonationCategory.objects.get(id=data['category_id'])
        except DonationCategory.DoesNotExist:
            return Response({'detail': 'Catégorie inconnue'}, status=400)

        reference = f"DON-{uuid.uuid4().hex[:16].upper()}"

        init_url = "https://api.paystack.co/transaction/initialize"
        currency = data.get('currency', 'XOF')

        payload = {
            # Paystack attend les "base units" -> *100
            "amount": int(data['amount']) * 100,
            "email": request.user.email or "noreply@example.com",
            "reference": reference,
            "callback_url": settings.SITE_URL.rstrip('/') + "/donations/thanks/",
            "currency": currency,
        }
        headers = {"Authorization": f"Bearer {PAYSTACK_SECRET}"}

        r = requests.post(init_url, json=payload, headers=headers, timeout=30)
        if r.status_code not in (200, 201):
            return Response({'detail': 'Erreur Paystack', 'body': r.text}, status=502)

        resp = r.json()
        if not resp.get('status'):
            return Response({'detail': 'Init Paystack échouée', 'body': resp}, status=502)

        auth_url = resp['data']['authorization_url']

        Donation.objects.create(
            user=request.user if not data['anonymous'] else None,
            anonymous=data['anonymous'],
            category=category,
            amount=int(data['amount']),
            recurrence=data.get('recurrence', 'none'),
            payment_method=data.get('payment_method', 'paystack'),
            reference=reference,
            authorization_url=auth_url,
            status='pending',
        )

        return Response({
            'reference': reference,
            'authorization_url': auth_url,
        }, status=status.HTTP_201_CREATED)


class PaystackWebhookView(generics.GenericAPIView):
    # Pas d'auth utilisateur : l'authenticité est garantie par la signature HMAC x-paystack-signature
    authentication_classes = []
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        # La signature porte sur le corps brut : à lire avant request.data
        if not verify_webhook_signature(request.body, request.headers.get('X-Paystack-Signature')):
            logger.warning("Webhook Paystack rejeté : signature absente ou invalide")
            return Response({'detail': 'Signature invalide'}, status=status.HTTP_401_UNAUTHORIZED)

        event = request.data
        event_type = event.get('event')
        data = event.get('data') or {}

        reference = data.get('reference')
        status_ps = data.get('status')

        if not reference:
            return Response(status=200)

        if str(reference).startswith('BIL-'):
            # Billetterie : traitement idempotent (montant et devise contrôlés, commande verrouillée)
            from billetterie import services as billetterie
            if event_type == 'charge.success' and status_ps == 'success':
                billetterie.confirmer(reference, data.get('amount'), data.get('currency'), origine='webhook')
            elif status_ps in ('failed', 'abandoned'):
                billetterie.liberer(reference, 'echouee', 'webhook', status_ps)
            return Response(status=200)

        try:
            d = Donation.objects.get(reference=reference)
        except Donation.DoesNotExist:
            return Response(status=200)

        if d.status == 'success':
            return Response(status=200)

        if event_type == 'charge.success' and status_ps == 'success':
            # Le montant payé (unités de base ×100) doit correspondre à l'intention créée
            if str(data.get('amount')) != str(int(d.amount) * 100):
                logger.warning("Webhook Paystack : montant incohérent pour la donation %s", d.pk)
                return Response(status=200)
            d.status = 'success'
            d.paid_at = timezone.now()
            d.save(update_fields=['status', 'paid_at'])
            if d.user_id:
                notifier_don_confirme(d)
        elif status_ps in ('failed', 'abandoned'):
            d.status = status_ps
            d.save(update_fields=['status'])

        return Response(status=200)


def notifier_don_confirme(don):
    """Le donateur est prévenu (in-app + push) que son don est confirmé et que le reçu est disponible."""
    from abmci.services.notifications import push_inapp_notification
    from fidele.recus import montant

    def envoyer():
        try:
            push_inapp_notification([don.user_id], type="DON_CONFIRME", title="Don confirmé",
                                    body=f"Merci ! Votre don de {montant(don.amount, don.currency)} est confirmé. "
                                         "Votre reçu est disponible dans l'application.",
                                    data={"type": "DON_CONFIRME", "reference": don.reference})
        except Exception:  # la confirmation du don ne dépend jamais de l'envoi de la notification
            logger.exception("Notification de don confirmé impossible (%s)", don.reference)
    transaction.on_commit(envoyer)


class MesDonsView(APIView):
    """Historique des dons du membre connecté (application et portail), avec lien vers le reçu."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        dons = Donation.objects.filter(user=request.user).select_related("category", "campagne").order_by("-created_at")[:100]
        return Response([{
            "reference": d.reference, "categorie": d.category.name, "campagne": d.campagne.titre if d.campagne_id else None,
            "montant": d.amount, "devise": d.currency, "statut": d.status, "cree_le": d.created_at, "paye_le": d.paid_at,
            "recu": f"/api/donations/{d.reference}/recu/" if d.status == "success" else None,
        } for d in dons])


class RecuDonView(APIView):
    """Reçu PDF d'un don confirmé : uniquement pour son donateur (404 sinon, y compris pour les responsables)."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, reference):
        from fidele.recus import recu_pdf
        don = Donation.objects.filter(reference=reference, user=request.user, status="success") \
            .select_related("category", "campagne", "user").first()
        if don is None:
            return Response({"detail": "Reçu introuvable."}, status=404)
        return recu_pdf(don)


class DonationVerifyAPIView(APIView):
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get(self, request, reference: str):
        # 1) Vérifier la donation locale
        try:
            donation = Donation.objects.get(reference=reference)
        except Donation.DoesNotExist:
            return Response({'detail': 'Référence introuvable'}, status=404)

        # 2) Interroger Paystack
        headers = {
            "Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}",
            "Content-Type": "application/json",
        }
        url = f"{settings.PAYSTACK_BASE_URL}/transaction/verify/{reference}"
        try:
            r = requests.get(url, headers=headers, timeout=20)
            data = r.json()
        except Exception as ex:
            return Response({'detail': f'Erreur Paystack: {ex}'}, status=502)

        # 3) Mettre à jour le statut
        if r.status_code == 200 and data.get('status') and data['data']['status'] == 'success':
            donation.status = 'success'
            donation.paid_at = timezone.now()
            donation.save(update_fields=['status', 'paid_at'])
            return Response({'status': 'success'})
        else:
            donation.status = 'failed'
            donation.save(update_fields=['status'])
            return Response({'status': 'failed', 'paystack': data}, status=400)


def paystack_return_view(request: HttpRequest):
    """
    Page de retour Paystack (callback utilisateur, PAS webhook).
    Essaie d’ouvrir l’app via deep link / universal link.
    Si l’app n’est pas installée, affiche une page fallback avec actions utiles.
    """
    ref = request.GET.get("reference", "") or ""
    status = request.GET.get("status", "") or ""  # 'success' | 'failed' | 'abandoned' (selon Paystack)

    # 1) Deep link custom (Android Intent Filter + iOS URL Types)
    deeplink_scheme = getattr(settings, "DEEPLINK_SCHEME", "allianceconnect")
    deeplink_host = "donations"
    deeplink_path = "/thanks"  # => allianceconnect://donations/thanks?...
    deeplink_qs = urlencode({"reference": ref, "status": status})
    deeplink_url = f"{deeplink_scheme}://{deeplink_host}{deeplink_path}?{deeplink_qs}"

    # 2) Universal link HTTPS (si vous l’avez configuré)
    # Exemple: https://administration.abmci.com/donations/thanks-app?...
    # (Peut être le même endpoint; ici on distingue pour clarté)
    site = getattr(settings, "SITE_URL_PUBLIC", "https://administration.abmci.com").rstrip("/")
    universal_path = "/donations/thanks-app"
    universal_link = f"{site}{universal_path}?{deeplink_qs}"

    # 3) Lien “vérifier paiement” côté web (purement informatif)
    verify_api_base = getattr(settings, "SITE_URL_API", "https://administration.abmci.com/api").rstrip("/")
    verify_url = f"{verify_api_base}/donations/verify/{escape(ref)}"

    # 4) Stores (remplacez par vos vrais IDs)
    android_store = getattr(settings, "PLAYSTORE_URL", "https://play.google.com/store/apps/details?id=com.your.app")
    ios_store = getattr(settings, "APPSTORE_URL", "https://apps.apple.com/app/idXXXXXXXXXX")

    ctx = {
        "reference": ref,
        "status": status,
        "deeplink_url": deeplink_url,
        "universal_link": universal_link,
        "verify_url": verify_url,
        "android_store": android_store,
        "ios_store": ios_store,
        # Optionnel: affiche une bannière “succès/échec”
        "status_ok": status.lower() == "success",
    }
    return render(request, "landing/payments/return.html", ctx)


class UserDetailView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        return self.request.user


class StandardResultsSetPagination(pagination.PageNumberPagination):
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100


class FideleViewSet(viewsets.ModelViewSet):
    queryset = Fidele.objects.filter(is_deleted=0).select_related(
        'user', 'eglise', 'type_membre'
    ).prefetch_related('fonction')
    serializer_class = FideleSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = StandardResultsSetPagination
    # filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]

    filterset_fields = {
        'eglise': ['exact'],
        'type_membre': ['exact'],
        'membre': ['exact'],
        'sexe': ['exact'],
        'situation_matrimoniale': ['exact'],
        'date_entree': ['gte', 'lte', 'exact'],
        'created_at': ['gte', 'lte', 'exact'],
    }

    search_fields = [
        'user__first_name',
        'user__last_name',
        'user__email',
        'phone',
        'qlook_id',
        'profession',
        'entreprise',
    ]

    ordering_fields = [
        'user__last_name',
        'user__first_name',
        'date_entree',
        'created_at',
    ]
    ordering = ['user__last_name']


class AccountDeletePerformWebhook(APIView):
    """POST authentifié par JWT (app mobile) : enregistre la demande de suppression du compte.
       En vue Django simple, le JWT n'était pas lu et la protection CSRF bloquait l'app (403).
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        AccountDeletionRequest.objects.create(user=request.user, status="requested")
        try:
            send_mail(
                subject="Demande de suppression de compte (API)",
                message=f"Utilisateur #{request.user.pk} a demandé la suppression via API.",
                from_email=getattr(settings, "DEFAULT_FROM_EMAIL", None),
                recipient_list=[getattr(settings, "SUPPORT_EMAIL", "support@example.com")],
                fail_silently=True,
            )
        except Exception:
            pass

        # déconnexion côté web ; pour mobile, renvoie 200 et laisse le client purger son token
        return JsonResponse({"status": "requested"})


def notifier_don_confirme(don):
    """Le donateur est prévenu (in-app + push) que son don est confirmé et que le reçu est disponible."""
    from abmci.services.notifications import push_inapp_notification
    from fidele.recus import montant

    def envoyer():
        try:
            push_inapp_notification([don.user_id], type="DON_CONFIRME", title="Don confirmé",
                                    body=f"Merci ! Votre don de {montant(don.amount, don.currency)} est confirmé. "
                                         "Votre reçu est disponible dans l'application.",
                                    data={"type": "DON_CONFIRME", "reference": don.reference})
        except Exception:  # la confirmation du don ne dépend jamais de l'envoi de la notification
            logger.exception("Notification de don confirmé impossible (%s)", don.reference)
    transaction.on_commit(envoyer)


class MesDonsView(APIView):
    """Historique des dons du membre connecté (application et portail), avec lien vers le reçu."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        dons = Donation.objects.filter(user=request.user).select_related("category", "campagne").order_by("-created_at")[:100]
        return Response([{
            "reference": d.reference, "categorie": d.category.name, "campagne": d.campagne.titre if d.campagne_id else None,
            "montant": d.amount, "devise": d.currency, "statut": d.status, "cree_le": d.created_at, "paye_le": d.paid_at,
            "recu": f"/api/donations/{d.reference}/recu/" if d.status == "success" else None,
        } for d in dons])


class RecuDonView(APIView):
    """Reçu PDF d'un don confirmé : uniquement pour son donateur (404 sinon, y compris pour les responsables)."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, reference):
        from fidele.recus import recu_pdf
        don = Donation.objects.filter(reference=reference, user=request.user, status="success") \
            .select_related("category", "campagne", "user").first()
        if don is None:
            return Response({"detail": "Reçu introuvable."}, status=404)
        return recu_pdf(don)


class DonationVerifyAPIView(APIView):
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def get(self, request, reference: str):
        try:
            donation = Donation.objects.get(reference=reference)
        except Donation.DoesNotExist:
            return Response({'detail': 'Référence introuvable'}, status=404)

        # Déjà OK ? renvoie immédiatement
        if donation.status == "success":
            return Response({'status': 'success'})

        r = ps_verify(reference)
        try:
            payload = r.json()
        except Exception:
            payload = {"status": False, "message": r.text}

        ps_data = payload.get("data") or {}
        if (r.status_code == 200 and payload.get("status") and ps_data.get("status") == "success"
                and str(ps_data.get("amount")) == str(int(donation.amount) * 100)):
            donation.mark_success()
            return Response({'status': 'success'})

        if ps_data.get("status") in ("failed", "abandoned"):
            donation.mark_failed(ps_data["status"])

        # La réponse brute de Paystack n'est pas renvoyée au client (fuite d'informations)
        return Response({'status': donation.status}, status=400)


class UserDetailView(generics.RetrieveUpdateAPIView):
    # Profil complet (compte + fiche fidèle imbriquée) : l'app lit et modifie « fidele » ici.
    serializer_class = UserProfileSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_object(self):
        return self.request.user


# ------- Helpers -------
def _get_float(request, name):
    v = request.query_params.get(name)
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


@method_decorator(cache_page(60 * 5), name="dispatch")
class EgliseListView(generics.ListAPIView):
    """
    API publique : lister les églises (recherche + tri)
    """
    permission_classes = [AllowAny]
    authentication_classes = []

    queryset = Eglise.objects.all()
    serializer_class = EgliseListSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'ville', 'pasteur']
    ordering_fields = ['name', 'ville', 'verse_date']
    ordering = ['name']

    def get_queryset(self):
        qs = super().get_queryset()

        ville = self.request.query_params.get('ville')
        if ville:
            qs = qs.filter(ville__icontains=ville)

        pasteur = self.request.query_params.get('pasteur')
        if pasteur:
            qs = qs.filter(pasteur__icontains=pasteur)

        return qs


class EgliseDetailView(generics.RetrieveAPIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = EgliseSerializer
    queryset = Eglise.objects.all()

    def get_object(self):
        obj = super().get_object()
        lat = self.request.query_params.get('lat')
        lon = self.request.query_params.get('lon')
        if lat and lon and obj.location:
            try:
                from django.contrib.gis.geos import Point
                from django.contrib.gis.db.models.functions import Distance
                user_pt = Point(float(lon), float(lat), srid=4326)
                # on ré-annote sur un queryset filtré par id
                obj = (Eglise.objects.filter(pk=obj.pk)
                       .annotate(distance=Distance('location', user_pt))
                       .get(pk=obj.pk))
                self.request.user_position = user_pt
            except Exception:
                pass
        return obj

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['request'] = self.request
        return ctx


@method_decorator(cache_page(60 * 2), name="dispatch")
class EgliseProcheListView(generics.ListAPIView):
    """
    Églises proches d'une position (public) :
    /api/eglises/proches/?lat=...&lon=...&radius=10&all=1&limit=500

    - radius en km (par défaut 10)
    - all=1 pour ignorer le filtre de distance (renvoie toutes les églises avec distance, triées)
    - limit: nombre max d’items (défaut 500, plafond 2000)
    """
    permission_classes = [AllowAny]
    authentication_classes = []
    serializer_class = EgliseListSerializer

    def get_queryset(self):
        qs = Eglise.objects.filter(location__isnull=False)
        lat = self.request.query_params.get('lat')
        lon = self.request.query_params.get('lon')

        radius = float(self.request.query_params.get('radius', 10.0))  # km
        # plafond côté API (évite les abus)
        radius = max(0.1, min(radius, 5000.0))

        show_all = str(self.request.query_params.get('all', '0')).lower() in ('1', 'true', 'yes')

        limit = int(self.request.query_params.get('limit', 500))
        limit = max(1, min(limit, 2000))

        if lat and lon:
            try:
                user_pt = Point(float(lon), float(lat), srid=4326)
                # Distance sphérique en mètres et tri par distance
                qs = qs.annotate(
                    distance=Distance('location', user_pt),
                ).order_by('distance')

                if not show_all:
                    # filtrage par rayon seulement si all=0
                    qs = qs.filter(distance__lte=radius * 1000.0)

                # limite “hard” pour les performances
                qs = qs[:limit]

                # On stocke des infos pour le serializer
                self.request._user_point = user_pt
                self.request._radius_m = radius * 1000.0
            except (ValueError, TypeError):
                # lat/lon invalides -> pas d’annotation distance
                qs = qs[:limit]
        else:
            # pas de position -> renvoyer tout, tri alphabétique, avec limite
            qs = qs.order_by('name')[:limit]

        return qs

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        # passer infos au serializer pour calculer in_range
        ctx['user_point'] = getattr(self.request, '_user_point', None)
        ctx['radius_m'] = getattr(self.request, '_radius_m', None)
        return ctx


@api_view(['GET'])
def eglises_avec_verset_du_jour(request):
    """API personnalisée pour les églises avec leur verset du jour"""
    eglises = Eglise.objects.exclude(verse_du_jour__isnull=True).exclude(verse_du_jour='')

    # Filtrer par ville si spécifié
    ville = request.query_params.get('ville')
    if ville:
        eglises = eglises.filter(ville__icontains=ville)

    serializer = EgliseSerializer(eglises, many=True, context={'request': request})
    return Response(serializer.data)


class ProblemCategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ProblemCategory.objects.filter(is_active=True).order_by("name")
    serializer_class = ProblemCategorySerializer
    permission_classes = [IsAuthenticated]


class ProblemReportViewSet(viewsets.ModelViewSet):
    serializer_class = ProblemReportSerializer
    permission_classes = [IsAuthenticated, IsReporterOrStaffSameChurch]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["status", "severity", "category", "assignee"]
    search_fields = ["title", "description", "reporter__user__first_name", "reporter__user__last_name"]
    ordering_fields = ["created_at", "due_date", "severity"]

    def get_queryset(self):
        user = self.request.user
        qs = ProblemReport.objects.select_related("reporter__user", "eglise", "assignee", "category")
        # Fidèle: seulement ses signalements
        if hasattr(user, "fidele"):
            return qs.filter(reporter=user.fidele, is_deleted=False)
        # Staff avec perm: ceux de sa/leurs églises (adapte selon ton modèle staff)
        if user.has_perm("care.can_view_all_problems"):
            try:
                eglise_id = user.fidele.eglise_id
            except Exception:
                eglise_id = None
            if eglise_id:
                return qs.filter(eglise_id=eglise_id, is_deleted=False)
        # Assigné: ce qui lui est imputé
        return qs.filter(assignee=user, is_deleted=False)


# ---------------------------------------------------------------------------
# Listes de choix pour les formulaires de l'app : GET /choices/<type>/?q=… → [{id, label}],
# GET /choices/<type>/<id>/ → {id, label}
# ---------------------------------------------------------------------------
def _fidele_label(f):
    return f"{f.user.first_name} {f.user.last_name}".strip() or f.user.username


CHOICE_SOURCES = {
    "departements": (lambda req: Department.objects.all(), "name", lambda o: o.name or ""),
    "fonctions": (lambda req: Fonction.objects.all(), "name", lambda o: o.name or ""),
    "locations": (lambda req: Location.objects.all(), "name", lambda o: o.name or ""),
    "membretypes": (lambda req: MembreType.objects.all(), "name", lambda o: o.name or ""),
    "roles": (lambda req: Role.objects.all(), "name", lambda o: o.name or ""),
    "eglises": (lambda req: Eglise.objects.all(), "name", lambda o: o.name or ""),
    # Fidèles : uniquement ceux de l'église de l'utilisateur (liens familiaux), jamais d'e-mail
    "fideles": (
        lambda req: Fidele.objects.select_related("user").filter(
            eglise_id=getattr(getattr(req.user, "fidele", None), "eglise_id", None) or -1,
            is_deleted=0),
        None, _fidele_label),
}
CHOICES_LIMIT = 30


class ChoicesView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, kind, pk=None):
        source = CHOICE_SOURCES.get(kind)
        if source is None:
            raise NotFound("Type de liste inconnu.")
        get_qs, search_field, label = source
        qs = get_qs(request)
        if pk is not None:
            obj = get_object_or_404(qs, pk=pk)
            return Response({"id": obj.pk, "label": label(obj)})
        q = (request.query_params.get("q") or "").strip()
        if q:
            if search_field:
                qs = qs.filter(**{f"{search_field}__icontains": q})
            else:
                qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
        elif kind == "fideles":
            return Response([])  # pas d'annuaire complet sans recherche
        order = search_field or "user__last_name"
        return Response([{"id": o.pk, "label": label(o)} for o in qs.order_by(order)[:CHOICES_LIMIT]])


class UserSearchView(APIView):
    """GET /users/search/?q=… → [{id, name, avatar}] (2 caractères minimum, sans e-mail)."""
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()
        if len(q) < 2:
            return Response([])
        users = (User.objects.filter(is_active=True)
                 .filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(username__icontains=q))
                 .exclude(pk=request.user.pk)
                 .order_by("last_name", "first_name")[:20])
        return Response([{"id": u.pk, "name": (u.get_full_name() or u.username), "avatar": None} for u in users])



# ---------------------------------------------------------------------------
# Annuaire de l'église (GET /annuaire/?q=&departement=&fonction=) — staff : toutes les églises
# ---------------------------------------------------------------------------
class AnnuaireViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AnnuaireSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        qs = (Fidele.objects.filter(is_deleted=0, user__is_active=True)
              .select_related('user', 'fonction', 'departement', 'eglise').prefetch_related('roles'))
        user = self.request.user
        if not user.is_staff:
            eglise_id = getattr(getattr(user, 'fidele', None), 'eglise_id', None)
            if not eglise_id:
                return Fidele.objects.none()
            qs = qs.filter(eglise_id=eglise_id)
        params = self.request.query_params
        q = (params.get('q') or '').strip()
        if q:
            qs = qs.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
        for key in ('departement', 'fonction'):
            value = params.get(key)
            if value and value.isdigit():
                qs = qs.filter(**{f'{key}_id': int(value)})
        return qs.order_by('user__last_name', 'user__first_name')


# ---------------------------------------------------------------------------
# Formations (lecture) — GET /formations/, /formations/<slug>/, /formations/mes-inscriptions/
# ---------------------------------------------------------------------------
class FormationViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    lookup_field = 'slug'

    def get_queryset(self):
        qs = Formation.objects.filter(actif=True).order_by('theme', 'nom')
        theme = self.request.query_params.get('theme')
        if theme:
            qs = qs.filter(theme=theme)
        q = (self.request.query_params.get('q') or '').strip()
        if q:
            qs = qs.filter(Q(nom__icontains=q) | Q(description__icontains=q))
        return qs

    def get_serializer_class(self):
        return FormationDetailSerializer if self.action == 'retrieve' else FormationSerializer

    @action(detail=False, methods=['get'], url_path='mes-inscriptions')
    def mes_inscriptions(self, request):
        fidele = getattr(request.user, 'fidele', None)
        qs = (FormationInscription.objects.filter(fidele=fidele)
              .select_related('session__formation', 'session__formateur')
              .order_by('-date_inscription')) if fidele else FormationInscription.objects.none()
        return Response(MesInscriptionsSerializer(qs, many=True).data)


class VerificationEnvoyeeView(APIView):
    """Après inscription : invite à confirmer l'adresse e-mail (remplace la page sans gabarit de dj-rest-auth)."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"detail": "Un e-mail de confirmation vous a été envoyé : cliquez sur le lien qu'il contient."})
