"""Shared helpers for the tests of all apps."""
from django.contrib.auth.models import User
from django.test import override_settings
from rest_framework.test import APITestCase

from quiz_app.models import Question, Quiz
from quiz_app.utils import QuestionData, QuizData

PASSWORD = 'Test1234'
FAST_HASHERS = [
    'django.contrib.auth.hashers.MD5PasswordHasher',
    'django.contrib.auth.hashers.PBKDF2PasswordHasher',
]


def create_user(username='max'):
    """Create a user with the default test password."""
    return User.objects.create_user(
        username=username, email=f'{username}@test.de', password=PASSWORD
    )


def create_quiz(user, title='Test Quiz'):
    """Create a quiz with one question for the given user."""
    quiz = Quiz.objects.create(
        user=user, title=title, description='Description',
        video_url='https://www.youtube.com/watch?v=jNQXAC9IVRw',
    )
    Question.objects.create(
        quiz=quiz, question_title='What is 2 + 2?',
        question_options=['3', '4', '5', '6'], answer='4',
    )
    return quiz


def make_quiz_data(question_count=10):
    """Return quiz data in the shape Gemini answers with."""
    questions = [
        QuestionData(
            question_title=f'Question {number}',
            question_options=['A', 'B', 'C', 'D'], answer='A',
        )
        for number in range(1, question_count + 1)
    ]
    return QuizData(title='AI Quiz', description='AI', questions=questions)


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class BaseAPITestCase(APITestCase):
    """Base class: fast password hashing and a login helper."""

    def login(self, username='max'):
        """Log in through the API so the client stores the auth cookies."""
        return self.client.post(
            '/api/login/', {'username': username, 'password': PASSWORD},
            format='json',
        )
