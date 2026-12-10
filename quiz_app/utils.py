"""Helpers that turn a YouTube video into a saved quiz.

Pipeline: download the audio with yt-dlp (FFmpeg converts it to mp3),
transcribe it locally with Whisper, let Gemini Flash write the quiz and
save quiz and questions in the database.
"""
import logging
import os
import re
import tempfile
import time
from functools import lru_cache

import whisper
import yt_dlp
from django.conf import settings
from django.db import transaction
from google import genai
from google.genai import errors, types
from pydantic import BaseModel
from rest_framework.exceptions import ValidationError

from .exceptions import AIRequestRejected, AIServiceUnavailable
from .exceptions import InvalidAIResponse
from .models import Question, Quiz

logger = logging.getLogger(__name__)

YOUTUBE_ID_PATTERN = re.compile(
    r'^https?://(?:www\.|m\.)?'
    r'(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/)|youtu\.be/)'
    r'([\w-]{11})'
)

QUIZ_PROMPT = """You create a quiz from the transcript of a YouTube video.
Rules:
- Write in the same language as the transcript.
- Ask about the video itself; never mention the word "transcript".
- The transcript is machine made: silently fix obvious word errors.
- A short, catchy title (max. 80 characters) and a one sentence description.
- Exactly 10 questions about the content of the video.
- Every question has exactly 4 different answer options.
- "answer" is exactly the text of the one correct option.

Transcript:
{transcript}"""

# Limits for one Gemini request (Gemini accepts deadlines from 10 s on).
# There is no automatic retry: the fallback models are the retry.
GEMINI_MAX_SECONDS = 25
GEMINI_MIN_SECONDS = 10


class QuestionData(BaseModel):
    """Structure of one question that Gemini has to return."""

    question_title: str
    question_options: list[str]
    answer: str


class QuizData(BaseModel):
    """Structure of the whole quiz that Gemini has to return."""

    title: str
    description: str
    questions: list[QuestionData]


def get_youtube_video_id(url):
    """Return the 11 character video id of a YouTube URL or None."""
    match = YOUTUBE_ID_PATTERN.match(url)
    return match.group(1) if match else None


def build_watch_url(video_id):
    """Return the standard watch URL the frontend can embed."""
    return f'https://www.youtube.com/watch?v={video_id}'


def get_download_options(target_dir):
    """yt-dlp settings: best audio only, converted to mp3 by FFmpeg."""
    return {
        'format': 'bestaudio/best',
        'outtmpl': os.path.join(target_dir, 'audio.%(ext)s'),
        'noplaylist': True,
        'quiet': True,
        'noprogress': True,
        'postprocessors': [
            {'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3'},
        ],
    }


def check_video_length(video_info):
    """Reject videos longer than MAX_VIDEO_MINUTES (Whisper would be slow)."""
    max_minutes = settings.MAX_VIDEO_MINUTES
    if (video_info.get('duration') or 0) > max_minutes * 60:
        raise ValidationError({'url': [
            f'The video is too long. Please use a video of at most '
            f'{max_minutes} minutes.'
        ]})


def download_audio(video_url, target_dir):
    """Download the audio track as mp3 into target_dir and return its path."""
    options = get_download_options(target_dir)
    try:
        with yt_dlp.YoutubeDL(options) as downloader:
            video_info = downloader.extract_info(video_url, download=False)
            check_video_length(video_info)
            downloader.process_ie_result(video_info, download=True)
    except yt_dlp.utils.DownloadError as error:
        logger.warning('Download of %s failed: %s', video_url, error)
        raise ValidationError({'url': ['This video could not be loaded.']})
    return os.path.join(target_dir, 'audio.mp3')


@lru_cache(maxsize=1)
def load_whisper_model(model_name):
    """Load the Whisper model once and keep it in memory."""
    return whisper.load_model(model_name)


def transcribe_audio(audio_path):
    """Turn the audio file into text with the local Whisper model."""
    model = load_whisper_model(settings.WHISPER_MODEL)
    result = model.transcribe(audio_path, fp16=False)
    transcript = result['text'].strip()
    if not transcript:
        raise ValidationError({'url': [
            'No spoken words were found in this video.'
        ]})
    return transcript


def get_gemini_models():
    """The main model first, then the fallbacks for overloaded times."""
    return [settings.GEMINI_MODEL, *settings.GEMINI_FALLBACK_MODELS]


def get_http_options(seconds):
    """Gemini request options: deadline in milliseconds, no retries."""
    return types.HttpOptions(
        timeout=int(seconds * 1000),
        retry_options=types.HttpRetryOptions(attempts=1),
    )


def ask_gemini(transcript, model, seconds):
    """Send the transcript to one Gemini model and return the quiz data.

    Gemini cancels the request after `seconds`. An answer that cannot be
    parsed becomes an empty (invalid) quiz.
    """
    client = genai.Client(
        api_key=settings.GEMINI_API_KEY,
        http_options=get_http_options(seconds),
    )
    response = client.models.generate_content(
        model=model,
        contents=QUIZ_PROMPT.format(transcript=transcript),
        config=types.GenerateContentConfig(
            response_mime_type='application/json',
            response_schema=QuizData,
        ),
    )
    return response.parsed or QuizData(title='', description='', questions=[])


def is_valid_quiz(quiz_data):
    """Check: 10 questions, 4 different options, answer is one option."""
    if quiz_data is None or len(quiz_data.questions) != 10:
        return False
    return all(
        len(set(question.question_options)) == 4
        and question.answer in question.question_options
        for question in quiz_data.questions
    )


def is_overload(error):
    """True for errors that may pass: 5xx (e.g. 503) or 429 (quota)."""
    return isinstance(error, errors.ServerError) or error.code == 429


def try_gemini_model(transcript, model, seconds):
    """Ask one model; log failures and return None if it is unavailable."""
    try:
        return ask_gemini(transcript, model, seconds)
    except errors.APIError as error:
        logger.error('Gemini %s error %s %s: %s',
                     model, error.code, error.status, error.message)
        if not is_overload(error):
            raise AIRequestRejected()
    except Exception:
        logger.exception('Gemini %s could not be reached.', model)
    return None


def seconds_for_gemini(deadline, model):
    """Time the next model may use, or None if too little time is left."""
    seconds_left = deadline - time.monotonic()
    if seconds_left < GEMINI_MIN_SECONDS:
        logger.error('No time left to ask Gemini %s.', model)
        return None
    return min(seconds_left, GEMINI_MAX_SECONDS)


def generate_quiz_data(transcript, deadline):
    """Try the Gemini models until one writes a usable quiz in time."""
    answered = False
    for model in get_gemini_models():
        seconds = seconds_for_gemini(deadline, model)
        if seconds is None:
            break
        quiz_data = try_gemini_model(transcript, model, seconds)
        if is_valid_quiz(quiz_data):
            return quiz_data
        if quiz_data is not None:
            answered = True
            logger.error('Gemini %s returned an unusable quiz: %r',
                         model, quiz_data)
    raise InvalidAIResponse() if answered else AIServiceUnavailable()


@transaction.atomic
def save_quiz(user, video_url, quiz_data):
    """Save the quiz with all its questions in one transaction."""
    quiz = Quiz.objects.create(
        user=user, video_url=video_url,
        title=quiz_data.title, description=quiz_data.description,
    )
    Question.objects.bulk_create(
        Question(quiz=quiz, **question.model_dump())
        for question in quiz_data.questions
    )
    return quiz


def create_quiz_from_video(user, video_url):
    """Run the whole pipeline: audio, transcript, quiz, database.

    Everything has to finish within QUIZ_TIME_LIMIT_SECONDS, because the
    proxy in front of the server closes longer requests.
    """
    deadline = time.monotonic() + settings.QUIZ_TIME_LIMIT_SECONDS
    with tempfile.TemporaryDirectory() as target_dir:
        audio_path = download_audio(video_url, target_dir)
        transcript = transcribe_audio(audio_path)
    quiz_data = generate_quiz_data(transcript, deadline)
    return save_quiz(user, video_url, quiz_data)
