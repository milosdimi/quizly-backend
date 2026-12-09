"""Tests for listing, reading, updating and deleting quizzes."""
from django.urls import reverse
from rest_framework import status

from auth_app.tests.helpers import BaseAPITestCase, create_quiz, create_user
from quiz_app.models import Question


class QuizTestCase(BaseAPITestCase):
    """Two users; max owns one quiz and is logged in."""

    def setUp(self):
        """Create max with a quiz, lisa without, log in max."""
        self.max = create_user('max')
        self.lisa = create_user('lisa')
        self.quiz = create_quiz(self.max)
        self.detail_url = reverse('quiz-detail', args=[self.quiz.id])
        self.client.force_authenticate(self.max)


class QuizListTests(QuizTestCase):
    """GET /api/quizzes/"""

    def test_list_returns_own_quizzes_with_questions(self):
        """The owner gets his quiz including its questions."""
        response = self.client.get(reverse('quiz-list'))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(len(response.data[0]['questions']), 1)

    def test_list_hides_quizzes_of_other_users(self):
        """Another user sees an empty list."""
        self.client.force_authenticate(self.lisa)
        response = self.client.get(reverse('quiz-list'))
        self.assertEqual(response.data, [])

    def test_list_not_authenticated(self):
        """Without login the list answers 401."""
        self.client.force_authenticate(None)
        response = self.client.get(reverse('quiz-list'))
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class QuizDetailTests(QuizTestCase):
    """GET /api/quizzes/{id}/"""

    def test_get_quiz_success(self):
        """The owner can read his quiz."""
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['title'], 'Test Quiz')
        self.assertNotIn('created_at', response.data['questions'][0])

    def test_get_quiz_not_found(self):
        """An unknown id answers 404."""
        response = self.client.get(reverse('quiz-detail', args=[9999]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_get_quiz_not_owner(self):
        """A quiz of another user answers 403."""
        self.client.force_authenticate(self.lisa)
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class QuizUpdateTests(QuizTestCase):
    """PATCH /api/quizzes/{id}/"""

    def test_update_title_and_description(self):
        """Title and description are saved."""
        data = {'title': 'New', 'description': 'New description'}
        response = self.client.patch(self.detail_url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.quiz.refresh_from_db()
        self.assertEqual(self.quiz.title, 'New')
        self.assertEqual(self.quiz.description, 'New description')

    def test_update_video_url_not_allowed(self):
        """Other fields than title and description answer 400."""
        data = {'video_url': 'https://www.youtube.com/watch?v=other'}
        response = self.client.patch(self.detail_url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('video_url', response.data)

    def test_update_empty_title(self):
        """An empty title answers 400."""
        response = self.client.patch(
            self.detail_url, {'title': ''}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_update_not_owner(self):
        """Another user cannot change the quiz."""
        self.client.force_authenticate(self.lisa)
        response = self.client.patch(
            self.detail_url, {'title': 'Hacked'}, format='json')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.quiz.refresh_from_db()
        self.assertEqual(self.quiz.title, 'Test Quiz')

    def test_put_not_allowed(self):
        """PUT is not part of the API and answers 405."""
        response = self.client.put(self.detail_url, {}, format='json')
        self.assertEqual(response.status_code,
                         status.HTTP_405_METHOD_NOT_ALLOWED)


class QuizDeleteTests(QuizTestCase):
    """DELETE /api/quizzes/{id}/"""

    def test_delete_quiz_with_questions(self):
        """The quiz and all its questions are deleted."""
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Question.objects.filter(quiz=self.quiz.id).exists())
        response = self.client.get(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_delete_not_owner(self):
        """Another user cannot delete the quiz."""
        self.client.force_authenticate(self.lisa)
        response = self.client.delete(self.detail_url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class ModelStrTests(QuizTestCase):
    """String representation of the models (used in the admin)."""

    def test_str_methods(self):
        """Quiz and question are shown by their title."""
        self.assertEqual(str(self.quiz), 'Test Quiz')
        question = self.quiz.questions.first()
        self.assertEqual(str(question), 'What is 2 + 2?')
