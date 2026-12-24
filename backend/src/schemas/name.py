from typing import Annotated
from pydantic import AfterValidator


def _strip_not_blank(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("ne peut pas être vide")
    return value


Name = Annotated[str, AfterValidator(_strip_not_blank)]
