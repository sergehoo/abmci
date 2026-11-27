from django.urls import path

from . import api

app_name = "quiz"
urlpatterns = [
    path("quiz/jour/", api.QuizDuJourView.as_view(), name="jour"),
    path("quiz/entrainement/", api.EntrainementView.as_view(), name="entrainement"),
    path("quiz/challenges/", api.ChallengesView.as_view(), name="challenges"),
    path("quiz/challenges/<int:pk>/", api.ChallengeView.as_view(), name="challenge"),
    path("quiz/moi/", api.MoiView.as_view(), name="moi"),
]
