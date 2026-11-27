"""Mentorat et discipulat (INN-25) : mentors validés par la pastorale, demandes, affectations, parcours
(modèles d'étapes administrables, dont la préparation au baptême), objectifs, notes et rencontres — les
rencontres sont des rendez-vous de la pastorale existante (rappels, « mes rendez-vous »)."""
from django.conf import settings
from django.db import models

TYPES = [("discipulat", "Discipulat"), ("bapteme", "Préparation au baptême"), ("nouveau", "Nouveau converti"),
         ("jeunes", "Jeunesse"), ("couple", "Couple et famille"), ("leadership", "Service et leadership")]


class Mentor(models.Model):
    class Statut(models.TextChoices):
        CANDIDAT = "candidat", "Candidature"
        VALIDE = "valide", "Validé"
        SUSPENDU = "suspendu", "Suspendu"

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="mentor")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, related_name="mentors")
    domaines = models.JSONField(default=list)
    presentation = models.TextField(blank=True, default="")
    capacite = models.PositiveSmallIntegerField(default=3)
    disponible = models.BooleanField(default=True)
    statut = models.CharField(max_length=9, choices=Statut.choices, default=Statut.CANDIDAT, db_index=True)
    valide_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    valide_le = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class ModeleParcours(models.Model):
    type = models.CharField(max_length=12, choices=TYPES)
    titre = models.CharField(max_length=160)
    etapes = models.JSONField(default=list, help_text="Liste ordonnée de {titre, description}")
    cours_academy = models.ForeignKey("academy.Cours", on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
                                      help_text="Cours en ligne recommandé (facultatif)")
    actif = models.BooleanField(default=False)
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, null=True, blank=True, related_name="+",
                               help_text="Vide : modèle national")
    updated_at = models.DateTimeField(auto_now=True)


class Demande(models.Model):
    class Statut(models.TextChoices):
        NOUVELLE = "nouvelle", "En attente"
        AFFECTEE = "affectee", "Mentor attribué"
        REFUSEE = "refusee", "Non retenue"
        ANNULEE = "annulee", "Annulée"

    demandeur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="demandes_mentorat")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, related_name="demandes_mentorat")
    type = models.CharField(max_length=12, choices=TYPES)
    message = models.TextField("attentes (confidentiel)", blank=True, default="")
    mentor_souhaite = models.ForeignKey(Mentor, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    statut = models.CharField(max_length=9, choices=Statut.choices, default=Statut.NOUVELLE, db_index=True)
    reponse = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Accompagnement(models.Model):
    class Statut(models.TextChoices):
        ACTIF = "actif", "En cours"
        TERMINE = "termine", "Terminé"
        INTERROMPU = "interrompu", "Interrompu"

    demande = models.OneToOneField(Demande, on_delete=models.CASCADE, related_name="accompagnement")
    mentor = models.ForeignKey(Mentor, on_delete=models.PROTECT, related_name="accompagnements")
    mentore = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="accompagnements_suivis")
    eglise = models.ForeignKey("fidele.Eglise", on_delete=models.CASCADE, related_name="accompagnements")
    type = models.CharField(max_length=12, choices=TYPES)
    modele = models.ForeignKey(ModeleParcours, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    statut = models.CharField(max_length=10, choices=Statut.choices, default=Statut.ACTIF, db_index=True)
    affecte_par = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    debut = models.DateField(auto_now_add=True)
    fin = models.DateField(null=True, blank=True)


class Objectif(models.Model):
    accompagnement = models.ForeignKey(Accompagnement, on_delete=models.CASCADE, related_name="objectifs")
    ordre = models.PositiveSmallIntegerField(default=1)
    titre = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    echeance = models.DateField(null=True, blank=True)
    atteint_le = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["ordre", "pk"]


class Note(models.Model):
    accompagnement = models.ForeignKey(Accompagnement, on_delete=models.CASCADE, related_name="notes")
    auteur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    texte = models.TextField()
    partagee = models.BooleanField(default=False, help_text="Visible du mentoré ; sinon réservée au mentor et à la pastorale")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class Rencontre(models.Model):
    """Rencontre de mentorat = rendez-vous pastoral (mentor dans le rôle d'accompagnant)."""
    accompagnement = models.ForeignKey(Accompagnement, on_delete=models.CASCADE, related_name="rencontres")
    rendez_vous = models.OneToOneField("pastorale.RendezVous", on_delete=models.CASCADE, related_name="rencontre_mentorat")
    sujet = models.CharField(max_length=200, blank=True, default="")
