"""Serializers for quizzes and their questions."""
from rest_framework import serializers

from quiz_app.models import Question, Quiz
from quiz_app.utils import build_watch_url, get_youtube_video_id


class QuestionSerializer(serializers.ModelSerializer):
    """A question with its four options and the right answer."""

    class Meta:
        model = Question
        fields = ['id', 'question_title', 'question_options', 'answer']


class QuizSerializer(serializers.ModelSerializer):
    """A quiz with all questions; only title and description can change."""

    questions = QuestionSerializer(many=True, read_only=True)

    class Meta:
        model = Quiz
        fields = [
            'id', 'title', 'description', 'created_at', 'updated_at',
            'video_url', 'questions',
        ]
        read_only_fields = ['video_url']

    def validate(self, attrs):
        """Reject fields other than title and description."""
        unknown = set(self.initial_data) - {'title', 'description'}
        if unknown:
            raise serializers.ValidationError(
                {field: 'This field cannot be changed.'
                 for field in sorted(unknown)}
            )
        return attrs


class QuestionDetailSerializer(QuestionSerializer):
    """A question including its timestamps (answer of the POST request)."""

    class Meta(QuestionSerializer.Meta):
        fields = QuestionSerializer.Meta.fields + ['created_at', 'updated_at']


class QuizDetailSerializer(QuizSerializer):
    """A new quiz whose questions include their timestamps."""

    questions = QuestionDetailSerializer(many=True, read_only=True)


class QuizCreateSerializer(serializers.Serializer):
    """Checks the YouTube URL sent to create a new quiz."""

    url = serializers.URLField()

    def validate_url(self, value):
        """Accept only YouTube links and return the standard watch URL."""
        video_id = get_youtube_video_id(value)
        if video_id is None:
            raise serializers.ValidationError(
                'Please enter a valid YouTube URL.'
            )
        return build_watch_url(video_id)
