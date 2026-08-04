"""
Abstract Base Strategy Class for USTEC_Tested_V1_Engine.
"""

from abc import ABC, abstractmethod
from typing import Optional, Dict, Any

class BaseStrategy(ABC):
    """
    Abstract base class representing an independent strategy.
    """

    @property
    @abstractmethod
    def strategy_name(self) -> str:
        """Name of the strategy."""
        pass

    @property
    @abstractmethod
    def magic_number(self) -> int:
        """Magic Number associated with the strategy."""
        pass

    @abstractmethod
    def run_strategy_step(self, symbol: str, corr_symbol: str) -> None:
        """
        Executes one non-blocking evaluation step for this strategy.
        Should handle setup scanning, entry evaluation, and position management.
        """
        pass
