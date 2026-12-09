"""Helpers that turn a YouTube video into a saved quiz.

Pipeline: download the audio with yt-dlp (FFmpeg converts it to mp3),
transcribe it locally with Whisper, let Gemini Flash write the quiz and
save quiz and questions in the database.
"""
import os
import re
import tempfile
from functools import lru_cache

import whisper
import yt_dlp
from django.conf import settings
from django.db import transaction
from google import genai
from google.genai import types
from pydantic import BaseModel
from rest_framework.exceptions import APIException, ValidationError

from .models import Question, Quiz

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


class QuizGenerationError(APIException):
    """Raised when the AI could not create a usable quiz."""

    status_code = 500
    default_detail = 'The quiz could not be generated. Please try again.'
    default_code = 'quiz_generation_failed'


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
    except yt_dlp.utils.DownloadError:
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
    return result['text'].strip()


def ask_gemini(transcript):
    """Send the transcript to Gemini and return the parsed quiz data."""
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    response = client.models.generate_content(
        model=settings.GEMINI_MODEL,
        contents=QUIZ_PROMPT.format(transcript=transcript),
        config=types.GenerateContentConfig(
            response_mime_type='application/json',
            response_schema=QuizData,
        ),
    )
    return response.parsed


def is_valid_quiz(quiz_data):
    """Check: 10 questions, 4 different options, answer is one option."""
    if quiz_data is None or len(quiz_data.questions) != 10:
        return False
    return all(
        len(set(question.question_options)) == 4
        and question.answer in question.question_options
        for question in quiz_data.questions
    )


def generate_quiz_data(transcript):
    """Let Gemini write the quiz and make sure it has the right shape."""
    try:
        quiz_data = ask_gemini(transcript)
    except Exception:
        raise QuizGenerationError()
    if not is_valid_quiz(quiz_data):
        raise QuizGenerationError()
    return quiz_data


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
    """Run the whole pipeline: audio, transcript, quiz, database."""
    with tempfile.TemporaryDirectory() as target_dir:
        audio_path = download_audio(video_url, target_dir)
        transcript = transcribe_audio(audio_path)
    quiz_data = generate_quiz_data(transcript)
    return save_quiz(user, video_url, quiz_data)
