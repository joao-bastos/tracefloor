"""The model port: the only thing the rest of the app knows about a language model (AD-001).

Each provider gets one adapter in this folder. No provider SDK is imported anywhere else.
"""

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class ToolSpec:
    """A tool offered to the model. `parameters` is the JSON Schema of its arguments."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class UserMessage:
    text: str


@dataclass(frozen=True)
class ModelTurn:
    """One answer of the model."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    # The provider's own copy of this answer. Some providers refuse the next call unless they get
    # it back untouched. Only the adapter that made it looks inside.
    raw: Any = None


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    name: str
    content: dict[str, Any]


@dataclass(frozen=True)
class ToolResults:
    results: list[ToolResult]


type Message = UserMessage | ModelTurn | ToolResults


class LLMError(Exception):
    """The provider gave no usable answer."""


class LLMRateLimited(LLMError):
    pass


class LLMTimeout(LLMError):
    pass


class LLMClient(Protocol):
    model: str

    def complete(
        self, system: str, messages: list[Message], tools: list[ToolSpec], timeout: float
    ) -> ModelTurn:
        """Send the whole conversation and return the next answer, or raise LLMError.

        It gives up after `timeout` seconds and never retries by itself.
        """
        ...
