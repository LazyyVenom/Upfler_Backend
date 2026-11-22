from dataclasses import replace

from app.models.rewards import RewardSource
from app.services.reward_rules import RewardBundle

SHIBA_BOND_BONUS = 1


def _scaled_xp(bundle: RewardBundle, percent: int) -> RewardBundle:
    return replace(bundle, xp=bundle.xp * percent // 100)


def apply_perk(species_id: str | None, source: RewardSource, bundle: RewardBundle) -> RewardBundle:
    if species_id == "fox" and source == RewardSource.TASK_COMPLETE:
        return _scaled_xp(bundle, 115)
    if species_id == "kitty" and source == RewardSource.HABIT_COMPLETE:
        return replace(bundle, treats=bundle.treats + 1)
    if species_id == "tabby" and source == RewardSource.FOCUS_SESSION:
        return replace(bundle, treats=bundle.treats + 1)
    if species_id == "owl" and source == RewardSource.LEARNING_CREATE:
        return replace(_scaled_xp(bundle, 125), pet_xp=bundle.pet_xp * 2)
    if species_id == "dragon" and source in (
        RewardSource.TASK_COMPLETE,
        RewardSource.HABIT_COMPLETE,
        RewardSource.FOCUS_SESSION,
    ):
        return _scaled_xp(bundle, 110)
    return bundle


def bond_bonus(species_id: str) -> int:
    return SHIBA_BOND_BONUS if species_id == "shiba" else 0
