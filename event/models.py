import datetime
import os
import random
import uuid
from io import BytesIO

import qrcode
from PIL import Image
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import InMemoryUploadedFile
from django.db import models
from django.utils import timezone
from dateutil.rrule import rrule, DAILY, WEEKLY, MONTHLY, YEARLY
from recurrence.fields import RecurrenceField


from fidele.models import User
from abmci.utils.fichiers import NomAleatoire


def eventcode():
    code = ("EV" + str(random.randrange(0, 999999999, 1)))
    return code


def generate_qr_code(data):
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_L,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buffer = BytesIO()
    img.save(buffer, format="PNG")  # Save the image to the buffer in PNG format
    return buffer.getvalue()


# Create your models here.
class TypeEvent(models.Model):
    name = models.CharField(max_length=200)

    def __str__(self):
        return f'{self.name}  '

WEEKDAYS_MAP = {"MO":0, "TU":1, "WE":2, "TH":3, "FR":4, "SA":5, "SU":6}
WEEKDAYS_FR2EN = {"LU":"MO", "MA":"TU", "ME":"WE", "JE":"TH", "VE":"FR", "SA":"SA", "DI":"SU"}

class Evenement(models.Model):
    code = models.CharField(max_length=300, default=eventcode, unique=True, editable=False)

    # 🎯 clé de “série” pour grouper les occurrences et assurer l’idempotence
    series_id = models.UUIDField(default=uuid.uuid4, db_index=True, editable=False)

    # PROTECT : supprimer une église ou un type ne doit pas effacer les événements et leurs présences
    eglise = models.ForeignKey('fidele.Eglise', on_delete=models.PROTECT, null=True, blank=True)
    titre = models.CharField(max_length=200)
    date_debut = models.DateTimeField(default=timezone.now)
    date_fin= models.DateTimeField(default=timezone.now)
    lieu = models.CharField(max_length=100)
    description = models.TextField()
    type = models.ForeignKey('TypeEvent', on_delete=models.PROTECT, null=True, blank=True)
    banner = models.ImageField(upload_to='event/banner/', null=True, blank=True)
    # Portail web public (cahier §10) : publication explicite, désactivée par défaut
    public = models.BooleanField("publié sur le portail", default=False)
    qr_code = models.ImageField(upload_to='qrcodes/', null=True, blank=True, editable=True)

    is_recurrent = models.BooleanField(default=False)
    recurrence_rule = models.TextField(null=True, blank=True)     # "WEEKLY:SU,WE" | "DAILY" | "MONTHLY" | "YEARLY"
    end_recurrence = models.DateTimeField(null=True, blank=True)  # fin de récurrence

    # Lien optionnel vers le parent (l’événement source) pour naviguer
    parent = models.ForeignKey('self', null=True, blank=True, on_delete=models.CASCADE, related_name='children')


    class Meta:
        indexes = [
            models.Index(fields=["eglise", "date_debut"]),
            models.Index(fields=["date_fin"]),
            models.Index(fields=["series_id"]),
        ]
        # ⚠️ Unicité par série + fenêtres de temps
        constraints = [
            models.UniqueConstraint(
                fields=["series_id", "date_debut", "date_fin"],
                name="uniq_event_series_window"
            )
        ]

        # ---------- Validation ----------

    def clean(self):
        if self.is_recurrent:
            if not self.recurrence_rule:
                raise ValidationError("Pour un événement récurrent, 'recurrence_rule' est requis.")
            if not self.end_recurrence:
                # défaut robuste : +1 an
                self.end_recurrence = (self.date_debut + datetime.timedelta(days=365))
            if self.end_recurrence <= self.date_debut:
                raise ValidationError("'end_recurrence' doit être postérieure à 'date_debut'.")
        super().clean()
        # ---------- Parsing règle ----------

    def _parse_rule(self):
        rule = (self.recurrence_rule or "").strip().upper()
        if not rule:
            return DAILY, None

        if ":" in rule:
            freq_str, days_str = rule.split(":", 1)
            raw_days = [d.strip() for d in days_str.split(",") if d.strip()]
        else:
            freq_str, raw_days = rule, []

        days = []
        for d in raw_days:
            if d in WEEKDAYS_MAP:
                days.append(d)
            elif d in WEEKDAYS_FR2EN:
                days.append(WEEKDAYS_FR2EN[d])

        if freq_str == "WEEKLY":
            byweekday = [WEEKDAYS_MAP[d] for d in days if d in WEEKDAYS_MAP]
            if not byweekday:
                byweekday = [self.date_debut.weekday()]
            return WEEKLY, byweekday
        if freq_str == "MONTHLY":
            return MONTHLY, None
        if freq_str == "YEARLY":
            return YEARLY, None
        return DAILY, None
    # recurrence = RecurrenceField(null=True, blank=True)
    # ---------- Génération des occurrences (en mémoire) ----------
    def build_occurrences(self):
        """
        Construit les objets Evenement (non sauvegardés) de la série.
        - saute la première occurrence (celle-ci)
        - conserve la durée
        - copie les champs utiles
        """
        if not self.is_recurrent or not self.recurrence_rule or not self.end_recurrence:
            return []

        start = self.date_debut
        end_limit = self.end_recurrence
        if timezone.is_naive(start):
            start = timezone.make_aware(start, timezone.get_current_timezone())
        if timezone.is_naive(end_limit):
            end_limit = timezone.make_aware(end_limit, timezone.get_current_timezone())

        freq, byweekday = self._parse_rule()
        rule = rrule(freq=freq, dtstart=start, until=end_limit,
                     byweekday=byweekday if byweekday is not None else None)

        duration = self.date_fin - self.date_debut
        occurrences = []
        for occ in rule:
            if occ == start:
                continue
            ev = Evenement(
                series_id=self.series_id,  # ⚠️ même série
                parent=self,  # lien parent
                eglise=self.eglise,
                titre=self.titre,
                date_debut=occ,
                date_fin=occ + duration,
                lieu=self.lieu,
                description=self.description,
                type=self.type,
                is_recurrent=False,
                recurrence_rule=None,
                end_recurrence=None,
            )
            if self.banner:
                ev.banner = self.banner  # même fichier
            occurrences.append(ev)
        return occurrences

    def generate_and_save_qr_code(self, data=None):
        """
        Génère le QR code de l'événement et l'attache au champ `qr_code`
        SANS sauvegarder le modèle (`save=False`). Le payload encodé est le
        `code` de l'événement — ce qui garantit que chaque occurrence
        récurrente a un QR code distinct (chaque enfant possède son propre
        `code` via `default=eventcode` à l'instanciation).
        """
        # Adresse /q/<code> : lisible par l'appareil photo (page web de pointage ou application) ; les
        # applications 1.13.0 et antérieures la lisent aussi (code d'événement retrouvé en fin d'adresse).
        from event.presence import url_qr
        payload = data or url_qr(self)
        image_data = generate_qr_code(payload)

        # On peut écrire directement les bytes PNG : pas besoin du round-trip
        # PIL → BytesIO → InMemoryUploadedFile, qui était purement décoratif.
        filename = f'qr_code_{self.code}.png'
        self.qr_code.save(
            filename,
            ContentFile(image_data),
            save=False,
        )
        return self.qr_code

    def is_same_date(self):
        return self.date_debut.date() == self.date_fin.date()

    def save(self, *args, **kwargs):
        # 🔧 On ne touche au QR code QUE quand on en a besoin :
        #   - pas encore présent
        #   - ET création (pas un simple update sur un champ non lié au QR)
        if not self.qr_code:
            self.generate_and_save_qr_code()

        super().save(*args, **kwargs)

        # ⚠️ Le resize du banner via `self.banner.path` ne fonctionne pas
        # avec un storage distant (S3, GCS). On délègue désormais à une
        # tâche Celery déjà disponible (`abmci.tasks.resize_image_field`).
        # Si Celery n'est pas dispo dans l'env courant (tests, migrations),
        # on tombe en silence.
        if self.banner:
            try:
                from abmci.tasks import resize_image_field  # import retardé
                # Appel direct si pas de Celery (tests) ; sinon on pourrait
                # `.delay()` mais on garde la compat côté sync.
                resize_image_field(self.banner)
            except Exception:
                pass
    def __str__(self):
        return f'{self.titre} {self.date_debut} {self.code}'

    @property
    def invites_potentiels(self):
        from fidele.models import Fidele
        """
        Retourne tous les fidèles de l'église comme invités potentiels
        """
        if self.eglise:
            return Fidele.objects.filter(eglise=self.eglise, is_deleted=0)
        return Fidele.objects.none()

    @property
    def nombre_participants(self):
        return ParticipationEvenement.objects.filter(evenement=self).count()

    @property
    def liste_participants(self):
        return ParticipationEvenement.objects.filter(evenement=self).all()

    @property
    def taux_participation(self):
        from fidele.models import Fidele
        total_participants = Fidele.objects.count()  # Modifier selon votre modèle Fidele
        if total_participants > 0:
            return round((self.nombre_participants / total_participants) * 100, 2)
        return 0
    @property
    def nombre_invite(self):
        from fidele.models import Fidele
        invites = Fidele.objects.count()
        return invites


class ProgrammeItem(models.Model):
    """Programme d'un événement (INN-14) : séquences, intervenants, salles."""
    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="programme")
    debut = models.DateTimeField()
    fin = models.DateTimeField(null=True, blank=True)
    titre = models.CharField(max_length=200)
    intervenant = models.CharField(max_length=120, blank=True, default="")
    fonction = models.CharField("fonction de l'intervenant", max_length=120, blank=True, default="")
    description = models.TextField(blank=True, default="")
    lieu = models.CharField("salle / lieu", max_length=120, blank=True, default="")

    class Meta:
        ordering = ["debut", "pk"]

    def __str__(self):
        return self.titre


class ParticipationEvenement(models.Model):
    # from fidele.models import Fidele
    fidele = models.ForeignKey('fidele.Fidele', on_delete=models.CASCADE)
    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE)
    commentaire = models.TextField(null=True, blank=True)
    date = models.DateTimeField(auto_now_add=True)
    qr_code_scanned = models.BooleanField(default=False)

    def __str__(self):
        return f'{self.fidele} {self.evenement} {self.date}'

    class Meta:
        # Ajoutez une contrainte unique pour garantir qu'un participant ne peut pas être enregistré deux fois
        unique_together = ('fidele', 'evenement',)

    def clean(self):
        # Validez que la même personne ne peut pas être enregistrée deux fois
        existing_participations = ParticipationEvenement.objects.filter(
            fidele=self.fidele,
            evenement=self.evenement,
            # date=self.date
        ).exclude(pk=self.pk)  # Exclure l'instance actuelle lors de la vérification d'unicité

        if existing_participations.exists():
            raise ValidationError('Cette personne est déjà enregistrée pour cet événement.')


class VisiteDomicile(models.Model):
    class TypeVisite(models.TextChoices):
        PASTORALE = 'PAS', 'Pastorale'
        EVANGELISATION = 'EVA', 'Évangélisation'
        SUIVI = 'SUI', 'Suivi'
        CRISE = 'CRI', 'Crise familiale'

    visiteurs = models.ManyToManyField(User, related_name='visites_effectuees')
    foyers = models.ManyToManyField('fidele.Fidele', related_name='visites_recues')
    date_visite = models.DateTimeField()
    duree = models.DurationField(help_text="Durée en heures:minutes")
    type_visite = models.CharField(max_length=3, choices=TypeVisite.choices)
    compte_rendu = models.TextField()
    actions_suivi = models.TextField(blank=True)
    date_prochaine_visite = models.DateField(null=True, blank=True)
    documents = models.FileField(upload_to=NomAleatoire('visites/'), blank=True)

# ------------------------------------------------------------------------------------------- présence intelligente
from django.conf import settings as _settings  # noqa: E402
from django.contrib.gis.db import models as gis_models  # noqa: E402


def _rappels_defaut():
    return [5, 10, 20]


class ZonePresence(models.Model):
    """Présence intelligente : zone de géorepérage d'un événement (assemblée ou lieu externe), horaires de pointage
    et rappels. La détection dans la zone ne valide jamais la présence : elle invite à scanner le QR code.
    Sur l'événement d'origine d'une série, la zone vaut pour toutes ses dates."""
    evenement = models.OneToOneField(Evenement, on_delete=models.CASCADE, related_name="zone_presence")
    actif = models.BooleanField(default=True)
    position = gis_models.PointField(srid=4326, help_text="(longitude, latitude)")
    rayon_m = models.PositiveIntegerField("rayon (m)", default=150)
    libelle_lieu = models.CharField(max_length=160, blank=True, default="", help_text="Lieu externe")
    ouverture_min = models.PositiveIntegerField("ouverture du pointage (min avant le début)", default=30)
    fermeture_min = models.PositiveIntegerField("fermeture du pointage (min après le début)", default=90)
    rappels = models.JSONField("rappels (min après la détection)", default=_rappels_defaut, blank=True)
    intervalle_min = models.PositiveIntegerField("rappel ensuite toutes les (min)", default=15)
    qr_dynamique = models.BooleanField("QR code dynamique exigé", default=False,
                                       help_text="Le QR affiché change toutes les 30 s : une photo ne suffit plus")
    cree_par = models.ForeignKey(_settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Zone {self.evenement_id} ({self.rayon_m} m)"


class DetectionPresence(models.Model):
    """État de présence d'un fidèle pour un événement (une ligne par couple) : jamais une validation."""
    class Etat(models.TextChoices):
        DANS_ZONE = "dans_zone", "Détecté dans la zone"
        HORS_ZONE = "hors_zone", "Sorti de la zone"
        CONFIRMEE = "confirmee", "Présence confirmée (QR)"
        REFUSEE = "refusee", "Ne participe pas"

    fidele = models.ForeignKey('fidele.Fidele', on_delete=models.CASCADE, related_name="detections_presence")
    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="detections_presence")
    etat = models.CharField(max_length=10, choices=Etat.choices, default=Etat.DANS_ZONE, db_index=True)
    premiere_entree = models.DateTimeField(null=True, blank=True)
    derniere_entree = models.DateTimeField(null=True, blank=True)
    derniere_position = models.DateTimeField(null=True, blank=True, help_text="Dernier signal dans la zone")
    derniere_sortie = models.DateTimeField(null=True, blank=True)
    distance_m = models.PositiveIntegerField(null=True, blank=True)
    precision_m = models.PositiveIntegerField(null=True, blank=True)
    entrees = models.PositiveIntegerField(default=0)
    stop_envoye = models.BooleanField(default=False, help_text="Annulation des rappels déjà notifiée aux appareils")
    confirmee_le = models.DateTimeField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["fidele", "evenement"], name="detection_presence_unique")]
        indexes = [models.Index(fields=["evenement", "etat"])]


class AnnoncePresence(models.Model):
    """Déduplication de l'annonce « prochain événement » (une seule par fidèle et par événement)."""
    fidele = models.ForeignKey('fidele.Fidele', on_delete=models.CASCADE, related_name="+")
    evenement = models.ForeignKey(Evenement, on_delete=models.CASCADE, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["fidele", "evenement"], name="annonce_presence_unique")]
