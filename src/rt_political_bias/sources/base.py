from __future__ import annotations

from abc import ABC, abstractmethod

from rt_political_bias.models import MovieCandidate


class CandidateCollector(ABC):
    @abstractmethod
    def collect(self, limit: int) -> list[MovieCandidate]:
        raise NotImplementedError
