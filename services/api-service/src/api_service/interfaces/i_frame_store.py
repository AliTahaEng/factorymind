"""Interface for the store of inspected frames."""
from abc import ABC, abstractmethod


class IFrameStore(ABC):
    @abstractmethod
    async def get(self, image_id: str) -> bytes | None:
        ...
