from abc import ABC, abstractmethod
from typing import Any


class CodeItem(ABC):
    type = '_codeitem'
    version = 0

    def __init__(self, slot: int|None):
        self.slot = slot

    def _get_slot(self, slot: int|None) -> int|None:
        """
        Returns this item's explicit slot if it has one, otherwise `slot`.
        """
        return slot if self.slot is None else self.slot

    @abstractmethod
    def format(self, slot: int|None) -> dict[str, dict[str, Any]]:
        """
        Returns a dictionary containing this code item's data formatted
        for a DF template JSON.
        """


def add_slot(d: dict, slot: int|None):
    if slot is not None:
        d['slot'] = slot
