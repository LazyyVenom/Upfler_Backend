from dataclasses import dataclass

from app.models.rewards import RewardSource


@dataclass(frozen=True)
class RewardBundle:
    xp: int = 0
    treats: int = 0
    pet_xp: int = 0
    chest_tier: str | None = None


REWARD_RULES: dict[RewardSource, RewardBundle] = {
    RewardSource.TASK_COMPLETE: RewardBundle(xp=30, treats=1, pet_xp=15),
    RewardSource.HABIT_COMPLETE: RewardBundle(xp=50, treats=2, pet_xp=25),
    RewardSource.STREAK_DAY: RewardBundle(xp=20),
    RewardSource.LEARNING_CREATE: RewardBundle(xp=40, pet_xp=5),
    RewardSource.FOCUS_SESSION: RewardBundle(xp=20, treats=2, pet_xp=25),
}

DAILY_XP_CAPS: dict[RewardSource, int] = {
    RewardSource.TASK_COMPLETE: 300,
    RewardSource.HABIT_COMPLETE: 500,
    RewardSource.LEARNING_CREATE: 200,
    RewardSource.FOCUS_SESSION: 200,
}


def level_up_chest_tier(level: int) -> str:
    if level >= 20:
        return "GOLD"
    if level >= 10:
        return "IRON"
    return "WOODEN"
