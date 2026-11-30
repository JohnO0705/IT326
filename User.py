"""TaskBuddy account data. Password hashes never belong in API responses."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from ITask import utc_now


@dataclass
class User:
    userId: int
    username: str
    email: strfrom datetime import datetime

from ITask import utc_now


class User:
    def __init__(self, username: str, email: str, passwordHash: str,
                 securityQuestion: str | None = None,
                 securityAnswerHash: str | None = None) -> None:
        self.id: int | None = None
        self.changeUsername(username)
        self.changeEmail(email)
        self.passwordHash: str = passwordHash
        self.createdAt: datetime = utc_now()
        self.securityQuestion: str | None = securityQuestion
        self.securityAnswerHash: str | None = securityAnswerHash

    def changeUsername(self, name: str) -> None:
        self.username: str = name.strip()
        self._usernameKey: str = self.username.casefold()

    def changeEmail(self, email: str) -> None:
        self.email: str = email.strip().lower()

    def changePasswordHash(self, password_hash: str) -> None:
        self.passwordHash = password_hash

    def setRecoveryQuestion(self, question: str, answer_hash: str) -> None:
        self.securityQuestion = question.strip()
        self.securityAnswerHash = answer_hash

    passwordHash: str = field(repr=False)
    createdAt: datetime = field(default_factory=utc_now)

    @classmethod
    def createAccount(cls, username: str, email: str, password_hash: str) -> "User":
        return cls(0, username.strip(), email.strip().lower(), password_hash)

    def login(self, password: str, verify: Callable[[str, str], bool]) -> bool:
        return verify(password, self.passwordHash)

    def editAccount(self, username: str, email: str) -> None:
        self.username = username.strip()
        self.email = email.strip().lower()

    def public_details(self) -> dict:
        return {
            "user_id": self.userId,
            "username": self.username,
            "email": self.email,
            "created_at": self.createdAt,
        }
