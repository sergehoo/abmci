"""Module Fidèles de la console (API v2) : référentiel cloisonné par assemblée.

Règles : lecture limitée au périmètre `fideles.view` (404 hors périmètre, sans révéler l'existence),
création / modification / suppression soumises à `fideles.create|update|delete` sur l'assemblée
concernée, changement d'assemblée uniquement par transfert (historisé), suppression logique."""
from datetime import timedelta

from allauth.utils import generate_unique_username
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django_countries.serializer_fields import CountryField
from phonenumber_field.serializerfields import PhoneNumberField
from rest_framework import serializers, status
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from fidele.models import (BAPTEME_CHOICES, MARITAL_CHOICES, SEXE_CHOICES, Department, Eglise, Fidele, Fonction,
                           MembreType)
from fidele.transferts import transferer_fidele

from .listes import ConsolePagination, export_csv, ordonner, tracer
from .views import ConsoleAPIView

User = get_user_model()

STATUTS = {"membre": "Membre actif", "fiss": "FISS", "autres": "Visiteur / sympathisant"}
TRI = {
    "nom": ("user__last_name", "user__first_name"),
    "prenom": ("user__first_name", "user__last_name"),
    "eglise": ("eglise__name",),
    "date_entree": ("date_entree",),
    "created_at": ("created_at",),
}


def _ref(obj, label=None):
    if obj is None:
        return None
    return {"id": obj.pk, "name": label or getattr(obj, "name", None) or str(obj)}


def _nom(f):
    return (f.user.get_full_name() or f.user.username).strip() if f.user_id else f"Fidèle {f.pk}"


def _photo(request, f):
    return request.build_absolute_uri(f.photo.url) if f.photo else None


# ---- Sérialiseurs -----------------------------------------------------------------------------------
class FideleLigneSerializer(serializers.ModelSerializer):
    nom = serializers.SerializerMethodField()
    email = serializers.EmailField(source="user.email")
    phone = serializers.CharField(read_only=True)
    eglise = serializers.SerializerMethodField()
    departement = serializers.SerializerMethodField()
    fonction = serializers.SerializerMethodField()
    statut = serializers.CharField(read_only=True)
    photo = serializers.SerializerMethodField()
    supprime = serializers.SerializerMethodField()

    class Meta:
        model = Fidele
        fields = ["id", "nom", "email", "phone", "sexe", "eglise", "departement", "fonction", "statut",
                  "date_entree", "created_at", "photo", "supprime"]

    def get_nom(self, f):
        return _nom(f)

    def get_eglise(self, f):
        return _ref(f.eglise)

    def get_departement(self, f):
        return _ref(f.departement)

    def get_fonction(self, f):
        return _ref(f.fonction)

    def get_photo(self, f):
        return _photo(self.context["request"], f)

    def get_supprime(self, f):
        return f.is_deleted == 1


class FideleFicheSerializer(FideleLigneSerializer):
    first_name = serializers.CharField(source="user.first_name")
    last_name = serializers.CharField(source="user.last_name")
    contry = CountryField(read_only=True)
    type_membre = serializers.SerializerMethodField()
    conjoint = serializers.SerializerMethodField()
    pere = serializers.SerializerMethodField()
    mere = serializers.SerializerMethodField()
    roles = serializers.SerializerMethodField()
    age = serializers.SerializerMethodField()
    transferts = serializers.SerializerMethodField()
    droits = serializers.SerializerMethodField()
    derniere_connexion = serializers.DateTimeField(source="user.last_login", read_only=True)

    class Meta(FideleLigneSerializer.Meta):
        fields = FideleLigneSerializer.Meta.fields + [
            "first_name", "last_name", "qlook_id", "birthdate", "age", "situation_matrimoniale", "signe",
            "nbr_enfants", "contry", "nationalite", "eglise_origine", "date_bapteme", "type_bapteme",
            "lieu_bapteme", "profession", "entreprise", "type_membre", "membre", "conjoint", "pere", "mere",
            "roles", "transferts", "droits", "derniere_connexion", "alliance_id"]

    alliance_id = serializers.SerializerMethodField()

    def get_alliance_id(self, f):
        from alliance_id.models import AllianceId
        carte = AllianceId.pour(f.user)
        return {"numero": carte.numero, "statut": carte.statut, "version": carte.version_carte}

    def get_type_membre(self, f):
        return _ref(f.type_membre)

    def _lien(self, autre):
        return {"id": autre.pk, "name": _nom(autre)} if autre else None

    def get_conjoint(self, f):
        return self._lien(f.marie_a)

    def get_pere(self, f):
        return self._lien(f.pere)

    def get_mere(self, f):
        return self._lien(f.mere)

    def get_roles(self, f):
        return [r.name for r in f.roles.all()]

    def get_age(self, f):
        return f.age()

    def get_transferts(self, f):
        return [{"date": t.date_transfert, "de": _ref(t.ancienne_eglise), "vers": _ref(t.nouvelle_eglise),
                 "motif": t.motif, "par": (t.effectue_par.get_full_name() or t.effectue_par.username)
                 if t.effectue_par_id else None}
                for t in f.transferts.select_related("ancienne_eglise", "nouvelle_eglise", "effectue_par")]

    def get_droits(self, f):
        g = self.context["grants"]
        portee = f.eglise_id
        if portee is None:  # fiche sans assemblée : réservée aux droits nationaux
            return {a: g.is_national(f"fideles.{a}") for a in ("update", "delete")} | {
                "transfer": g.is_national("fideles.update")}
        return {"update": g.has("fideles.update", portee), "delete": g.has("fideles.delete", portee),
                "transfer": g.has("fideles.update", portee)}


class FideleEcritureSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False)  # création uniquement (identifiant de connexion)
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all(), required=False, allow_null=True)
    sexe = serializers.ChoiceField(SEXE_CHOICES, required=False, allow_null=True, allow_blank=True)
    situation_matrimoniale = serializers.ChoiceField(MARITAL_CHOICES, required=False, allow_null=True,
                                                     allow_blank=True)
    birthdate = serializers.DateField(required=False, allow_null=True)
    phone = PhoneNumberField(required=False, allow_null=True, allow_blank=True, region="CI")
    contry = CountryField(required=False, allow_null=True, allow_blank=True)
    nationalite = serializers.CharField(max_length=70, required=False, allow_null=True, allow_blank=True)
    signe = serializers.CharField(max_length=500, required=False, allow_null=True, allow_blank=True)
    nbr_enfants = serializers.IntegerField(min_value=0, max_value=50, required=False, allow_null=True)
    eglise_origine = serializers.CharField(max_length=270, required=False, allow_null=True, allow_blank=True)
    date_entree = serializers.DateField(required=False, allow_null=True)
    date_bapteme = serializers.DateField(required=False, allow_null=True)
    type_bapteme = serializers.ChoiceField(BAPTEME_CHOICES, required=False, allow_null=True, allow_blank=True)
    lieu_bapteme = serializers.CharField(max_length=100, required=False, allow_null=True, allow_blank=True)
    profession = serializers.CharField(max_length=270, required=False, allow_null=True, allow_blank=True)
    entreprise = serializers.CharField(max_length=270, required=False, allow_null=True, allow_blank=True)
    membre = serializers.ChoiceField([(0, "Visiteur / sympathisant"), (1, "Membre actif"), (2, "FISS")],
                                     required=False)
    type_membre = serializers.PrimaryKeyRelatedField(queryset=MembreType.objects.all(), required=False,
                                                     allow_null=True)
    departement = serializers.PrimaryKeyRelatedField(queryset=Department.objects.all(), required=False,
                                                     allow_null=True)
    fonction = serializers.PrimaryKeyRelatedField(queryset=Fonction.objects.all(), required=False, allow_null=True)
    conjoint = serializers.IntegerField(required=False, allow_null=True)
    pere = serializers.IntegerField(required=False, allow_null=True)
    mere = serializers.IntegerField(required=False, allow_null=True)

    CHAMPS_FIDELE = ["sexe", "situation_matrimoniale", "birthdate", "phone", "contry", "nationalite", "signe",
                     "nbr_enfants", "eglise_origine", "date_entree", "date_bapteme", "type_bapteme", "lieu_bapteme",
                     "profession", "entreprise", "membre", "type_membre", "departement", "fonction"]
    LIENS = {"conjoint": "marie_a", "pere": "pere", "mere": "mere"}

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Un compte existe déjà avec cet e-mail.")
        return value.lower()

    def validate(self, data):
        instance = self.instance
        if instance is None and not data.get("email"):
            raise serializers.ValidationError({"email": "L'e-mail est obligatoire pour créer un fidèle."})
        if instance is not None and ("email" in data or "eglise" in data):
            raise serializers.ValidationError(
                {"eglise": "L'e-mail et l'assemblée ne se modifient pas ici (l'assemblée change par transfert)."})
        visibles = self.context["visibles"]
        for champ in self.LIENS:
            pk = data.get(champ)
            if pk is None:
                continue
            if instance is not None and pk == instance.pk:
                raise serializers.ValidationError({champ: "Un fidèle ne peut pas être lié à lui-même."})
            if not visibles.filter(pk=pk).exists():
                raise serializers.ValidationError({champ: "Fidèle introuvable dans votre périmètre."})
        for champ in ("sexe", "situation_matrimoniale", "type_bapteme", "contry", "phone"):
            if data.get(champ) == "":
                data[champ] = None
        return data

    def appliquer(self, fidele, data):
        for champ in self.CHAMPS_FIDELE:
            if champ in data:
                setattr(fidele, champ, data[champ])
        for champ, attr in self.LIENS.items():
            if champ in data:
                setattr(fidele, f"{attr}_id", data[champ])

    def create(self, data):
        with transaction.atomic():
            user = User.objects.create_user(
                username=generate_unique_username([data["first_name"], data["last_name"], data["email"], "user"]),
                email=data["email"], first_name=data["first_name"], last_name=data["last_name"])
            user.set_unusable_password()  # le fidèle activera son compte via « mot de passe oublié »
            user.save(update_fields=["password"])
            fidele, _ = Fidele.objects.get_or_create(user=user)  # créée par le signal post_save
            fidele.eglise = data.get("eglise")
            self.appliquer(fidele, data)
            fidele._history_user = self.context["request"].user
            fidele.save()
        return fidele

    def update(self, fidele, data):
        with transaction.atomic():
            user = fidele.user
            for champ in ("first_name", "last_name"):
                if champ in data:
                    setattr(user, champ, data[champ])
            user.save(update_fields=["first_name", "last_name"])
            self.appliquer(fidele, data)
            fidele._history_user = self.context["request"].user
            fidele.save()
        return fidele


# ---- Vues -------------------------------------------------------------------------------------------
class FideleBase(ConsoleAPIView):
    required_permission = "fideles.view"

    def visibles(self, avec_corbeille=False):
        qs = self.request.grants.filter(Fidele.objects.all(), "fideles.view")
        return qs if avec_corbeille else qs.exclude(is_deleted=1)

    def objet(self, pk, avec_corbeille=True):
        return get_object_or_404(self.visibles(avec_corbeille).select_related(
            "user", "eglise", "departement", "fonction", "type_membre", "marie_a__user", "pere__user", "mere__user"),
            pk=pk)

    def exiger(self, action, fidele):
        g = self.request.grants
        ok = g.has(f"fideles.{action}", fidele.eglise_id) if fidele.eglise_id else g.is_national(f"fideles.{action}")
        if not ok:
            raise PermissionDenied("Action non autorisée sur ce fidèle.")

    def contexte(self):
        return {"request": self.request, "grants": self.request.grants, "visibles": self.visibles()}

    def filtrer(self):
        p = self.request.query_params
        corbeille = p.get("corbeille") == "1"
        if corbeille and not self.request.grants.has("fideles.delete"):
            raise PermissionDenied("La corbeille est réservée aux droits de suppression.")
        qs = self.visibles(avec_corbeille=True)
        qs = qs.filter(is_deleted=1) if corbeille else qs.exclude(is_deleted=1)
        q = (p.get("q") or "").strip()
        if q:
            for mot in q.split()[:4]:
                qs = qs.filter(Q(user__first_name__icontains=mot) | Q(user__last_name__icontains=mot)
                               | Q(user__email__icontains=mot) | Q(phone__icontains=mot) | Q(qlook_id__iexact=mot))
        for cle in ("eglise", "departement", "fonction"):
            val = p.get(cle)
            if val:
                if not val.isdigit():
                    raise serializers.ValidationError({cle: "Identifiant invalide."})
                qs = qs.filter(**{f"{cle}_id": int(val)})
        if p.get("sexe") in dict(SEXE_CHOICES):
            qs = qs.filter(sexe=p["sexe"])
        statut = p.get("statut")
        if statut == "membre":
            qs = qs.filter(membre=1)
        elif statut == "fiss":
            qs = qs.filter(membre=2)
        elif statut == "autres":
            qs = qs.filter(Q(membre=0) | Q(membre__isnull=True))
        if (p.get("nouveaux") or "").isdigit():
            qs = qs.filter(created_at__gte=timezone.now() - timedelta(days=int(p["nouveaux"])))
        return ordonner(qs.select_related("user", "eglise", "departement", "fonction"), self.request, TRI, "nom")


class FideleListeView(FideleBase):
    def get(self, request):
        pagination = ConsolePagination()
        page = pagination.paginate_queryset(self.filtrer(), request, view=self)
        return pagination.get_paginated_response(
            FideleLigneSerializer(page, many=True, context=self.contexte()).data)

    def post(self, request):
        ser = FideleEcritureSerializer(data=request.data, context=self.contexte())
        ser.is_valid(raise_exception=True)
        eglise = ser.validated_data.get("eglise")
        g = request.grants
        if not (g.has("fideles.create", eglise.pk) if eglise else g.is_national("fideles.create")):
            raise PermissionDenied("Création non autorisée pour cette assemblée." if eglise
                                   else "Précisez l'assemblée du fidèle.")
        fidele = ser.save()
        tracer(request, "creation_fidele", fidele)
        return Response(FideleFicheSerializer(self.objet(fidele.pk), context=self.contexte()).data,
                        status=status.HTTP_201_CREATED)


class FideleExportView(FideleBase):
    required_permission = "fideles.export"

    def get(self, request):
        qs = self.filtrer()
        # Limité aux assemblées où l'export est autorisé (peut être plus restreint que la consultation)
        qs = request.grants.filter(qs, "fideles.export")
        tracer(request, "export_fideles", filtres=dict(request.query_params), lignes=qs.count())
        lignes = ([_nom(f), f.user.email, str(f.phone or ""), f.sexe or "", f.eglise.name if f.eglise_id else "",
                   f.departement.name if f.departement_id else "", f.fonction.name if f.fonction_id else "",
                   f.statut, f.date_entree or "", f.created_at.date() if f.created_at else ""]
                  for f in qs.iterator(chunk_size=500))
        return export_csv("fideles", ["Nom", "E-mail", "Téléphone", "Sexe", "Assemblée", "Département",
                                      "Fonction", "Statut", "Date d'entrée", "Inscrit le"], lignes)


class FideleDetailView(FideleBase):
    def get(self, request, pk):
        fidele = self.objet(pk)
        if fidele.is_deleted == 1:  # fiche en corbeille : visible des seuls droits de suppression (sinon 404)
            try:
                self.exiger("delete", fidele)
            except PermissionDenied:
                raise Http404 from None
        return Response(FideleFicheSerializer(fidele, context=self.contexte()).data)

    def patch(self, request, pk):
        fidele = self.objet(pk, avec_corbeille=False)
        self.exiger("update", fidele)
        ser = FideleEcritureSerializer(fidele, data=request.data, partial=True, context=self.contexte())
        ser.is_valid(raise_exception=True)
        ser.save()
        tracer(request, "modification_fidele", fidele, champs=sorted(ser.validated_data))
        return Response(FideleFicheSerializer(self.objet(pk), context=self.contexte()).data)

    def delete(self, request, pk):
        """Suppression logique (corbeille) : aucune donnée n'est effacée."""
        fidele = self.objet(pk, avec_corbeille=False)
        self.exiger("delete", fidele)
        fidele.is_deleted = 1
        fidele._history_user = request.user
        fidele.save(update_fields=["is_deleted"])
        tracer(request, "corbeille_fidele", fidele)
        return Response(status=status.HTTP_204_NO_CONTENT)


class FideleRestaurerView(FideleBase):
    def post(self, request, pk):
        fidele = self.objet(pk)
        self.exiger("delete", fidele)
        fidele.is_deleted = 0
        fidele._history_user = request.user
        fidele.save(update_fields=["is_deleted"])
        tracer(request, "restauration_fidele", fidele)
        return Response(FideleFicheSerializer(self.objet(pk), context=self.contexte()).data)


class TransfertSerializer(serializers.Serializer):
    eglise = serializers.PrimaryKeyRelatedField(queryset=Eglise.objects.all())
    motif = serializers.CharField(min_length=3, max_length=2000)


class FideleTransfertView(FideleBase):
    def post(self, request, pk):
        fidele = self.objet(pk, avec_corbeille=False)
        self.exiger("update", fidele)
        ser = TransfertSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        cible = ser.validated_data["eglise"]
        if cible.pk == fidele.eglise_id:
            raise serializers.ValidationError({"eglise": "Le fidèle appartient déjà à cette assemblée."})
        transferer_fidele(fidele, cible, ser.validated_data["motif"], request.user)
        tracer(request, "transfert_fidele", fidele, vers=cible.pk)
        # Le fidèle peut sortir du périmètre de l'auteur : on renvoie seulement le résultat
        return Response({"id": fidele.pk, "eglise": _ref(cible),
                         "visible": request.grants.has("fideles.view", cible.pk)})


class FideleHistoriqueView(FideleBase):
    """Historique des modifications de la fiche (ADM-07), lisible : libellés français, noms au lieu d'identifiants."""
    LIBELLES = {"+": "Création", "~": "Modification", "-": "Suppression"}
    MASQUES = {"slug", "qlook_id", "firebase_uid", "history_id", "history_date", "history_change_reason",
               "history_type", "history_user", "user", "created_at"}
    CHAMPS = {
        "birthdate": "Date de naissance", "sexe": "Sexe", "situation_matrimoniale": "Situation matrimoniale",
        "signe": "Signe particulier", "nbr_enfants": "Nombre d'enfants", "contry": "Pays", "phone": "Téléphone",
        "nationalite": "Nationalité", "eglise_origine": "Église d'origine", "date_entree": "Date d'entrée",
        "date_bapteme": "Date de baptême", "type_bapteme": "Type de baptême", "lieu_bapteme": "Lieu de baptême",
        "profession": "Profession", "entreprise": "Entreprise", "mensual_revenue": "Revenu mensuel",
        "salary_currency": "Devise", "marie_a": "Conjoint(e)", "pere": "Père", "mere": "Mère",
        "type_membre": "Type de membre", "membre": "Statut", "location": "Localité", "departement": "Département",
        "fonction": "Fonction", "eglise": "Assemblée", "famille_alliance": "Famille", "photo": "Photo",
        "sortie": "Sortie", "is_deleted": "Corbeille",
    }
    STATUTS = {"0": "Visiteur / sympathisant", "1": "Membre actif", "2": "FISS"}
    RELATIONS = {"departement": Department, "fonction": Fonction, "eglise": Eglise, "type_membre": MembreType}
    FIDELES = {"marie_a", "pere", "mere"}

    def _valeur(self, champ, v, cache):
        if v is None or v == "":
            return None
        if champ == "membre":
            return self.STATUTS.get(str(v), str(v))
        if champ == "is_deleted":
            return "Oui" if str(v) == "1" else "Non"
        modele = self.RELATIONS.get(champ) or (Fidele if champ in self.FIDELES else None)
        if modele is not None:
            cle = (modele, v)
            if cle not in cache:
                obj = modele.objects.filter(pk=v).select_related(*(["user"] if modele is Fidele else [])).first()
                cache[cle] = (_nom(obj) if modele is Fidele else str(obj)) if obj else f"#{v}"
            return cache[cle]
        return str(v)

    def get(self, request, pk):
        fidele = self.objet(pk)
        records = list(fidele.history.select_related("history_user").order_by("-history_date")[:50])
        entrees, cache = [], {}
        for i, rec in enumerate(records):
            precedent = records[i + 1] if i + 1 < len(records) else None
            changements = []
            if precedent is not None:
                delta = rec.diff_against(precedent)
                changements = [{"champ": self.CHAMPS.get(c.field, c.field), "avant": self._valeur(c.field, c.old, cache),
                                "apres": self._valeur(c.field, c.new, cache)}
                               for c in delta.changes if c.field not in self.MASQUES]
                if not changements:
                    continue
            u = rec.history_user
            entrees.append({"date": rec.history_date, "type": self.LIBELLES.get(rec.history_type, rec.history_type),
                            "par": (u.get_full_name() or u.username) if u else None, "changements": changements})
        return Response(entrees)


class ReferentielsView(ConsoleAPIView):
    """Listes de référence des formulaires (valeurs réelles de la base)."""

    def get(self, request):
        g = request.grants
        scope = g.eglises_for("fideles.view")
        eglises = Eglise.objects.order_by("name")
        return Response({
            "eglises_perimetre": [_ref(e) for e in (eglises if scope is None else eglises.filter(pk__in=scope))],
            "eglises": [_ref(e) for e in eglises],  # cibles de transfert
            "departements": [_ref(d) for d in Department.objects.order_by("name")],
            "fonctions": [_ref(f) for f in Fonction.objects.order_by("name")],
            "types_membre": [_ref(t) for t in MembreType.objects.order_by("name")],
            "sexes": [{"id": k, "name": v} for k, v in SEXE_CHOICES],
            "situations": [{"id": k, "name": v.title()} for k, v in MARITAL_CHOICES],
            "baptemes": [{"id": k, "name": v} for k, v in BAPTEME_CHOICES],
            "statuts": [{"id": k, "name": v} for k, v in STATUTS.items()],
            "membres": [{"id": 0, "name": "Visiteur / sympathisant"}, {"id": 1, "name": "Membre actif"},
                        {"id": 2, "name": "FISS"}],
        })
