from typing import Any, List, Optional

from pydantic import BaseModel, Field

MAX_CONTENT = 2000
MAX_TITLE = 120


class ThreadCreate(BaseModel):
    channel: str = Field(default="assistant", pattern="^(assistant|doctor)$")
    title: Optional[str] = Field(default=None, max_length=MAX_TITLE)


class ThreadRename(BaseModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE)


class MessageCreate(BaseModel):
    role: str = Field(default="user", pattern="^(user|assistant)$")
    content: str = Field(min_length=1, max_length=MAX_CONTENT)
    lang: Optional[str] = Field(default=None, max_length=2)
    payload: Optional[Any] = None


class MessageOut(BaseModel):
    id: int
    role: str
    content: str
    lang: Optional[str] = None
    payload: Optional[Any] = None
    created_at: Optional[str] = None


class ThreadOut(BaseModel):
    id: int
    channel: str
    title: str
    message_count: int = 0
    created_at: Optional[str] = None
    updated_at: Optional[str] = None


class ThreadList(BaseModel):
    threads: List[ThreadOut]
    next_cursor: Optional[int] = None


class MessageList(BaseModel):
    messages: List[MessageOut]
    next_cursor: Optional[int] = None
