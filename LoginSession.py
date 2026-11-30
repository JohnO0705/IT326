from datetime import datetime


class LoginSession:
    def __init__(self, tokenHash: str, userId: int, expiresAt: datetime) -> None:
        self.tokenHash: str = tokenHash
        self.userId: int = userId
        self.expiresAt: datetime = expiresAt

    def isExpired(self, now: datetime) -> bool:
        return self.expiresAt <= now
