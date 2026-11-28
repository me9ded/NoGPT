"""Exceptions raised by the comparison engine for invalid input."""


class EngineError(ValueError):
    """Base class for input problems the caller should report to the user."""


class EmptyInputError(EngineError):
    pass


class InputTooLargeError(EngineError):
    pass


class UnsupportedLanguageError(EngineError):
    pass
