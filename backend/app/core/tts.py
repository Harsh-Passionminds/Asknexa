from __future__ import annotations

"""AskNexa text-to-speech voice definitions and helpers."""

import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings

settings = get_settings()


@dataclass(frozen=True)
class TtsVoice:
    """A bundled Piper voice available for synthesis."""

    id: str
    label: str
    locale: str
    gender: str
    model_stem: str

    @property
    def model_path(self) -> Path:
        return settings.tts_models_dir / f"{self.model_stem}.onnx"

    @property
    def config_path(self) -> Path:
        candidates = [
            settings.tts_models_dir / f"{self.model_stem}.onnx.json",
            settings.tts_models_dir / f"{self.model_stem}.json",
        ]
        for path in candidates:
            if path.is_file():
                return path
        return candidates[0]


VOICES: dict[str, TtsVoice] = {
    "en_us_male": TtsVoice(
        id="en_us_male",
        label="American English — Male",
        locale="en-US",
        gender="male",
        model_stem="en_US-ryan-medium",
    ),
    "en_us_female": TtsVoice(
        id="en_us_female",
        label="American English — Female",
        locale="en-US",
        gender="female",
        model_stem="en_US-amy-medium",
    ),
    "en_gb_male": TtsVoice(
        id="en_gb_male",
        label="British English — Male",
        locale="en-GB",
        gender="male",
        model_stem="en_GB-northern_english_male-medium",
    ),
    "en_gb_female": TtsVoice(
        id="en_gb_female",
        label="British English — Female",
        locale="en-GB",
        gender="female",
        model_stem="en_GB-alba-medium",
    ),
    "en_in_male": TtsVoice(
        id="en_in_male",
        label="Indian English — Male",
        locale="en-IN",
        gender="male",
        model_stem="en_IN-dataset%3Dspicor-english-base%3Dljspeech-epochs%3D1089",
    ),
    "en_in_female": TtsVoice(
        id="en_in_female",
        label="Indian English — Female",
        locale="en-IN",
        gender="female",
        model_stem="hindi_accent",
    ),
}



def get_voice(voice_id: str) -> TtsVoice | None:
    return VOICES.get(voice_id)


def normalize_text(text: str) -> str:
    """Prepare user text for speech synthesis."""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    return cleaned.strip()


def user_tts_dir(user_id: int) -> Path:
    return settings.tts_dir / f"user_{user_id}"


def create_job_id() -> str:
    return str(uuid.uuid4())


def job_dir(user_id: int, job_id: str) -> Path:
    return user_tts_dir(user_id) / job_id


def job_meta_path(user_id: int, job_id: str) -> Path:
    return job_dir(user_id, job_id) / "meta.json"


def job_audio_path(user_id: int, job_id: str) -> Path:
    return job_dir(user_id, job_id) / "speech.wav"


def write_job_meta(
    user_id: int,
    job_id: str,
    *,
    voice_id: str,
    text_length: int,
    speed: float,
) -> None:
    directory = job_dir(user_id, job_id)
    directory.mkdir(parents=True, exist_ok=True)
    meta = {
        "job_id": job_id,
        "user_id": user_id,
        "voice_id": voice_id,
        "text_length": text_length,
        "speed": speed,
        "filename": "speech.wav",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    job_meta_path(user_id, job_id).write_text(json.dumps(meta, indent=2), encoding="utf-8")


def read_job_meta(user_id: int, job_id: str) -> dict | None:
    path = job_meta_path(user_id, job_id)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def piper_is_available() -> bool:
    binary = settings.tts_piper_binary
    if not binary.is_file() or binary.stat().st_size == 0:
        return False
    if binary.stat().st_mode & 0o111:
        return True
    # Some deployments copy the binary without the execute bit; fix in place when possible.
    try:
        binary.chmod(binary.stat().st_mode | 0o755)
    except OSError:
        return False
    return bool(binary.stat().st_mode & 0o111)


def voice_is_available(voice_id: str) -> bool:
    voice = get_voice(voice_id)
    if not voice:
        return False
    return voice.model_path.is_file() and voice.config_path.is_file()


def any_voice_available() -> bool:
    return any(voice_is_available(voice.id) for voice in VOICES.values())


def voice_models_available() -> bool:
    """True when every bundled voice has model files (strict check)."""
    return all(voice_is_available(voice.id) for voice in VOICES.values())


def tts_engine_ready() -> bool:
    """True when narration can run with at least one bundled voice."""
    return settings.tts_enabled and piper_is_available() and any_voice_available()


def narration_unavailable_reason(voice_id: str | None = None) -> str | None:
    """Return a user-safe reason narration is unavailable, or None if ready."""
    if not settings.tts_enabled:
        return "Text to audio is turned off on this server."

    if not piper_is_available():
        return (
            "The speech engine is not set up on this server. "
            "Ask your administrator to run the offline bundle setup."
        )

    if not any_voice_available():
        return (
            "Speech voice files are missing on this server. "
            "Ask your administrator to run the offline bundle setup."
        )

    if voice_id and not voice_is_available(voice_id):
        voice = get_voice(voice_id)
        label = voice.label if voice else "selected voice"
        return f"The {label} voice is not available. Try a different accent or voice."

    return None
