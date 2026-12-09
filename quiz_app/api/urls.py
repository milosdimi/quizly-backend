"""URL routes of the quiz app."""
from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import QuizViewSet

router = SimpleRouter()
router.register('quizzes', QuizViewSet, basename='quiz')

urlpatterns = [
    path('', include(router.urls)),
]
