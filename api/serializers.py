import os

from allauth.utils import generate_unique_username
from dj_rest_auth.registration.serializers import RegisterSerializer
from django_countries.serializers import CountryFieldMixin
from django.contrib.gis.geos import Point
# from django.contrib.gis.measure import Distance, D
from django.contrib.gis.measure import D
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string
from phonenumber_field.formfields import PhoneNumberField
from phonenumber_field.phonenumber import to_python
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.contrib.gis.db.models.functions import Distance as DistanceFunc

from abmci.utils.church_positions import calculate_distance
from abmci.services.notifications import push_inapp_notification
from event.models import ParticipationEvenement, TypeEvent, Evenement
from formation.models import Formation, FormationInscription, FormationSession
from fidele.models import Fidele, UserProfileCompletion, Eglise, SEXE_CHOICES, MARITAL_CHOICES, Location, \
    FidelePosition, PrayerComment, PrayerLike, PrayerCategory, PrayerRequest, Device, Notification, BibleVersion, \
    BibleVerse, BibleTag, Banner, DonationCategory, VerseOfDay, ProblemCategory, ProblemReport, NotificationUser
from phonenumber_field.serializerfields import PhoneNumberField as DRFPhoneNumberField

# from .models import Fidele, UserProfileCompletion

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name']


class PositionInputSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    accuracy = serializers.DecimalField(max_digits=7, decimal_places=2, required=False, allow_null=True)
    captured_at = serializers.DateTimeField(required=False, allow_null=True)
    source = serializers.ChoiceField(
        choices=FidelePosition.SOURCES if hasattr(FidelePosition, "SOURCES") else (("manual", "Manual"),),
        required=False, allow_null=True
    )
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, allow_null=True)

    def validate(self, attrs):
        lat, lng = float(attrs["latitude"]), float(attrs["longitude"])
        if not (-90 <= lat <= 90):
            raise ValidationError("Latitude hors bornes (-90..90).")
        if not (-180 <= lng <= 180):
            raise ValidationError("Longitude hors bornes (-180..180).")
        return attrs


def _parse_float(v):
    try:
        return float(v)
    except Exception:
        return None


def get_point_from_request(request):
    """
    Récupère au mieux la position user *sans champs exposés* :
    1) Headers (envoyés par le front/app) :
       X-Geo-Lat, X-Geo-Lng
       X-Geo-Accuracy (optionnel)
    2) (Optionnel) GeoIP à partir de l’adresse IP si headers absents.
    Retourne (Point|None, accuracy|None, source:str)
    """
    # 1) Headers passés par le client (recommandé)
    lat = _parse_float(request.headers.get("X-Geo-Lat"))
    lng = _parse_float(request.headers.get("X-Geo-Lng"))
    acc = _parse_float(request.headers.get("X-Geo-Accuracy"))
    if lat is not None and lng is not None and -90 <= lat <= 90 and -180 <= lng <= 180:
        return Point(lng, lat, srid=4326), acc, "client_header"

    # 2) (Optionnel) GeoIP d’après IP (précision très approximative)
    # Nécessite GeoIP2 + base mmdb et config GEOIP_PATH dans settings
    try:
        from django.contrib.gis.geoip2 import GeoIP2
        ip = request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip() or request.META.get("REMOTE_ADDR")
        if ip:
            g = GeoIP2()
            city = g.city(ip)  # {'latitude':..., 'longitude':...}
            if city and "latitude" in city and "longitude" in city:
                return Point(city["longitude"], city["latitude"], srid=4326), None, "geoip"
    except Exception:
        pass

    return None, None, "none"


class CustomRegisterSerializer(RegisterSerializer):
    # Inscription par e-mail : le nom d'utilisateur est généré par allauth. Déclaré ici pour ne pas dépendre de la
    # façon dont dj-rest-auth lit les réglages d'allauth (7.2 le rend obligatoire s'il est absent de SIGNUP_FIELDS).
    username = serializers.CharField(required=False, allow_blank=True, max_length=150)

    # Identité
    first_name = serializers.CharField(required=True, max_length=50)
    last_name = serializers.CharField(required=True, max_length=150)
    phone = DRFPhoneNumberField(region='CI', required=False, allow_null=True)
    birthdate = serializers.DateField(required=True)

    # Champs fidèles
    sexe = serializers.ChoiceField(choices=SEXE_CHOICES, required=False, allow_null=True)
    situation_matrimoniale = serializers.ChoiceField(choices=MARITAL_CHOICES, required=False, allow_null=True)

    # Église explicitement fournie (facultatif — si absente on déduit)
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), required=False, allow_null=True)

    NEARBY_RADIUS_KM = 10  # rayon de recherche

    def validate_email(self, email):
        # dj-rest-auth ne refuse que les adresses déjà *vérifiées* : une adresse non confirmée pouvait être
        # réinscrite et créer un second compte avec le même e-mail (connexion ambiguë ensuite).
        email = super().validate_email(email)
        if email and User.objects.filter(email__iexact=email).exists():
            raise serializers.ValidationError(
                "Un compte existe déjà avec cette adresse e-mail. Connectez-vous ou réinitialisez votre mot de passe.")
        return email

    def validate_birthdate(self, value):
        if value > timezone.now().date():
            raise ValidationError("La date de naissance ne peut pas être dans le futur.")
        return value

    def get_cleaned_data(self):
        cleaned = super().get_cleaned_data()
        vd = self.validated_data
        cleaned.update({
            "first_name": vd.get("first_name", "").strip(),
            "last_name": vd.get("last_name", "").strip(),
            "phone": vd.get("phone"),
            "birthdate": vd.get("birthdate"),
            "sexe": vd.get("sexe"),
            "situation_matrimoniale": vd.get("situation_matrimoniale"),
            "eglise": vd.get("eglise"),  # peut rester None → auto
        })
        return cleaned

    # def _find_nearest_eglise(self, point):
    #     if point is None:
    #         return None
    #     qs = (Eglise.objects
    #           .exclude(location__isnull=True)
    #           .filter(location__distance_lte=(point, D(km=self.NEARBY_RADIUS_KM)))
    #           .annotate(distance=Distance("location", point))
    #           .order_by("distance"))
    #     return qs.first()
    def _find_nearest_eglise(self, point):
        """
        Retourne l'église la plus proche dans le rayon NEARBY_RADIUS_KM, sinon None.
        """
        if point is None:
            return None

        return (
            Eglise.objects
            .exclude(location__isnull=True)
            .filter(location__distance_lte=(point, D(km=self.NEARBY_RADIUS_KM)))
            # .annotate(distance=Distance('location', point))
            .annotate(distance=DistanceFunc('location', point))
            .order_by('distance')
            .first()
        )

    @transaction.atomic
    def save(self, request):
        # Création user (allauth)
        user = super().save(request)
        data = self.get_cleaned_data()

        # Maj nom/prénom
        user.first_name = data["first_name"]
        user.last_name = data["last_name"]
        user.save(update_fields=["first_name", "last_name"])

        # Récupérer position depuis request (headers/geoip), hors schéma public
        point, accuracy, source = get_point_from_request(request)

        # Déterminer l’église si non fournie
        selected_eglise = data.get("eglise") or self._find_nearest_eglise(point)

        # (Option) si aucune église → lever une erreur
        # if selected_eglise is None:
        #     raise ValidationError("Impossible de déterminer l'église (aucune position proche).")

        default_location = Location.objects.filter(pk=1).first()

        fidele, _ = Fidele.objects.update_or_create(
            user=user,
            defaults={
                "phone": data.get("phone") or None,
                "birthdate": data.get("birthdate"),
                "eglise": selected_eglise,
                "date_entree": timezone.now().date(),
                "sexe": data.get("sexe"),
                "situation_matrimoniale": data.get("situation_matrimoniale"),
                "location": default_location,
                "membre": 0,
                "sortie": 0,
                "is_deleted": 0,
            },
        )

        # Historiser la position captée (si on en a une)
        if point is not None:
            FidelePosition.objects.create(
                fidele=fidele,
                latitude=point.y,  # si tu as DecimalFields lat/lng
                longitude=point.x,
                accuracy=accuracy,
                source=source,
                captured_at=timezone.now(),
            )

        return user


class CustomUserDetailsSerializer(serializers.ModelSerializer):
    eglise_id = serializers.SerializerMethodField()
    eglise_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'email', 'first_name', 'last_name', 'eglise_id', 'eglise_name']
        read_only_fields = ('email',)

    def get_eglise_id(self, obj):
        # adapte selon tes relations
        try:
            fid = getattr(obj, 'fidele', None)
            return getattr(fid, 'eglise_id', None)
        except Exception:
            return None

    def get_eglise_name(self, obj):
        try:
            fid = getattr(obj, 'fidele', None)
            eg = getattr(fid, 'eglise', None)
            return getattr(eg, 'name', None)
        except Exception:
            return None


# CountryFieldMixin : sans lui, le champ « contry » (django-countries) n'est pas sérialisable en JSON (erreur 500)
class FideleSerializer(CountryFieldMixin, serializers.ModelSerializer):
    user = UserSerializer()
    age = serializers.SerializerMethodField()
    statut = serializers.SerializerMethodField()
    anciennete = serializers.SerializerMethodField()

    class Meta:
        model = Fidele
        fields = '__all__'
        depth = 1
        # Champs d'administration : non modifiables via l'API (un fidèle ne peut pas changer son statut)
        read_only_fields = ('firebase_uid', 'membre', 'sortie', 'is_deleted')

    def get_age(self, obj):
        return obj.age()

    def get_statut(self, obj):
        return obj.statut

    def get_anciennete(self, obj):
        return obj.anciennete


class FideleCreateUpdateSerializer(CountryFieldMixin, serializers.ModelSerializer):
    email = serializers.EmailField(write_only=True)
    first_name = serializers.CharField(write_only=True)
    last_name = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True)

    class Meta:
        model = Fidele
        exclude = ['user', 'qlook_id', 'slug', 'created_at']

    def create(self, validated_data):
        user_data = {
            'email': validated_data.pop('email'),
            'first_name': validated_data.pop('first_name'),
            'last_name': validated_data.pop('last_name'),
            'password': validated_data.pop('password'),
        }

        many_to_many = {f: validated_data.pop(f) for f in ('frere', 'soeur', 'roles') if f in validated_data}

        user = User.objects.create_user(
            username=generate_unique_username(
                [user_data['first_name'], user_data['last_name'], user_data['email'], 'user']),
            email=user_data['email'],
            first_name=user_data['first_name'],
            last_name=user_data['last_name'],
            password=user_data['password']
        )

        # La fiche Fidele est déjà créée par le signal post_save create_fidele : on la complète
        fidele, _ = Fidele.objects.get_or_create(user=user)
        for attr, value in validated_data.items():
            setattr(fidele, attr, value)
        fidele.save()
        for attr, value in many_to_many.items():
            getattr(fidele, attr).set(value)
        return fidele


class UserProfileCompletionSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfileCompletion
        fields = '__all__'


class ParticipationEvenementSerializer(serializers.ModelSerializer):
    class Meta:
        model = ParticipationEvenement
        fields = ['id', 'fidele', 'evenement', 'commentaire', 'date', 'qr_code_scanned']
        read_only_fields = ['date', 'qr_code_scanned']

    def validate(self, data):
        # Vérifier si l'événement n'est pas encore arrivé
        if data['evenement'].date_debut > timezone.now():
            raise serializers.ValidationError("Cet événement n'a pas encore commencé.")

        # Vérifier si l'utilisateur a déjà scanné ce QR code
        if ParticipationEvenement.objects.filter(
                fidele=data['fidele'],
                evenement=data['evenement']
        ).exists():
            raise serializers.ValidationError("Vous avez déjà scanné ce QR code.")

        return data


class VerseDuJourSerializer(serializers.ModelSerializer):
    # On expose exactement les clés attendues par l'app
    text = serializers.CharField(source='verse_du_jour', allow_blank=True, required=False)
    reference = serializers.CharField(source='verse_reference', allow_blank=True, required=False)
    date = serializers.DateField(source='verse_date', required=False)

    class Meta:
        model = VerseOfDay
        fields = ('text', 'reference', 'date')


class TypeEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = TypeEvent
        fields = ("id", "name")


class EvenementListSerializer(serializers.ModelSerializer):
    type = TypeEventSerializer(read_only=True)
    eglise_name = serializers.CharField(source="eglise.name", read_only=True)
    banner_url = serializers.SerializerMethodField()
    is_same_day = serializers.SerializerMethodField()
    participants_count = serializers.IntegerField(source="nombre_participants", read_only=True)
    is_participating = serializers.SerializerMethodField()

    class Meta:
        model = Evenement
        fields = (
            "id",
            "code",
            "eglise",
            "eglise_name",
            "titre",
            "date_debut",
            "date_fin",
            "is_same_day",
            "lieu",
            "description",
            "type",
            "banner_url",
            "participants_count",
            "is_participating",
        )

    def get_banner_url(self, obj):
        request = self.context.get("request")
        if obj.banner and hasattr(obj.banner, "url"):
            return request.build_absolute_uri(obj.banner.url) if request else obj.banner.url
        return None

    def get_is_same_day(self, obj):
        return obj.is_same_date()

    def get_is_participating(self, obj):
        # Lu par l'app (badge « Vous participez ») ; faux si pas de fiche fidèle
        user = getattr(self.context.get("request"), "user", None)
        fidele = getattr(user, "fidele", None) if user and user.is_authenticated else None
        return bool(fidele) and ParticipationEvenement.objects.filter(evenement=obj, fidele=fidele).exists()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'email']


class UserLiteSerializer(serializers.ModelSerializer):
    avatar = serializers.SerializerMethodField()
    email = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'email', 'avatar']

    def get_email(self, obj):
        # L'e-mail n'est visible que par son titulaire et par le staff
        user = getattr(self.context.get('request'), 'user', None)
        if user is not None and (user.pk == obj.pk or user.is_staff):
            return obj.email
        return ""

    def get_avatar(self, obj):
        # Adapte selon ton modèle User (ex: profile.avatar.url)
        try:
            return obj.profile.avatar.url
        except Exception:
            return None


class PrayerCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = PrayerCategory
        fields = ['id', 'name', 'icon']


class PrayerRequestSerializer(serializers.ModelSerializer):
    user = UserLiteSerializer(read_only=True)
    category = PrayerCategorySerializer(read_only=True)
    category_id = serializers.PrimaryKeyRelatedField(
        source='category', queryset=PrayerCategory.objects.all(), write_only=True, required=False, allow_null=True
    )
    comments_count = serializers.IntegerField(source='comments.count', read_only=True)
    likes_count = serializers.IntegerField(source='likes.count', read_only=True)
    has_liked = serializers.SerializerMethodField()
    audio_note_url = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()  # l'auteur reconnaît sa demande, même anonyme

    class Meta:
        model = PrayerRequest
        fields = [
            'id', 'title', 'content', 'prayer_type', 'is_anonymous', 'prive',
            'user', 'category', 'category_id',
            'audio_note', 'audio_note_url',
            'likes_count', 'comments_count', 'has_liked',
            'exaucee', 'exaucee_le', 'temoignage', 'is_mine',
            'created_at', 'updated_at'
        ]
        read_only_fields = ['user', 'likes_count', 'comments_count', 'has_liked', 'audio_note_url',
                            'exaucee', 'exaucee_le', 'temoignage']

    # Le fichier est servi sous /media/ (même domaine que le back-office) : audio uniquement, taille bornée
    AUDIO_EXTENSIONS = {'m4a', 'aac', 'mp3', 'mp4', 'wav', 'ogg', 'oga', 'opus', 'webm', '3gp', 'amr'}
    AUDIO_MAX_BYTES = 15 * 1024 * 1024

    def validate_audio_note(self, value):
        if not value:
            return value
        ext = os.path.splitext(value.name)[1].lower().lstrip('.')
        if ext not in self.AUDIO_EXTENSIONS:
            raise serializers.ValidationError("Format audio non supporté.")
        if value.size > self.AUDIO_MAX_BYTES:
            raise serializers.ValidationError("Fichier audio trop volumineux (15 Mo maximum).")
        content_type = (getattr(value, 'content_type', '') or '').lower()
        if content_type and not (content_type.startswith('audio/') or content_type in (
                'video/mp4', 'video/3gpp', 'video/webm', 'application/octet-stream')):
            raise serializers.ValidationError("Format audio non supporté.")
        return value

    def get_is_mine(self, obj):
        req = self.context.get('request')
        return bool(req and req.user.is_authenticated and obj.user_id == req.user.id)

    def get_has_liked(self, obj):
        req = self.context.get('request')
        return (req and req.user.is_authenticated and obj.likes.filter(user=req.user).exists())

    # def get_audio_note_url(self, obj):
    #     return obj.audio_note.url if obj.audio_note else None

    def get_audio_note_url(self, obj):
        request = self.context.get('request')
        if not obj.audio_note:
            return None
        url = obj.audio_note.url  # souvent /media/...
        # renvoie une URL ABSOLUE (https://administration.abmci.com/media/...)
        if request is not None:
            return request.build_absolute_uri(url)
        from django.conf import settings
        base = getattr(settings, 'SITE_ORIGIN', None) or getattr(settings, 'MEDIA_ORIGIN', None)
        if base:
            return f"{base.rstrip('/')}{url}"
        return url

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.is_anonymous:
            # Masquer l’identité, garder l’ID pour modération si besoin
            data['user'] = {
                'id': 0, 'username': 'anonyme', 'first_name': 'Anonyme',
                'last_name': '', 'email': '', 'avatar': None
            }
        return data


class PrayerCommentSerializer(serializers.ModelSerializer):
    # content = serializers.CharField(allow_blank=False, trim_whitespace=True)
    user = UserLiteSerializer(read_only=True)

    class Meta:
        model = PrayerComment
        fields = ['id', 'prayer', 'user', 'content', 'created_at']
        read_only_fields = ['prayer', 'user', 'created_at']


class PrayerLikeSerializer(serializers.ModelSerializer):
    class Meta:
        model = PrayerLike
        fields = ['id', 'prayer', 'user', 'created_at']
        read_only_fields = ['user', 'created_at']


class DeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Device
        fields = ['id', 'token', 'platform', 'app_version']
        read_only_fields = ['id']


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'type', 'title', 'body', 'data', 'created_at']
        read_only_fields = ['id', 'created_at']


class UserNotificationSerializer(serializers.ModelSerializer):
    type = serializers.CharField(source="notification.type")
    title = serializers.CharField(source="notification.title")
    body = serializers.CharField(source="notification.body")
    data = serializers.JSONField(source="notification.data")
    created_at = serializers.DateTimeField(source="notification.created_at")

    class Meta:
        model = NotificationUser
        fields = [
            "id",  # id de NotificationUser
            "type",
            "title",
            "body",
            "data",
            "is_read",
            "created_at",
        ]


class BibleVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = BibleVersion
        fields = ("id", "code", "name", "language", "total_verses", "etag", "updated_at")


class BibleVerseSerializer(serializers.ModelSerializer):
    version = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = BibleVerse
        fields = ("version", "book", "chapter", "verse", "text", "updated_at")


class BibleTagCreateSerializer(serializers.ModelSerializer):
    # au choix: passer "recipient" comme email/username
    recipient = serializers.CharField(write_only=True)

    class Meta:
        model = BibleTag
        fields = ('recipient', 'version', 'book', 'chapter', 'verse', 'comment')

    def create(self, validated):
        request = self.context['request']
        sender = request.user

        # Résoudre le destinataire
        from django.contrib.auth import get_user_model
        User = get_user_model()
        value = validated.pop('recipient')
        try:
            user = User.objects.get(email=value)
        except User.DoesNotExist:
            try:
                user = User.objects.get(username=value)
            except User.DoesNotExist:
                raise serializers.ValidationError({'recipient': 'Utilisateur introuvable'})

        tag = BibleTag.objects.create(sender=sender, recipient=user, **validated)

        # Notification in-app + push (topic user_{id}). L'ancien envoi par l'API FCM « legacy »
        # (FCM_SERVER_KEY, jamais définie et API arrêtée par Google) provoquait une erreur 500.
        push_inapp_notification(
            [user.id],
            type='VERSE_TAG',
            title='On vous a tagué dans un verset',
            body=f'{sender.get_full_name() or sender.username} — {tag.book} {tag.chapter}:{tag.verse} ({tag.version})',
            data={
                'type': 'verse',
                'version': str(tag.version),
                'book': str(tag.book),
                'chapter': str(tag.chapter),
                'verse': str(tag.verse),
            },
        )

        return tag


class BannerSerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Banner
        fields = ["id", "title", "subtitle", 'details', "image_url", "link_url", "order", "updated_at"]

    def get_image_url(self, obj):
        request = self.context.get("request")
        url = obj.image.url
        if request is not None:
            return request.build_absolute_uri(url)
        return url


class DonationCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = DonationCategory
        fields = ['id', 'code', 'name']


class CreateIntentSerializer(serializers.Serializer):
    category_id = serializers.CharField()
    amount = serializers.IntegerField(min_value=1)  # XOF entiers
    anonymous = serializers.BooleanField(required=False, default=False)
    recurrence = serializers.ChoiceField(
        choices=['none', 'weekly', 'monthly', 'quarterly', 'semiannual'],
        required=False, default='none'
    )
    payment_method = serializers.ChoiceField(
        choices=['paystack'], required=False, default='paystack'
    )
    currency = serializers.ChoiceField(
        choices=['XOF', 'NGN', 'GHS', 'ZAR', 'USD'], required=False, default='XOF'
    )


class DonationIntentResponseSerializer(serializers.Serializer):
    reference = serializers.CharField()
    authorization_url = serializers.URLField()


# class FideleSerializer(serializers.ModelSerializer):
#     class Meta:
#         model = Fidele
#         fields = [
#             "firebase_uid", "qlook_id",
#             "birthdate", "sexe", "situation_matrimoniale", "signe",
#             "nbr_enfants", "contry", "phone", "nationalite",
#             "eglise_origine", "date_entree", "date_bapteme",
#             "type_bapteme", "lieu_bapteme",
#             "profession", "entreprise", "mensual_revenue", "salary_currency",
#             "photo",
#         ]
#         read_only_fields = ["qlook_id"]
#
# class UserSerializer(serializers.ModelSerializer):
#     fidele = FideleSerializer(required=False, allow_null=True)
#
#     class Meta:
#         model = User
#         fields = ["id", "email", "first_name", "last_name", "fidele"]
#         read_only_fields = ["email", "id"]
#
#     def update(self, instance, validated_data):
#         fidele_data = validated_data.pop("fidele", None)
#         # user fields
#         instance.first_name = validated_data.get("first_name", instance.first_name)
#         instance.last_name  = validated_data.get("last_name",  instance.last_name)
#         instance.save()
#
#         # fidele nested
#         if fidele_data is not None:
#             try:
#                 fid = instance.fidele
#             except Fidele.DoesNotExist:
#                 fid = Fidele(user=instance)
#
#             # M2M/relations ignorées ici pour rester simple
#             for k, v in fidele_data.items():
#                 setattr(fid, k, v)
#             fid.save()
#
#         return instance
class EgliseListSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()
    lat = serializers.SerializerMethodField()
    lon = serializers.SerializerMethodField()
    distance = serializers.SerializerMethodField()
    in_range = serializers.SerializerMethodField()  # ✅ nouveau

    class Meta:
        model = Eglise
        fields = [
            'id', 'name', 'ville', 'pasteur',
            'location', 'lat', 'lon',
            'distance', 'in_range',
            'verse_du_jour', 'verse_reference', 'verse_date',
        ]

    def get_location(self, obj):
        if not obj.location:
            return None
        return {
            "type": "Point",
            "coordinates": [obj.location.x, obj.location.y]  # (lon, lat)
        }

    def get_lat(self, obj):
        return obj.location.y if obj.location else None

    def get_lon(self, obj):
        return obj.location.x if obj.location else None

    def get_distance(self, obj):
        d = getattr(obj, 'distance', None)
        # DistanceSphere renvoie un float (mètres) avec PostGIS, mais
        # selon setup, ça peut être un objet. On force proprement.
        try:
            return float(d) if d is not None else None
        except (TypeError, ValueError):
            return None

    def get_in_range(self, obj):
        radius_m = self.context.get('radius_m')
        d = self.get_distance(obj)
        if d is None or radius_m is None:
            return None  # inconnu
        return d <= radius_m


class EgliseSerializer(serializers.ModelSerializer):
    """
    Serializer “détail”.
    On réutilise la logique distance si la vue a annoté, sinon None.
    """
    location = serializers.SerializerMethodField()
    lat = serializers.SerializerMethodField()
    lon = serializers.SerializerMethodField()
    distance = serializers.SerializerMethodField()

    class Meta:
        model = Eglise
        fields = [
            'id', 'name', 'ville', 'pasteur',
            'location', 'lat', 'lon',
            'verse_du_jour', 'verse_reference', 'verse_date',
            'distance',
        ]
        read_only_fields = ['verse_date']

    def get_location(self, obj):
        if not obj.location:
            return None
        return {
            "type": "Point",
            "coordinates": [obj.location.x, obj.location.y]
        }

    def get_lat(self, obj):
        return obj.location.y if obj.location else None

    def get_lon(self, obj):
        return obj.location.x if obj.location else None

    def get_distance(self, obj):
        d = getattr(obj, 'distance', None)
        if d is None:
            return None
        try:
            return d.m
        except Exception:
            try:
                return float(d)
            except Exception:
                return None


class ProblemCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = ProblemCategory
        fields = ["id", "name", "slug", "description", "is_active"]


class ProblemReportSerializer(serializers.ModelSerializer):
    reporter_name = serializers.SerializerMethodField()
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    severity_display = serializers.CharField(source="get_severity_display", read_only=True)

    # 👇 Lecture: objet catégorie complet
    category = ProblemCategorySerializer(read_only=True)
    # 👇 Écriture: id de catégorie (alimente le champ `category`)
    category_id = serializers.PrimaryKeyRelatedField(
        queryset=ProblemCategory.objects.filter(is_active=True),
        source="category",
        write_only=True,
        required=True,
    )

    class Meta:
        model = ProblemReport
        read_only_fields = ["id", "eglise", "reporter", "created_at", "updated_at", "resolved_at"]
        fields = [
            "id", "eglise", "reporter", "reporter_name",
            "category", "category_id",  # 👈 ajoute category_id
            "title", "description",
            "assignee", "severity", "status", "due_date",
            "created_at", "updated_at", "resolved_at",
            "resolution_notes", "status_display", "severity_display",
            "watchers",
        ]

    def get_reporter_name(self, obj):
        u = obj.reporter.user
        return f"{u.first_name} {u.last_name}".strip()

    def validate(self, attrs):
        request = self.context.get("request")
        if request and request.user.is_authenticated and request.method == "POST":
            try:
                fid = request.user.fidele
            except Exception:
                raise serializers.ValidationError("Profil fidèle requis.")
            if fid.eglise_id is None:
                raise serializers.ValidationError("Votre profil n’est pas rattaché à une église.")
        return attrs

    def create(self, validated):
        request = self.context["request"]
        fid = request.user.fidele
        validated["reporter"] = fid
        validated["eglise"] = fid.eglise
        return super().create(validated)



# ---------------------------------------------------------------------------
# Profil du fidèle connecté : GET/PATCH /api/user/ (contrat de l'app : objet « fidele » imbriqué)
# ---------------------------------------------------------------------------
FORMATS_PHOTO = {"JPEG", "PNG", "WEBP"}
PHOTO_COTE_MAX = 1600


def photo_profil_propre(fichier):
    """Photo de profil sûre : contenu réellement décodable (l'extension et le type annoncé ne suffisent pas),
    format JPEG/PNG/WebP, pas d'image « bombe » ; orientation appliquée, 1 600 px au plus, réencodée en JPEG sans
    aucune métadonnée (EXIF, position GPS…), nom de fichier aléatoire (aucune collision, cache rafraîchi partout)."""
    import io
    import uuid

    from django.core.files.uploadedfile import InMemoryUploadedFile
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        fichier.seek(0)
        with Image.open(fichier) as verif:
            fmt = verif.format
            verif.verify()
        if fmt not in FORMATS_PHOTO:
            raise serializers.ValidationError("Format de photo non pris en charge (JPEG, PNG ou WebP).")
        fichier.seek(0)
        with Image.open(fichier) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((PHOTO_COTE_MAX, PHOTO_COTE_MAX))
            if img.mode not in ("RGB", "L"):
                fond = Image.new("RGB", img.size, (255, 255, 255))
                fond.paste(img.convert("RGBA"), mask=img.convert("RGBA").split()[-1])
                img = fond
            sortie = io.BytesIO()
            img.convert("RGB").save(sortie, "JPEG", quality=85, optimize=True)
    except serializers.ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as e:
        raise serializers.ValidationError("Ce fichier n'est pas une photo valide.") from e
    sortie.seek(0)
    return InMemoryUploadedFile(sortie, "photo", f"{uuid.uuid4().hex}.jpg", "image/jpeg", sortie.getbuffer().nbytes, None)


class FideleSelfSerializer(CountryFieldMixin, serializers.ModelSerializer):
    PHOTO_MAX_BYTES = 10 * 1024 * 1024  # l'application compresse avant l'envoi

    class Meta:
        model = Fidele
        fields = [
            'id', 'photo', 'sexe', 'situation_matrimoniale', 'signe', 'nbr_enfants', 'contry', 'phone',
            'nationalite', 'birthdate', 'date_entree', 'date_bapteme', 'eglise_origine', 'type_bapteme',
            'lieu_bapteme', 'profession', 'entreprise', 'mensual_revenue', 'salary_currency',
            'marie_a', 'pere', 'mere', 'frere', 'soeur', 'type_membre', 'membre', 'location',
            'departement', 'fonction', 'eglise', 'famille_alliance', 'roles',
        ]
        # Attribués par l'église (back-office) : un fidèle ne peut pas se les attribuer
        read_only_fields = ['id', 'type_membre', 'membre', 'departement', 'fonction', 'roles']

    def validate_photo(self, value):
        if not value:
            return value
        if value.size > self.PHOTO_MAX_BYTES:
            raise serializers.ValidationError("Photo trop volumineuse (10 Mo maximum).")
        return photo_profil_propre(value)


class UserProfileSerializer(serializers.ModelSerializer):
    fidele = FideleSelfSerializer(required=False)

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'fidele']
        # L'e-mail (identifiant de connexion) ne se change pas sans vérification
        read_only_fields = ['id', 'username', 'email']

    def update(self, instance, validated_data):
        from django.db import transaction
        with transaction.atomic():  # compte et fiche ensemble : jamais à moitié enregistrés
            return self._mettre_a_jour(instance, validated_data)

    def _mettre_a_jour(self, instance, validated_data):
        fidele_data = validated_data.pop('fidele', None)
        instance = super().update(instance, validated_data)
        if fidele_data:
            fidele, _ = Fidele.objects.get_or_create(user=instance)
            ancienne = fidele.photo.name if fidele.photo and 'photo' in fidele_data else None
            many = {k: fidele_data.pop(k) for k in ('frere', 'soeur') if k in fidele_data}
            for attr, value in fidele_data.items():
                setattr(fidele, attr, value)
            fidele.save()  # la nouvelle photo est écrite ici ; en cas d'échec, l'ancienne reste en place
            for attr, value in many.items():
                getattr(fidele, attr).set(value)
            if ancienne and fidele.photo.name != ancienne:
                # Ancienne photo supprimée seulement après la validation de la transaction (nouvelle photo enregistrée)
                from django.db import transaction
                stockage = fidele.photo.storage

                def supprimer():
                    try:
                        stockage.delete(ancienne)
                    except OSError:
                        pass
                transaction.on_commit(supprimer)
            instance.fidele = fidele
        return instance


# ---------------------------------------------------------------------------
# Annuaire : informations publiques uniquement (ni téléphone, ni e-mail, ni données sociales)
# ---------------------------------------------------------------------------
class AnnuaireSerializer(serializers.ModelSerializer):
    nom = serializers.SerializerMethodField()
    photo = serializers.ImageField(read_only=True)
    fonction = serializers.CharField(source='fonction.name', default=None, read_only=True)
    departement = serializers.CharField(source='departement.name', default=None, read_only=True)
    eglise = serializers.CharField(source='eglise.name', default=None, read_only=True)
    roles = serializers.SlugRelatedField(slug_field='name', many=True, read_only=True)

    class Meta:
        model = Fidele
        fields = ['id', 'nom', 'photo', 'fonction', 'departement', 'eglise', 'roles']

    def get_nom(self, obj):
        return f"{obj.user.first_name} {obj.user.last_name}".strip() or obj.user.username


# ---------------------------------------------------------------------------
# Formations (lecture) : catalogue, sessions, inscriptions du fidèle
# ---------------------------------------------------------------------------
class FormationSessionSerializer(serializers.ModelSerializer):
    statut_label = serializers.CharField(source='get_statut_display', read_only=True)
    places_restantes = serializers.IntegerField(read_only=True)
    formateur = serializers.SerializerMethodField()

    class Meta:
        model = FormationSession
        fields = ['id', 'nom', 'date_debut', 'date_fin', 'lieu', 'capacite_max', 'places_restantes',
                  'statut', 'statut_label', 'formateur']

    def get_formateur(self, obj):
        u = obj.formateur
        return (u.get_full_name() or u.username) if u else None


class FormationSerializer(serializers.ModelSerializer):
    theme_label = serializers.CharField(source='get_theme_display', read_only=True)
    sessions_count = serializers.IntegerField(source='sessions.count', read_only=True)

    class Meta:
        model = Formation
        fields = ['id', 'slug', 'nom', 'theme', 'theme_label', 'description', 'duree_mois', 'format',
                  'sessions_count']


class FormationDetailSerializer(FormationSerializer):
    sessions = serializers.SerializerMethodField()

    class Meta(FormationSerializer.Meta):
        fields = FormationSerializer.Meta.fields + ['sessions']

    def get_sessions(self, obj):
        qs = obj.sessions.select_related('formateur').order_by('-date_debut')
        return FormationSessionSerializer(qs, many=True).data


class MesInscriptionsSerializer(serializers.ModelSerializer):
    session = FormationSessionSerializer(read_only=True)
    formation = serializers.CharField(source='session.formation.nom', read_only=True)
    formation_slug = serializers.CharField(source='session.formation.slug', read_only=True)
    statut_label = serializers.CharField(source='get_statut_display', read_only=True)
    taux_presence = serializers.IntegerField(read_only=True)

    class Meta:
        model = FormationInscription
        fields = ['id', 'formation', 'formation_slug', 'session', 'statut', 'statut_label', 'date_inscription',
                  'taux_presence', 'note_finale']
