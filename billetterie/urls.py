from django.urls import path

from . import api

app_name = "billetterie"
urlpatterns = [
    path("billetterie/evenements/<str:code>/", api.EvenementBilletsView.as_view(), name="evenement"),
    path("billetterie/evenements/<str:code>/commande/", api.CommanderView.as_view(), name="commander"),
    path("billetterie/mes-billets/", api.MesBilletsView.as_view(), name="mes-billets"),
    path("billetterie/commandes/<str:reference>/", api.CommandeView.as_view(), name="commande"),
    path("billetterie/commandes/<str:reference>/billets.pdf", api.BilletsPdfView.as_view(), name="pdf"),
]
