"""The error that the user can repair."""


class SourceError(Exception):
    """A source did not answer. The text is the reason that its tool gives."""


class UserError(Exception):
    """A problem for the user. `key` is the name of its message in the language files."""

    def __init__(self, key: str, **values: object) -> None:
        super().__init__(key, values)
        self.key = key
        self.values = values
