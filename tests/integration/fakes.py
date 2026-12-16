"""Test doubles for the integration tests."""

from collections.abc import Sequence

DIMENSIONS = 1024
ALPHABET = "abcdefghijklmnopqrstuvwxyz"


class LetterEmbedder:
    """Letter counts as a unit vector: texts with the same letters are close."""

    model_name = "fake-letters"

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def encode(self, text: str) -> list[int]:
        return [ord(char) for char in text]

    def decode(self, token_ids: Sequence[int]) -> str:
        return "".join(chr(token) for token in token_ids)

    @staticmethod
    def _vector(text: str) -> list[float]:
        counts = [float(text.lower().count(letter)) for letter in ALPHABET]
        counts += [0.0] * (DIMENSIONS - len(counts))
        norm = sum(value * value for value in counts) ** 0.5 or 1.0
        return [value / norm for value in counts]
