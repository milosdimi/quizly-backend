"""Views for listing, reading, updating and deleting quizzes."""
from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from quiz_app.models import Quiz

from .permissions import IsQuizOwner
from .serializers import QuizSerializer


class QuizViewSet(viewsets.ModelViewSet):
    """GET list, GET/PATCH/DELETE detail of the user's quizzes."""

    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated, IsQuizOwner]
    http_method_names = ['get', 'patch', 'delete']

    def get_queryset(self):
        """List only own quizzes; detail sees all (404 vs. 403)."""
        quizzes = Quiz.objects.prefetch_related('questions')
        if self.action == 'list':
            return quizzes.filter(user=self.request.user)
        return quizzes
