from django.urls import path

from . import api, predications_api

app_name = "ia"
urlpatterns = [
    path("ia/assistant/", api.ConversationsView.as_view(), name="conversations"),
    path("ia/assistant/question/", api.QuestionView.as_view(), name="question"),
    path("ia/assistant/conversations/<int:pk>/", api.ConversationView.as_view(), name="conversation"),
    path("ia/predications/recherche/", predications_api.RechercheView.as_view(), name="recherche"),
    path("ia/predications/<slug:slug>/", predications_api.SyntheseView.as_view(), name="synthese"),
    path("ia/predications/<slug:slug>/sous-titres/<str:langue>.<str:format_>", predications_api.SousTitresView.as_view(),
         name="sous-titres"),
]
