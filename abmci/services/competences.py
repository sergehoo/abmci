"""Référentiel unique des compétences / activités (`fidele.Competence`), partagé par Alliance Emploi et
Alliance Business : un libellé déjà connu (casse et espaces ignorés) est réutilisé, jamais dupliqué."""
from fidele.models import Competence


def resoudre(valeurs, categorie="Métier", limite=20):
    """Identifiants ou libellés → compétences existantes (créées seulement si le libellé est inconnu)."""
    resultat, vus = [], set()
    for v in list(valeurs or [])[:limite]:
        c = None
        if isinstance(v, int) or (isinstance(v, str) and v.isdigit()):
            c = Competence.objects.filter(pk=int(v)).first()
        else:
            libelle = " ".join(str(v).split())[:100]
            if libelle:
                c = Competence.objects.filter(nom__iexact=libelle).order_by("pk").first()
                if c is None:
                    c = Competence.objects.create(nom=libelle[:1].upper() + libelle[1:], categorie=categorie[:50])
        if c and c.pk not in vus:
            vus.add(c.pk)
            resultat.append(c)
    return resultat


def liste(competences):
    return [{"id": c.pk, "nom": c.nom, "categorie": c.categorie} for c in competences]
