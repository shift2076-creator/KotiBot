"""Errors raised while creating a person's accounts. `messages` and `cleanup_failures` keep the shape the
adapters and join code already rely on, with no web framework behind them."""


class AccountError(Exception):
    def __init__(self, message='', *, code=None):
        super().__init__(message)
        self.message = str(message)
        self.code = code
        self.messages = [self.message]
