from typing import Any

from pydantic import BaseModel, ConfigDict


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RegisterIn(RequestBody):
    username: Any
    password: Any
    confirm: Any


class LoginIn(RequestBody):
    username: Any
    password: Any


class MessageIn(RequestBody):
    text: Any


class RuleIn(RequestBody):
    phrase: Any
    category: Any
    action: Any
    is_active: Any = True
