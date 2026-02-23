from pydantic import Field, BeforeValidator
from typing import Annotated
import random

whitespace = {'0', '1', '2', '3', '4', '5', '6', '7', '8', '9', 'a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'q', 'r', 's', 't', 'u', 'v', 'w', 'x', 'y', 'z', '_'}

whitespace_list = list(whitespace)

UsernameStr = Annotated[
    str, 
    BeforeValidator(lambda v: v.lower().strip() if isinstance(v, str) else v),
    Field(min_length=3, max_length=25, pattern=r"^[a-z0-9_]+$")
]

def generate_username(first_name: str, last_name: str):
    underscore_or_not = "_" if random.randint(0,1) else ""
    unsanitized = f"{first_name}{underscore_or_not}{last_name}{random.randint(1,9999)}".lower()
    final_op = []
    for ch in unsanitized:
        if ch in whitespace:
            final_op.append(ch)
    
    return "".join(final_op)


def random_username():
    length = random.randint(8, 12)
    allowed_chars = whitespace_list
    return ''.join(random.choice(allowed_chars) for _ in range(length))

def username_exists():
    pass