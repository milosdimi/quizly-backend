"""Tests for creating a quiz; yt-dlp, Whisper and Gemini are mocked."""
import time
from unittest.mock import MagicMock, patch

from django.conf import settings
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.exceptions import ValidationError

from google.genai import errors

from auth_app.tests.helpers import (
    BaseAPITestCase, create_user, make_quiz_data,
)
from quiz_app import utils
from quiz_app.models import Quiz

VIDEO_URL = 'https://www.youtube.com/watch?v=jNQXAC9IVRw'


def gemini_error(error_class, code, message='high demand'):
    """Build an error like the Gemini SDK raises it."""
    return error_class(code, {'error': {
        'code': code, 'message': message, 'status': 'TEST',
    }})


OVERLOADED = gemini_error(errors.ServerError, 503)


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

    def post_with_server_error(self):
        """Post a URL and check that the errors are logged."""
        with self.assertLogs('quiz_app', 'ERROR') as quiz_logs, \
                self.assertLogs('django.request', 'ERROR'):
            response = self.post_url()
        self.assertFalse(Quiz.objects.exists())
        return response, quiz_logs.output

    @patch('quiz_app.utils.ask_gemini',
           side_effect=[OVERLOADED, make_quiz_data()])
    def test_overloaded_model_falls_back_to_next(self, ask_gemini, *mocks):
        """If the main model is overloaded, the next model writes the quiz."""
        with self.assertLogs('quiz_app', 'ERROR') as logs:
            response = self.post_url()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('503', logs.output[0])
        self.assertEqual(ask_gemini.call_args_list[1].args[1],
                         settings.GEMINI_FALLBACK_MODELS[0])

    @patch('quiz_app.utils.ask_gemini', side_effect=OVERLOADED)
    def test_all_models_overloaded_answers_503(self, ask_gemini, *mocks):
        """When every model is overloaded the answer is 503."""
        response, logs = self.post_with_server_error()
        self.assertEqual(response.status_code,
                         status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(ask_gemini.call_count, len(logs))
        self.assertEqual(response.data['detail'].code,
                         'ai_service_unavailable')

    @patch('quiz_app.utils.ask_gemini',
           side_effect=gemini_error(errors.ClientError, 429))
    def test_quota_exceeded_answers_503(self, *mocks):
        """An exhausted free quota (429) also answers 503."""
        response, logs = self.post_with_server_error()
        self.assertEqual(response.status_code,
                         status.HTTP_503_SERVICE_UNAVAILABLE)

    @patch('quiz_app.utils.ask_gemini',
           side_effect=gemini_error(errors.ClientError, 400))
    def test_rejected_request_answers_500(self, ask_gemini, *mocks):
        """A rejected request (e.g. invalid API key) is a server problem."""
        response, logs = self.post_with_server_error()
        self.assertEqual(response.status_code,
                         status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertEqual(response.data['detail'].code, 'ai_request_rejected')
        self.assertEqual(ask_gemini.call_count, 1)

    @patch('quiz_app.utils.ask_gemini', side_effect=ConnectionError('down'))
    def test_gemini_not_reachable_answers_503(self, *mocks):
        """A network error towards Gemini answers 503."""
        response, logs = self.post_with_server_error()
        self.assertEqual(response.status_code,
                         status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn('could not be reached', logs[0])

    @override_settings(QUIZ_TIME_LIMIT_SECONDS=5)
    @patch('quiz_app.utils.ask_gemini', return_value=make_quiz_data())
    def test_no_time_left_answers_503(self, ask_gemini, *mocks):
        """Without enough time left Gemini is not asked at all."""
        response, logs = self.post_with_server_error()
        self.assertEqual(response.status_code,
                         status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertIn('No time left', logs[0])
        ask_gemini.assert_not_called()

    @patch('quiz_app.utils.ask_gemini', return_value=make_quiz_data(9))
    def test_incomplete_quiz_answers_502(self, *mocks):
        """If no model writes exactly 10 questions the answer is 502."""
        response, logs = self.post_with_server_error()
        self.assertEqual(response.status_code, status.HTTP_502_BAD_GATEWAY)
        self.assertIn('unusable quiz', logs[0])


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
        with self.assertLogs('quiz_app', 'WARNING'), \
                self.assertRaises(ValidationError):
            utils.download_audio(VIDEO_URL, 'folder')

    @patch('quiz_app.utils.load_whisper_model')
    def test_transcribe_audio_returns_text(self, load_model):
        """Whisper's text is returned without surrounding spaces."""
        load_model.return_value.transcribe.return_value = {'text': ' Hi '}
        self.assertEqual(utils.transcribe_audio('audio.mp3'), 'Hi')

    @patch('quiz_app.utils.load_whisper_model')
    def test_video_without_speech_is_rejected(self, load_model):
        """An empty transcript is not sent to Gemini but answers 400."""
        load_model.return_value.transcribe.return_value = {'text': '  '}
        with self.assertRaises(ValidationError):
            utils.transcribe_audio('audio.mp3')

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
        self.assertEqual(
            utils.ask_gemini('Transcript', 'model', 15), quiz_data)
        self.assertIn('Transcript', generate.call_args.kwargs['contents'])
        options = client.call_args.kwargs['http_options']
        self.assertEqual(options.timeout, 15_000)
        self.assertEqual(options.retry_options.attempts, 1)

    @patch('quiz_app.utils.genai.Client')
    def test_unparsable_answer_becomes_invalid_quiz(self, client):
        """A Gemini answer that cannot be parsed counts as invalid."""
        generate = client.return_value.models.generate_content
        generate.return_value = MagicMock(parsed=None)
        quiz_data = utils.ask_gemini('Transcript', 'model', 15)
        self.assertFalse(utils.is_valid_quiz(quiz_data))


class GeminiTimeBudgetTests(SimpleTestCase):
    """seconds_for_gemini() shares the time left between the models."""

    def test_time_per_model_is_capped(self):
        """With plenty of time a model gets at most GEMINI_MAX_SECONDS."""
        deadline = time.monotonic() + 80
        seconds = utils.seconds_for_gemini(deadline, 'model')
        self.assertEqual(seconds, utils.GEMINI_MAX_SECONDS)

    def test_model_gets_only_the_time_left(self):
        """Near the deadline a model only gets the remaining seconds."""
        deadline = time.monotonic() + 15
        seconds = utils.seconds_for_gemini(deadline, 'model')
        self.assertTrue(10 <= seconds <= 15)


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
