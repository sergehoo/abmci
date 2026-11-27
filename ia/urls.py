from django.urls import path

from . import api

app_name = "ia"
urlpatterns = [
    path("ia/assistant/", api.ConversationsView.as_view(), name="conversations"),
    path("ia/assistant/question/", api.QuestionView.as_view(), name="question"),
    path("ia/assistant/conversations/<int:pk>/", api.ConversationView.as_view(), name="conversation"),
]
