from datetime import datetime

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
