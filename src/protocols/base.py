from abc import ABC, abstractmethod
from dataclasses import dataclass
import z3


@dataclass(frozen=True)
class Transition:
    name: str
    params: list[tuple[str, z3.SortRef]]
    formula: z3.ExprRef


class Protocol(ABC):
    name: str
    sorts: dict[str, z3.SortRef]
    relations: dict[str, tuple[list[str], z3.FuncDeclRef, z3.FuncDeclRef]]

    def axioms(self) -> list[z3.ExprRef]:
        return []

    @abstractmethod
    def init(self) -> z3.ExprRef: ...

    @abstractmethod
    def transitions(self) -> list[Transition]: ...

    @abstractmethod
    def safety(self) -> str: ...

    @abstractmethod
    def ground_truth_invariants(self) -> list[str]: ...

    @abstractmethod
    def description_for_llm(self) -> str: ...
