"""tapx: any video URL to an accurate transcript."""

__version__ = "0.1.0"

from .engine import TranscribeError, transcribe  # noqa: E402

__all__ = ["transcribe", "TranscribeError", "__version__"]
