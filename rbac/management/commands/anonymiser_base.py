"""Anonymise une COPIE de la base (staging, recette) : identités, coordonnées, contenus pastoraux, prières,
messages, conversations IA, enfants, CV, historiques ; supprime sessions, jetons et appareils FCM (aucune
notification ne peut partir vers un vrai téléphone depuis le staging).

Refusé si DJANGO_ENV n'est pas explicitement « dev » ou « staging » (absent = production), si la base porte le nom
de PRODUCTION_DB_NAME, et sans l'option --copie-confirmee. Les volumes, dates, montants et
rattachements sont conservés pour que les statistiques et les parcours restent réalistes."""
import os

from django.apps import apps
from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import CharField, Value
from django.db.models.functions import Cast, Concat, TruncYear

ANONYME = "Contenu anonymisé."

# (app.Modèle, {champ: valeur}) ; une valeur None vide le champ ; « pk » produit un texte numéroté
REGLES = [
    ("fidele.PrayerRequest", {"title": "pk:Demande", "content": ANONYME, "audio_note": "", "temoignage": "", "masque_motif": ""}),
    ("fidele.PrayerComment", {"content": ANONYME, "masque_motif": ""}),
    ("fidele.PrayerAttachment", {"file": ""}),
    ("fidele.NotePastorale", {"titre": "pk:Note", "contenu": ANONYME}),
    ("fidele.EntretienPastoral", {"resume": ANONYME, "actions": ""}),
    ("fidele.Conseil", {"sujet": "pk:Conseil", "notes": ANONYME, "recommandations": ""}),
    ("fidele.DemandePriere", {"sujet": "pk:Sujet", "details": ANONYME, "temoignage": ""}),
    ("fidele.ProblemReport", {"title": "pk:Signalement", "description": ANONYME, "resolution_notes": ""}),
    ("fidele.ProblemAction", {"message": ANONYME}),
    ("fidele.ProblemeParticulier", {"description": ANONYME, "solution": ""}),
    ("fidele.Notification", {"body": ANONYME}),
    ("fidele.Deces", {"cause": "", "hommage": ""}),
    ("fidele.Sacrement", {"notes": "", "documents": ""}),
    ("fidele.TransferHistory", {"motif": ""}),
    ("event.VisiteDomicile", {"compte_rendu": ANONYME, "actions_suivi": "", "documents": ""}),
    ("event.ParticipationEvenement", {"commentaire": None}),
    ("eden.Mariage", {"numero_acte": "", "contrat_matrimonial": "", "notes": ""}),
    ("eden.Fiancailles", {"documents": ""}),
    ("alliance_id.DemandeRattachement", {"message": ""}),
    ("communaute.Publication", {"texte": ANONYME, "masque_motif": ""}),
    ("communaute.Commentaire", {"texte": ANONYME, "masque_motif": ""}),
    ("communaute.Story", {"texte": "", "image": ""}),
    ("communaute.PublicationImage", {"image": ""}),
    ("communaute.Signalement", {"details": ""}),
    ("messagerie.Message", {"texte": ANONYME, "fichier": "", "nom_fichier": ""}),
    ("messagerie.Conversation", {"titre": ""}),
    ("pastorale.RendezVous", {"message": "", "telephone": "", "lien_visio": "", "note_pasteur": ""}),
    ("solidarite.DemandeAide", {"situation": ANONYME, "avis": "", "motif_decision": ""}),
    ("solidarite.Etape", {"texte": ANONYME}),
    ("spiritualite.NoteJournal", {"titre": "pk:Note", "texte": ANONYME}),
    ("mentorat.Demande", {"message": ""}),
    ("mentorat.Note", {"texte": ANONYME}),
    ("emploi.Candidature", {"lettre": "", "cv": "", "note_recruteur": "", "message_candidat": ""}),
    ("emploi.ProfilCandidat", {"cv": "", "resume": ""}),
    ("emploi.ProfilRecruteur", {"telephone": "", "email_contact": ""}),
    ("business.MiseEnRelation", {"message": ANONYME, "telephone": ""}),
    ("kids.Enfant", {"prenom": "pk:Enfant"}),
    ("portail.Invitation", {"message": ""}),
    ("billetterie.Billet", {"titulaire": ""}),
]
A_SUPPRIMER = ["ia.Conversation", "fidele.Device", "sessions.Session", "socialaccount.SocialToken", "socialaccount.SocialAccount",
               "account.EmailConfirmation", "token_blacklist.OutstandingToken", "authtoken.Token", "kids.EspaceParent"]


ENVIRONNEMENTS_AUTORISES = {"dev", "staging"}


class Command(BaseCommand):
    help = "Anonymise une copie de la base (jamais la production)."

    def add_arguments(self, parser):
        parser.add_argument("--copie-confirmee", action="store_true", help="Confirme qu'il s'agit d'une copie (staging, recette)")
        parser.add_argument("--mot-de-passe-equipe", default="", help="Mot de passe de test des comptes du personnel (sinon inutilisable)")

    def handle(self, *args, **options):
        # DJANGO_ENV absent ou « prod » charge les réglages de production : seul un environnement explicite est accepté.
        if os.getenv("DJANGO_ENV", "") not in ENVIRONNEMENTS_AUTORISES:
            raise CommandError("Refusé : environnement de production (DJANGO_ENV doit valoir dev ou staging).")
        base = connection.settings_dict.get("NAME")
        if base and base == os.getenv("PRODUCTION_DB_NAME"):
            raise CommandError("Refusé : cette base porte le nom de la base de production.")
        if not options["copie_confirmee"]:
            raise CommandError("Ajoutez --copie-confirmee pour confirmer qu'il s'agit d'une copie.")
        with transaction.atomic():
            self.identites(options["mot_de_passe_equipe"])
            for label, champs in REGLES:
                self.appliquer(label, champs)
            for label in A_SUPPRIMER:
                modele = self.modele(label)
                if modele:
                    modele.objects.all().delete()
            n = 0
            for modele in apps.get_models():
                if modele.__name__.startswith("Historical"):  # historiques simple_history : copies des données personnelles
                    n += modele.objects.all().delete()[0]
        self.stdout.write(self.style.SUCCESS(f"Base « {base} » anonymisée ({n} entrées d'historique supprimées)."))

    def modele(self, label):
        try:
            return apps.get_model(label)
        except LookupError:
            return None

    def appliquer(self, label, champs):
        modele = self.modele(label)
        if not modele:
            return
        noms = {f.name for f in modele._meta.concrete_fields}
        maj = {}
        for champ, valeur in champs.items():
            if champ not in noms:
                continue
            if isinstance(valeur, str) and valeur.startswith("pk:"):
                maj[champ] = Concat(Value(valeur[3:] + " "), Cast("pk", CharField()))
            else:
                maj[champ] = valeur
        if maj:
            modele.objects.update(**maj)

    def identites(self, mot_de_passe):
        User = apps.get_model(settings.AUTH_USER_MODEL)
        num = Cast("pk", CharField())
        User.objects.update(first_name=Concat(Value("Prénom"), num), last_name=Concat(Value("Nom"), num),
                            email=Concat(Value("membre"), num, Value("@exemple.invalid")),
                            username=Concat(Value("membre"), num), password=make_password(None))
        if mot_de_passe:
            User.objects.filter(is_staff=True).update(password=make_password(mot_de_passe))
        EmailAddress = self.modele("account.EmailAddress")
        if EmailAddress:
            EmailAddress.objects.update(email=Concat(Value("membre"), Cast("user_id", CharField()), Value("@exemple.invalid")))
        Fidele = self.modele("fidele.Fidele")
        champs = {f.name for f in Fidele._meta.concrete_fields}
        vides = {c: None for c in ("phone", "firebase_uid", "signe", "eglise_origine", "lieu_bapteme", "profession",
                                   "entreprise", "mensual_revenue", "nationalite") if c in champs}
        Fidele.objects.update(photo="", **vides)
        # Âge conservé (statistiques) : date de naissance ramenée au 1er janvier de la même année
        Fidele.objects.exclude(birthdate=None).update(birthdate=TruncYear("birthdate"))
