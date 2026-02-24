from pydantic import BaseModel


class HabitTemplateResponse(BaseModel):
    pass


class HabitLogPostRequest(BaseModel):
    pass


class HabitLogGetRequest(BaseModel):
    pass


class HabitLogPatchRequest(BaseModel):
    pass


class HabitTemplatePostRequest(BaseModel):
    pass


class HabitProgress(BaseModel):
    template_id: str
    name: str
    value: int
    streak: int
    target_value: int
    unit_abbervation: str
    min_value: int = 0