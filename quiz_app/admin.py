"""Admin panel: edit quizzes and their questions."""
from django.contrib import admin

from .models import Question, Quiz


class QuestionInline(admin.StackedInline):
    """Edit the questions directly on the quiz page."""

    model = Question
    extra = 0


@admin.register(Quiz)
class QuizAdmin(admin.ModelAdmin):
    """List, search and edit quizzes including their questions."""

    list_display = ['id', 'title', 'user', 'created_at']
    list_filter = ['created_at', 'user']
    search_fields = ['title', 'description', 'video_url']
    inlines = [QuestionInline]


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    """List, search and edit single questions."""

    list_display = ['id', 'question_title', 'quiz', 'answer']
    list_filter = ['quiz']
    search_fields = ['question_title', 'answer']
