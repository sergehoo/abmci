"""Alliance Solidarité (INN-17) : demandes d'aide sociale, instruction, décision, attribution, suivi.

Identité des bénéficiaires protégée : dossiers visibles des seules personnes ayant `solidarite.*` sur
l'assemblée ; notifications sans détail ; statistiques et rapports agrégés ; aucun affichage public sans
consentement explicite."""
from django.conf import settings
from django.db import models


class DemandeAide(models.Model):
    class Type(models.TextChoices):
        ALIMENTAIRE = "alimentaire", "Aide alimentaire"
        SCOLAIRE = "scolaire", "Aide scolaire"
        SANTE = "sante", "Santé"
        LOGEMENT = "logement", "Logement"
        FAMILLE = "famille", "Soutien familial"
        EMPLOI = "emploi", "Insertion professionnelle"
        AUTRE = "autre", "Autre"

    class Statut(models.TextChoices):
        DEPOSEE = "deposee", "Déposée"
        INSTRUCTION = "instruction", "En instruction"
        VALIDEE = "validee", "Accordée"
        REFUSEE = "refusee", "Non retenue"
        ATTRIBUEE = "attribuee", "Aide remise"
        CLOTUREE = "cloturee", "Clôturée"

    beneficiaire = models.ForeignKey("fidele.Fidele", on_delete=models.CASCADE, related_name="demandes_aide")
    deposee_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, related_name="demandes_aide")
    type = models.CharField(max_length=12, choices=Type.choices)
    situation = models.TextField("situation (confidentiel)")
    personnes_foyer = models.PositiveSmallIntegerField(null=True, blank=True)
    montant_demande = models.PositiveIntegerField(null=True, blank=True)
    urgence = models.BooleanField(default=False)
    statut = models.CharField(max_length=12, choices=Statut.choices, default=Statut.DEPOSEE, db_index=True)
    instructeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                    related_name="demandes_aide_instruites")
    avis = models.TextField("avis d'instruction (interne)", blank=True, default="")
    aide_accordee = models.CharField("nature de l'aide accordée", max_length=300, blank=True, default="")
    montant_accorde = models.PositiveIntegerField(null=True, blank=True)
    motif_decision = models.CharField("message au bénéficiaire", max_length=500, blank=True, default="")
    decide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name="+")
    decide_le = models.DateTimeField(null=True, blank=True)
    consentement_temoignage = models.BooleanField(
        default=False, help_text="Le bénéficiaire accepte qu'un témoignage anonymisé soit partagé")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "demande d'aide"
        verbose_name_plural = "demandes d'aide"
        indexes = [models.Index(fields=["eglise", "statut"])]

    @property
    def numero(self):
        return f"SOL-{self.created_at:%Y}-{self.pk:05d}" if self.pk and self.created_at else ""

    def __str__(self):
        return self.numero or "Demande d'aide"


class Etape(models.Model):
    """Journal du dossier : notes internes, changements de statut, messages au bénéficiaire."""
    demande = models.ForeignKey(DemandeAide, on_delete=models.CASCADE, related_name="etapes")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    texte = models.TextField()
    visible_beneficiaire = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class Attribution(models.Model):
    """Remise effective d'une aide (vivres, kit scolaire, versement…)."""
    demande = models.ForeignKey(DemandeAide, on_delete=models.CASCADE, related_name="attributions")
    date = models.DateField()
    nature = models.CharField(max_length=200)
    montant = models.PositiveIntegerField(null=True, blank=True)
    remis_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    notes = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]
