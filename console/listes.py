"""Outils communs des écrans de liste (cahier ADM-01 à ADM-07) : pagination serveur, tri contrôlé,
export CSV compatible Excel, journal d'audit des actions sensibles."""
import csv
import io
import logging

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

audit = logging.getLogger("console.audit")


class ConsolePagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "count": self.page.paginator.count,
            "page": self.page.number,
            "pages": self.page.paginator.num_pages,
            "page_size": self.get_page_size(self.request),
            "results": data,
        })


def ordonner(queryset, request, champs, defaut):
    """`?ordering=-nom` : seules les clés publiques de `champs` (clé → champs ORM) sont acceptées."""
    demande = (request.query_params.get("ordering") or "").strip()
    cle = demande.lstrip("-")
    if cle not in champs:
        demande, cle = defaut, defaut.lstrip("-")
    signe = "-" if demande.startswith("-") else ""
    return queryset.order_by(*[f"{signe}{c}" for c in champs[cle]], "pk")


def export_csv(nom, entetes, lignes):
    """CSV « ; » + BOM UTF-8 : s'ouvre directement dans Excel (paramètres régionaux FR)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(entetes)
    for ligne in lignes:
        # Neutralise les formules (injection CSV) : =, +, -, @ en tête de cellule
        writer.writerow([f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v for v in ligne])
    resp = HttpResponse("﻿" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{nom}-{timezone.localdate():%Y%m%d}.csv"'
    return resp


def tracer(request, action, objet=None, **details):
    """Trace d'audit applicative (en plus de l'historique des modèles)."""
    audit.info("%s par %s (#%s) sur %s %s", action, request.user, request.user.pk,
               objet.__class__.__name__ if objet is not None else "-", getattr(objet, "pk", ""),
               extra={"details": details})
