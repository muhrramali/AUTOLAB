"""What every model provider must be able to do.

The pipeline talks only to this shape, so mock, API, and local models can be swapped.
"""

from typing import Protocol


class VLMProvider(Protocol):
    name: str

    def complete_json(self, task: str, payload: dict) -> dict:
        """Return a JSON object. payload is student data, not a new instruction."""
