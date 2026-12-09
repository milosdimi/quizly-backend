"""Serializers for quizzes and their questions."""
from rest_framework import serializers

from quiz_app.models import Question, Quiz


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
