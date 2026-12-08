"""Catalogue des permissions de l'administration : « module.action ».

Source unique côté serveur : les rôles (données) ne peuvent référencer que ces codes,
et l'interface React ne fait qu'afficher ce que le serveur autorise.
"""

# Modules de l'arborescence du cahier des charges (§5.3)
MODULES = {
    "dashboard": "Tableau de bord",
    "organisation": "Organisation",
    "fideles": "Fidèles",
    "communaute": "Communauté",
    "pastorale": "Pastorale",
    "vision": "Vision spirituelle",
    "evenements": "Événements",
    "mediatheque": "Médiathèque",
    "formation": "Formation",
    "solidarite": "Solidarité",
    "emploi_business": "Emploi et Business",
    "finances": "Finances",
    "communication": "Communication",
    "ia": "Intelligence artificielle",
    "rapports": "Rapports",
    "parametres": "Paramètres",
}

ACTIONS = {
    "view": "Consulter",
    "create": "Créer",
    "update": "Modifier",
    "delete": "Supprimer",
    "export": "Exporter",
    "manage": "Administrer / valider",
}

PERMISSIONS = frozenset(f"{m}.{a}" for m in MODULES for a in ACTIONS)


def expand(*patterns):
    """« fideles.* » → toutes les actions du module ; un code exact est vérifié."""
    codes = set()
    for p in patterns:
        module, _, action = p.partition(".")
        if action == "*":
            if module not in MODULES:
                raise ValueError(f"Module inconnu : {module}")
            codes.update(f"{module}.{a}" for a in ACTIONS)
        elif p in PERMISSIONS:
            codes.add(p)
        else:
            raise ValueError(f"Permission inconnue : {p}")
    return sorted(codes)


# Accès transitoire des comptes staff sans rôle : reproduit l'ancien back-office (tout voir, tout gérer,
# toutes assemblées) le temps d'attribuer les rôles. Désactivable : RBAC_LEGACY_STAFF_FALLBACK=False.
LEGACY_STAFF = expand(
    "dashboard.view",
    "fideles.view", "fideles.create", "fideles.update", "fideles.delete", "fideles.export",
    "pastorale.view", "pastorale.create", "pastorale.update", "pastorale.delete",
    "evenements.view", "evenements.create", "evenements.update", "evenements.delete",
    "formation.view", "formation.create", "formation.update", "formation.delete",
    "finances.view", "finances.export",
    "rapports.view",
)

# Un super-utilisateur Django reçoit en plus le paramétrage technique (jamais l'accès pastoral : §7.3)
TECHNIQUE = expand("parametres.*", "dashboard.view")
