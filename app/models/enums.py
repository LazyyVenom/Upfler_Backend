import enum


class PublishingType(enum.Enum):
    PRIVATE = "PRIVATE"
    PUBLIC = "PUBLIC"
    FRIENDS = "FRIENDS"


class TargetType(enum.Enum):
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"
    DAILY = "DAILY"
