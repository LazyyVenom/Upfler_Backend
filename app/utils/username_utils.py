from pydantic import Field, BeforeValidator
from typing import Annotated

UsernameStr = Annotated[
    str, 
    BeforeValidator(lambda v: v.lower().strip() if isinstance(v, str) else v),
    Field(min_length=3, max_length=25, pattern=r"^[a-z0-9_]+$")
]