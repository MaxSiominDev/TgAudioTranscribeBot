class BotError(Exception):
    """Base class for expected bot errors."""


class ConfigError(BotError):
    pass


class TelegramError(BotError):
    pass


class TelegramApiError(TelegramError):
    def __init__(self, description: str, error_code: int | None = None) -> None:
        self.description = description
        self.error_code = error_code
        message = description if error_code is None else f"{description} (code {error_code})"
        super().__init__(message)


class TelegramTransportError(TelegramError):
    pass


class TranscribeError(BotError):
    pass
