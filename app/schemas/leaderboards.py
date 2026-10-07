from enum import StrEnum

from pydantic import BaseModel


class LeaderboardCategory(StrEnum):
    XP = "XP"
    STREAKS = "STREAKS"
    TASKS = "TASKS"
    LEARNINGS = "LEARNINGS"


class LeaderboardPeriod(StrEnum):
    WEEK = "WEEK"
    MONTH = "MONTH"
    ALL = "ALL"


class LeaderboardScope(StrEnum):
    GLOBAL = "GLOBAL"
    FOLLOWING = "FOLLOWING"


class LeaderboardRow(BaseModel):
    rank: int
    username: str
    name: str
    avatar_url: str | None = None
    level: int
    score: int


class LeaderboardMe(BaseModel):
    rank: int
    score: int


class LeaderboardOut(BaseModel):
    items: list[LeaderboardRow]
    total: int
    me: LeaderboardMe | None = None
