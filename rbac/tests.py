"""RBAC : résolution des droits par rôle × action × assemblée, accès transitoire, feature flags."""
from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings

from abmci.factories import fidele_of, make_eglise, make_user
from rbac.catalogue import PERMISSIONS, expand
from rbac.models import AccessRole, FeatureFlag, RoleAssignment
from rbac.services import flags_for, resolve_grants


def attribuer(user, code, eglise=None, actif=True):
    return RoleAssignment.objects.create(user=user, role=AccessRole.objects.get(code=code), eglise=eglise,
                                         is_active=actif)


def recharger(user):
    user.__dict__.pop("_rbac_grants", None)
    return user


class ResolutionTests(TestCase):
    def setUp(self):
        self.a, self.b = make_eglise("Cocody"), make_eglise("Yopougon")

    def test_roles_initiaux_valides(self):
        codes = set(AccessRole.objects.values_list("code", flat=True))
        self.assertTrue({"super_admin", "admin_national", "admin_local", "secretaire", "tresorier", "pasteur",
                         "moderateur", "responsable_groupe", "admin_regional"} <= codes)
        for role in AccessRole.objects.all():
            self.assertTrue(set(role.permissions) <= PERMISSIONS, role.code)
        # Confidentialité : un rôle technique ne confère pas d'accès pastoral
        self.assertFalse(any(p.startswith("pastorale.") for p in AccessRole.objects.get(code="super_admin").permissions))

    def test_fidele_sans_role_n_a_aucun_droit(self):
        self.assertTrue(resolve_grants(make_user("simple")).is_empty)

    def test_role_local_limite_a_son_assemblee(self):
        u = make_user("secretaire_a")
        attribuer(u, "secretaire", self.a)
        g = resolve_grants(u)
        self.assertTrue(g.has("fideles.view", self.a.pk))
        self.assertFalse(g.has("fideles.view", self.b.pk))
        self.assertFalse(g.has("finances.view"))
        self.assertFalse(g.legacy)

    def test_cumul_de_roles_sur_plusieurs_assemblees(self):
        u = make_user("regional")
        attribuer(u, "admin_regional", self.a)
        attribuer(u, "admin_regional", self.b)
        self.assertEqual(resolve_grants(u).eglises_for("fideles.view"), {self.a.pk, self.b.pk})

    def test_role_national_et_attribution_inactive(self):
        u = make_user("national")
        attribuer(u, "admin_national")
        attribuer(u, "tresorier", self.a, actif=False)
        g = resolve_grants(u)
        self.assertIsNone(g.eglises_for("fideles.view"))
        self.assertFalse(g.has("finances.update"))  # rôle trésorier inactif

    def test_staff_sans_role_garde_l_acces_de_l_ancien_back_office(self):
        g = resolve_grants(make_user("operateur", staff=True))
        self.assertTrue(g.legacy)
        self.assertIsNone(g.eglises_for("fideles.view"))
        self.assertFalse(g.has("parametres.manage"))

    def test_superuser_recoit_le_parametrage_technique(self):
        g = resolve_grants(make_user("root", superuser=True))
        self.assertTrue(g.has("parametres.manage"))

    def test_un_role_attribue_remplace_l_acces_transitoire(self):
        u = make_user("staff_role", staff=True)
        attribuer(u, "tresorier", self.a)
        g = resolve_grants(recharger(u))
        self.assertFalse(g.legacy)
        self.assertFalse(g.has("fideles.view"))

    @override_settings(RBAC_LEGACY_STAFF_FALLBACK=False)
    def test_acces_transitoire_desactivable(self):
        self.assertTrue(resolve_grants(make_user("staff_off", staff=True)).is_empty)

    def test_validation_de_la_portee(self):
        u = make_user("v")
        with self.assertRaises(ValidationError):
            RoleAssignment(user=u, role=AccessRole.objects.get(code="pasteur")).full_clean()
        with self.assertRaises(ValidationError):
            RoleAssignment(user=u, role=AccessRole.objects.get(code="admin_national"), eglise=self.a).full_clean()
        with self.assertRaises(ValidationError):
            AccessRole(code="x", name="X", permissions=["inconnu.view"]).full_clean()

    def test_expand(self):
        self.assertEqual(len(expand("fideles.*")), 6)
        with self.assertRaises(ValueError):
            expand("fideles.voler")


class FlagsTests(TestCase):
    def test_flags_globaux_et_par_assemblee(self):
        a, b = make_eglise("A"), make_eglise("B")
        self.assertFalse(FeatureFlag.objects.get(code="messagerie").enabled)
        self.assertTrue(FeatureFlag.objects.get(code="prieres").enabled)  # déjà en production
        pilote = FeatureFlag.objects.get(code="stories")
        pilote.enabled = True
        pilote.save()
        pilote.eglises.add(a)

        membre_a = make_user("membre_a")
        f = fidele_of(membre_a)
        f.eglise = a
        f.save()
        membre_b = make_user("membre_b")
        f = fidele_of(membre_b)
        f.eglise = b
        f.save()
        from django.contrib.auth import get_user_model
        membre_a, membre_b = (get_user_model().objects.get(pk=u.pk) for u in (membre_a, membre_b))
        self.assertTrue(flags_for(membre_a)["stories"])
        self.assertFalse(flags_for(membre_b)["stories"])
        self.assertFalse(flags_for(membre_a)["messagerie"])
