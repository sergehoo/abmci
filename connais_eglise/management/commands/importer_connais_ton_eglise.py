"""Import initial des contenus officiels de l'ABMCI (« Connais ton Église », INN-31).

    python manage.py importer_connais_ton_eglise [--fichier chemin.json] [--simulation]

- Lit un fichier local versionné (connais_eglise/donnees/) : aucune requête réseau, aucun aspirateur de site.
- Idempotent : chaque élément porte une clé stable. Ré-exécuter ne crée pas de doublon ; un élément dont la source a
  changé est mis à jour, sauf s'il a été modifié depuis par la rédaction (il est alors laissé tel quel et signalé).
- Les textes passent par le nettoyage commun (HTML, scripts, liens hors liste blanche, publicités) et les images sont
  réencodées sans métadonnées.
- Rien n'est publié : les contenus créés ou mis à jour attendent la validation éditoriale dans la console."""
import hashlib
import json
import re
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from connais_eglise import balisage
from connais_eglise.images import preparer_image
from connais_eglise.models import Article, Dirigeant, Media, Ministere, Rubrique, Statut

DOSSIER = Path(__file__).resolve().parents[2] / "donnees"


def empreinte_source(element):
    return hashlib.sha256(json.dumps(element, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:64]


class Command(BaseCommand):
    help = "Importe (ou met à jour) les contenus officiels « Connais ton Église » — sans publication."

    def add_arguments(self, parser):
        parser.add_argument("--fichier", default=str(DOSSIER / "connais_ton_eglise.json"))
        parser.add_argument("--simulation", action="store_true", help="Affiche les opérations sans rien enregistrer")

    def handle(self, *args, fichier, simulation, **options):
        chemin = Path(fichier)
        if not chemin.exists():
            raise CommandError(f"Fichier introuvable : {chemin}")
        self.images = chemin.parent / "images"
        donnees = json.loads(chemin.read_text(encoding="utf-8"))
        self.bilan = {"créés": 0, "mis à jour": 0, "inchangés": 0, "conservés (modifiés par la rédaction)": 0}
        self.medias, self.simulation = {}, simulation
        with transaction.atomic():
            # 1. Rubriques (squelettes) : les médias s'y rattachent ; 2. médias ; 3. textes qui citent les médias
            rubriques, self.squelettes = {}, set()
            for ordre, r in enumerate(donnees.get("rubriques", []), start=1):
                cle = f"rubrique/{r['code']}"
                obj = Rubrique.objects.filter(cle_import=cle).first()
                if obj is None:
                    obj = Rubrique.objects.create(cle_import=cle, code=r["code"], titre=r["titre"], ordre=ordre,
                                                  statut=Statut.EN_VALIDATION)
                    self.squelettes.add(cle)
                rubriques[r["code"]] = obj
            for ordre, m in enumerate(donnees.get("medias", []), start=1):
                self.medias[m["cle"]] = self._media(m, ordre, rubriques)
            # Les textes citent les médias par clé (« media:logo ») : résolus une fois les médias créés
            for ordre, r in enumerate(donnees.get("rubriques", []), start=1):
                self._rubrique(r, ordre)
                for o, a in enumerate(r.get("articles", []), start=1):
                    self._article(a, o, rubriques[r["code"]], r["code"])
            for ordre, d in enumerate(donnees.get("dirigeants", []), start=1):
                self._element(Dirigeant, f"dirigeant/{d['cle']}", d, ordre,
                              {"nom": d["nom"], "fonction": d["fonction"], "resume": d.get("resume", ""),
                               "biographie": self._texte(d.get("biographie", ""))}, image=("photo", d.get("photo")))
            for ordre, m in enumerate(donnees.get("ministeres", []), start=1):
                self._element(Ministere, f"ministere/{m['slug']}", m, ordre,
                              {"nom": m["nom"], "slug": m["slug"], "accroche": m.get("accroche", ""),
                               "description": self._texte(m.get("description", ""))}, image=("image", m.get("image")))
            if simulation:
                transaction.set_rollback(True)
        prefixe = "[simulation] " if simulation else ""
        self.stdout.write(self.style.SUCCESS(prefixe + " · ".join(f"{k} : {v}" for k, v in self.bilan.items())))
        self.stdout.write("Contenus en attente de validation éditoriale (console → Communication → Connais ton Église).")

    # -------------------------------------------------------------------------------------------------------------
    def _texte(self, texte):
        def media(m):
            obj = self.medias.get(m.group(2))
            return f"![{m.group(1)}](media:{obj.pk})" if obj else ""
        propre = balisage.nettoyer(re.sub(r"!\[([^\]]*)\]\(media:([a-z0-9-]+)\)", media, texte or ""))
        return propre

    def _rubrique(self, r, ordre):
        champs = {"code": r["code"], "titre": r["titre"], "sous_titre": r.get("sous_titre", ""),
                  "icone": r.get("icone", ""), "module_lie": r.get("module_lie", ""),
                  "lien_externe": r.get("lien_externe", ""), "libelle_lien": r.get("libelle_lien", ""),
                  "introduction": self._texte(r.get("introduction", ""))}
        source = {k: v for k, v in r.items() if k != "articles"}
        return self._element(Rubrique, f"rubrique/{r['code']}", source, ordre, champs, image=("image", r.get("image")))

    def _article(self, a, ordre, rubrique, code):
        return self._element(Article, f"article/{code}/{a['slug']}", a, ordre,
                             {"rubrique": rubrique, "titre": a["titre"], "slug": a["slug"],
                              "resume": a.get("resume", ""), "contenu": self._texte(a.get("contenu", "")),
                              "video_url": a.get("video_url", "")}, image=("image", a.get("image")))

    def _media(self, m, ordre, rubriques):
        return self._element(Media, f"media/{m['cle']}", m, ordre,
                             {"rubrique": rubriques.get(m.get("rubrique")), "type": m.get("type", "image"),
                              "titre": m.get("titre", ""), "legende": m.get("legende", ""),
                              "credit": m.get("credit", ""), "video_url": m.get("video_url", "")},
                             image=("image", m.get("image")))

    def _element(self, modele, cle, source, ordre, champs, image=(None, None)):
        signature = empreinte_source(source)
        obj = modele.objects.filter(cle_import=cle).first()
        if obj is not None:
            ancienne_source, _, ancien_contenu = obj.empreinte_import.partition(":")
            if ancien_contenu and obj.empreinte_contenu() != ancien_contenu:
                self.bilan["conservés (modifiés par la rédaction)"] += 1
                self.stdout.write(self.style.WARNING(f"  conservé (modifié depuis l'import) : {cle}"))
                return obj
            if ancienne_source == signature:
                self.bilan["inchangés"] += 1
                return obj
            etat = "créés" if cle in self.squelettes else "mis à jour"
        else:
            obj, etat = modele(cle_import=cle, ordre=ordre), "créés"
        for k, v in champs.items():
            setattr(obj, k, v)
        obj.source_url = source.get("source_url", "")
        champ_image, nom_image = image
        if champ_image and nom_image:
            fichier = self.images / nom_image
            if not fichier.exists():
                raise CommandError(f"Image introuvable : {fichier}")
            propre = preparer_image(SimpleUploadedFile(nom_image, fichier.read_bytes()))
            if not self.simulation:  # le stockage de fichiers n'est pas annulé avec la transaction
                getattr(obj, champ_image).save(nom_image, propre, save=False)
        obj.full_clean(exclude=["cle_import", "empreinte_import", *(["image", "photo"] if self.simulation else [])])
        if etat == "créés" or obj.statut != Statut.EN_VALIDATION:
            obj.statut, obj.soumis_par, obj.commentaire_validation = Statut.EN_VALIDATION, None, ""
        obj.save()
        obj.empreinte_import = f"{signature}:{obj.empreinte_contenu()}"
        obj.save(update_fields=["empreinte_import"])
        self.bilan[etat] += 1
        return obj
