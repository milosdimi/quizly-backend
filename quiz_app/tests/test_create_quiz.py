"""Tests for creating a quiz; yt-dlp, Whisper and Gemini are mocked."""
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import ValidationError

from auth_app.tests.helpers import (
    BaseAPITestCase, create_user, make_quiz_data,
)
from quiz_app import utils
from quiz_app.models import Quiz

VIDEO_URL = 'https://www.youtube.com/watch?v=jNQXAC9IVRw'


@patch('quiz_app.utils.transcribe_audio', return_value='Transcript')
@patch('quiz_app.utils.download_audio', return_value='audio.mp3')
class CreateQuizTests(BaseAPITestCase):
    """POST /api/quizzes/ with the slow external steps mocked."""

    def setUp(self):
        """Log in the user max."""
        self.client.force_authenticate(create_user('max'))

    def post_url(self, url=VIDEO_URL):
        """Send a YouTube URL to the create endpoint."""
        return self.client.post(
            reverse('quiz-list'), {'url': url}, format='json')

    @patch('quiz_app.utils.ask_gemini', return_value=make_quiz_data())
    def test_create_quiz_success(self, *mocks):
        """A valid URL creates a quiz with 10 questions."""
        response = self.post_url()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['title'], 'AI Quiz')
        self.assertEqual(len(response.data['questions']), 10)
        self.assertIn('created_at', response.data['questions'][0])

    @patch('quiz_app.utils.ask_gemini', return_value=make_quiz_data())
    def test_short_url_is_saved_as_watch_url(self, *mocks):
        """youtu.be links are stored in the form the frontend embeds."""
        response = self.post_url('https://youtu.be/jNQXAC9IVRw?si=x')
        self.assertEqual(response.data['video_url'], VIDEO_URL)

    def test_create_quiz_invalid_url(self, download, transcribe):
        """A link that is not YouTube answers 400 without a download."""
        response = self.post_url('https://vimeo.com/123456')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        download.assert_not_called()

    def test_create_quiz_missing_url(self, *mocks):
        """A request without URL answers 400."""
        response = self.client.post(reverse('quiz-list'), {}, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_quiz_not_authenticated(self, download, transcribe):
        """Without login nothing is downloaded and 401 is returned."""
        self.client.force_authenticate(None)
        response = self.post_url()
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        download.assert_not_called()

    @patch('quiz_app.utils.ask_gemini', side_effect=RuntimeError('down'))
    def test_gemini_error_answers_500(self, *mocks):
        """An error of the Gemini API answers 500 and saves nothing."""
        response = self.post_url()
        self.assertEqual(response.status_code,
                         status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertFalse(Quiz.objects.exists())

    @patch('quiz_app.utils.ask_gemini', return_value=make_quiz_data(9))
    def test_incomplete_quiz_answers_500(self, *mocks):
        """A quiz without exactly 10 questions is rejected."""
        response = self.post_url()
        self.assertEqual(response.status_code,
                         status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertFalse(Quiz.objects.exists())


class YoutubeUrlTests(SimpleTestCase):
    """Recognising YouTube links."""

    def test_supported_url_forms(self):
        """watch, youtu.be, shorts and mobile links are accepted."""
        urls = [
            VIDEO_URL, 'https://youtu.be/jNQXAC9IVRw',
            'https://youtube.com/shorts/jNQXAC9IVRw',
            'https://m.youtube.com/watch?feature=x&v=jNQXAC9IVRw',
        ]
        for url in urls:
            self.assertEqual(utils.get_youtube_video_id(url), 'jNQXAC9IVRw')

    def test_foreign_urls_are_rejected(self):
        """Other sites and YouTube pages without video are rejected."""
        for url in ['https://evil.de/youtube.com/watch?v=jNQXAC9IVRw',
                    'https://www.youtube.com/']:
            self.assertIsNone(utils.get_youtube_video_id(url))


class PipelineStepTests(SimpleTestCase):
    """The single steps of the pipeline with their libraries mocked."""

    def mock_downloader(self, youtube_dl, duration=60):
        """Prepare the mocked yt-dlp with a video of the given length."""
        downloader = youtube_dl.return_value.__enter__.return_value
        downloader.extract_info.return_value = {'duration': duration}
        return downloader

    @patch('quiz_app.utils.yt_dlp.YoutubeDL')
    def test_download_audio_returns_mp3_path(self, youtube_dl):
        """The mp3 file is expected in the target folder."""
        downloader = self.mock_downloader(youtube_dl)
        path = utils.download_audio(VIDEO_URL, 'folder')
        self.assertTrue(path.endswith('audio.mp3'))
        downloader.process_ie_result.assert_called_once_with(
            {'duration': 60}, download=True)

    @patch('quiz_app.utils.yt_dlp.YoutubeDL')
    def test_too_long_video_is_rejected(self, youtube_dl):
        """A video longer than the limit is not downloaded."""
        downloader = self.mock_downloader(youtube_dl, duration=60 * 60)
        with self.assertRaises(ValidationError):
            utils.download_audio(VIDEO_URL, 'folder')
        downloader.process_ie_result.assert_not_called()

    @patch('quiz_app.utils.yt_dlp.YoutubeDL')
    def test_download_error_becomes_validation_error(self, youtube_dl):
        """An unavailable video becomes a 400 error for the url field."""
        downloader = self.mock_downloader(youtube_dl)
        downloader.extract_info.side_effect = (
            utils.yt_dlp.utils.DownloadError('unavailable'))
        with self.assertRaises(ValidationError):
            utils.download_audio(VIDEO_URL, 'folder')

    @patch('quiz_app.utils.load_whisper_model')
    def test_transcribe_audio_returns_text(self, load_model):
        """Whisper's text is returned without surrounding spaces."""
        load_model.return_value.transcribe.return_value = {'text': ' Hi '}
        self.assertEqual(utils.transcribe_audio('audio.mp3'), 'Hi')

    @patch('quiz_app.utils.whisper.load_model')
    def test_whisper_model_is_loaded_once(self, load_model):
        """The cached model is loaded only once per model name."""
        utils.load_whisper_model.cache_clear()
        utils.load_whisper_model('tiny')
        utils.load_whisper_model('tiny')
        load_model.assert_called_once_with('tiny')
        utils.load_whisper_model.cache_clear()

    @patch('quiz_app.utils.genai.Client')
    def test_ask_gemini_returns_parsed_quiz(self, client):
        """The parsed answer of Gemini is returned."""
        quiz_data = make_quiz_data()
        generate = client.return_value.models.generate_content
        generate.return_value = MagicMock(parsed=quiz_data)
        self.assertEqual(utils.ask_gemini('Transcript'), quiz_data)
        self.assertIn('Transcript', generate.call_args.kwargs['contents'])


class QuizValidationTests(SimpleTestCase):
    """is_valid_quiz() checks the shape of Gemini's answer."""

    def test_valid_quiz(self):
        """10 questions with 4 options and a matching answer are valid."""
        self.assertTrue(utils.is_valid_quiz(make_quiz_data()))

    def test_missing_answer_is_invalid(self):
        """No answer from Gemini is invalid."""
        self.assertFalse(utils.is_valid_quiz(None))

    def test_answer_not_in_options_is_invalid(self):
        """The answer must be one of the options."""
        quiz_data = make_quiz_data()
        quiz_data.questions[0].answer = 'X'
        self.assertFalse(utils.is_valid_quiz(quiz_data))

    def test_duplicate_options_are_invalid(self):
        """The four options must be different."""
        quiz_data = make_quiz_data()
        quiz_data.questions[0].question_options = ['A', 'A', 'B', 'C']
        self.assertFalse(utils.is_valid_quiz(quiz_data))
