from __future__ import annotations

import contextlib
import tempfile
from pathlib import Path
import re
import wave

import speech_recognition as sr


class AudioProcessor:
    def extract(self, source: str) -> str:
        path = Path(source)
        if not path.exists():
            return source

        recognizer = sr.Recognizer()
        recognizer.dynamic_energy_threshold = True
        duration_s = self._duration_seconds(path)
        try:
            transcript = self._transcribe(path, recognizer, duration_s)
            header = [
                f"Audio File: {path.name}",
                f"Estimated Duration Seconds: {duration_s:.2f}",
                "Transcript:",
            ]
            return "\n".join(header) + "\n" + transcript
        except Exception:
            return (
                f"Audio File: {path.name}\n"
                f"Estimated Duration Seconds: {duration_s:.2f}\n"
                "Transcript unavailable from parser. Provide transcript text for full evaluation."
            )

    def analyze(self, source: str, extracted_text: str = "") -> dict[str, float | int]:
        path = Path(source)
        text = extracted_text or ""
        text_l = text.lower()
        duration_s = self._duration_seconds(path) if path.exists() else 0.0
        transcript_text = text
        if "transcript:" in text_l:
            transcript_text = text.split("Transcript:", 1)[-1]
        words = len(transcript_text.split())
        speaker_markers = len(re.findall(r"\b(speaker\s*\d+|host|guest|interviewer|respondent)\b", text_l))
        timestamp_markers = len(re.findall(r"\b\d{1,2}:\d{2}\b|\bminute\b|\bsecond\b|\btimestamp\b", text_l))
        analysis = {
            "duration_seconds": round(duration_s, 2),
            "transcript_words": words,
            "speaker_markers": speaker_markers,
            "timestamp_markers": timestamp_markers,
            "transcript_available": 0 if "transcript unavailable from parser" in text_l else 1,
            "chunked_transcript_likely": 1 if duration_s > 45 else 0,
        }
        return analysis

    def _duration_seconds(self, path: Path) -> float:
        if path.suffix.lower() not in {".wav", ".wave"}:
            return 0.0
        try:
            with wave.open(str(path), "rb") as wav_file:
                frames = wav_file.getnframes()
                rate = wav_file.getframerate()
                if rate <= 0:
                    return 0.0
                return round(frames / float(rate), 2)
        except Exception:
            return 0.0

    def _transcribe(self, path: Path, recognizer: sr.Recognizer, duration_s: float) -> str:
        # Chunk long WAV files to reduce drift for noisy or long recordings.
        if path.suffix.lower() in {".wav", ".wave"} and duration_s > 45:
            chunked = self._chunked_wav_transcription(path, recognizer)
            if chunked:
                return chunked

        with sr.AudioFile(str(path)) as audio_src:
            audio = recognizer.record(audio_src)
        return self._recognize_with_fallback(recognizer, audio)

    def _recognize_with_fallback(self, recognizer: sr.Recognizer, audio_data: sr.AudioData) -> str:
        try:
            return recognizer.recognize_google(audio_data)
        except Exception:
            try:
                return recognizer.recognize_sphinx(audio_data)
            except Exception:
                return ""

    def _chunked_wav_transcription(self, path: Path, recognizer: sr.Recognizer) -> str:
        chunk_seconds = 30
        texts: list[str] = []

        with contextlib.closing(wave.open(str(path), "rb")) as wf:
            framerate = wf.getframerate()
            sampwidth = wf.getsampwidth()
            nchannels = wf.getnchannels()
            total_frames = wf.getnframes()
            chunk_frames = int(chunk_seconds * framerate)
            position = 0

            while position < total_frames:
                wf.setpos(position)
                frames = wf.readframes(min(chunk_frames, total_frames - position))
                if not frames:
                    break
                position += chunk_frames

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
                    with contextlib.closing(wave.open(tmp.name, "wb")) as out_wav:
                        out_wav.setnchannels(nchannels)
                        out_wav.setsampwidth(sampwidth)
                        out_wav.setframerate(framerate)
                        out_wav.writeframes(frames)

                    try:
                        with sr.AudioFile(tmp.name) as audio_src:
                            audio = recognizer.record(audio_src)
                        chunk_text = self._recognize_with_fallback(recognizer, audio)
                    except Exception:
                        chunk_text = ""

                if chunk_text:
                    texts.append(chunk_text.strip())

        return " ".join(texts).strip()
