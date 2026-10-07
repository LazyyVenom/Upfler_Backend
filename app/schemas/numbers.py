import math
from typing import Annotated

from pydantic import BeforeValidator, Field

MAX_HABIT_VALUE = 1e9
MAX_TRACKER_VALUE = 1e12


def _mark_non_finite(value):
    if isinstance(value, float) and not math.isfinite(value):
        return "non-finite"
    return value


FiniteFloat = Annotated[float, BeforeValidator(_mark_non_finite)]
HabitAmount = Annotated[FiniteFloat, Field(ge=-MAX_HABIT_VALUE, le=MAX_HABIT_VALUE)]
HabitTarget = Annotated[FiniteFloat, Field(gt=0, le=MAX_HABIT_VALUE)]
TrackerAmount = Annotated[FiniteFloat, Field(ge=-MAX_TRACKER_VALUE, le=MAX_TRACKER_VALUE)]
TrackerPositive = Annotated[FiniteFloat, Field(gt=0, le=MAX_TRACKER_VALUE)]
