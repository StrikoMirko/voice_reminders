import logging
from faster_whisper import WhisperModel
from config import WHISPER_MODEL, WHISPER_LANGUAGE

logger = logging.getLogger(__name__)

_model = None


def get_model():
    global _model
    if _model is None:
        logger.info(f"Loading Whisper model '{WHISPER_MODEL}' (first load may take a moment)...")
        _model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
        logger.info("Whisper model loaded")
    return _model


def transcribe(audio_path: str) -> str:
    model = get_model()
    logger.info(f"Transcribing: {audio_path} (language hint: {WHISPER_LANGUAGE or 'auto'})")
    segments, info = model.transcribe(audio_path, beam_size=5, language=WHISPER_LANGUAGE)
    text = " ".join(seg.text.strip() for seg in segments)
    logger.info(f"Done — {len(text)} chars, detected language: {info.language} ({info.language_probability:.0%})")
    return text.strip()
