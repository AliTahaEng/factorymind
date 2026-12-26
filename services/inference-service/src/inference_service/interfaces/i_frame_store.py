"""Abstract interface for the store of inspected frames."""
from abc import ABC, abstractmethod


class IFrameStore(ABC):
    @abstractmethod
    async def save(self, image_id: str, image_bytes: bytes) -> None:
        ...
