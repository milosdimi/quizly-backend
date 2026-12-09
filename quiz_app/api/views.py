"""Views for creating, listing, reading, updating and deleting quizzes."""
from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from quiz_app.models import Quiz
from quiz_app.utils import create_quiz_from_video

from .permissions import IsQuizOwner
from .serializers import (
    QuizCreateSerializer, QuizDetailSerializer, QuizSerializer,
)


class QuizViewSet(viewsets.ModelViewSet):
    """POST/GET list, GET/PATCH/DELETE detail of the user's quizzes."""

    serializer_class = QuizSerializer
    permission_classes = [IsAuthenticated, IsQuizOwner]
    http_method_names = ['get', 'post', 'patch', 'delete']

    def get_queryset(self):
        """List only own quizzes; detail sees all (404 vs. 403)."""
        quizzes = Quiz.objects.prefetch_related('questions')
        if self.action == 'list':
            return quizzes.filter(user=self.request.user)
        return quizzes

    def create(self, request, *args, **kwargs):
        """Create a quiz from a YouTube URL with yt-dlp, Whisper, Gemini."""
        serializer = QuizCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quiz = create_quiz_from_video(
            request.user, serializer.validated_data['url']
        )
        return Response(
            QuizDetailSerializer(quiz).data, status=status.HTTP_201_CREATED
        )
