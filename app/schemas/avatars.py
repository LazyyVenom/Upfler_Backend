import re
import xml.etree.ElementTree as ET
from typing import Annotated, Any
from urllib.parse import unquote

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

SVG_NAMESPACE = "http://www.w3.org/2000/svg"
SVG_DATA_PREFIXES = ("data:image/svg+xml;utf8,", "data:image/svg+xml,")
SVG_DATA_MAX_LENGTH = 65536
ALLOWED_SVG_ELEMENTS = frozenset(
    {
        "svg",
        "g",
        "rect",
        "path",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "defs",
        "linearGradient",
        "radialGradient",
        "stop",
        "clipPath",
        "title",
        "desc",
    }
)
_UNSAFE_VALUE = re.compile(
    r"javascript:|expression\s*\(|@import|url\s*\(\s*['\"]?\s*[^#\s'\"]", re.I
)


def decode_svg_data(value: str) -> str | None:
    for prefix in SVG_DATA_PREFIXES:
        if value.startswith(prefix):
            return unquote(value[len(prefix) :])
    return None


def _local_name(name: str) -> tuple[str | None, str]:
    if name.startswith("{"):
        namespace, local = name[1:].split("}", 1)
        return namespace, local
    return None, name


def is_safe_svg(markup: str) -> bool:
    if "<!" in markup.replace("<![CDATA[", "") or "<?" in markup:
        return False
    try:
        root = ET.fromstring(markup)
    except ET.ParseError:
        return False
    if _local_name(root.tag) not in ((None, "svg"), (SVG_NAMESPACE, "svg")):
        return False
    for element in root.iter():
        if not isinstance(element.tag, str):
            return False
        namespace, local = _local_name(element.tag)
        if namespace not in (None, SVG_NAMESPACE) or local not in ALLOWED_SVG_ELEMENTS:
            return False
        for name, attr_value in element.attrib.items():
            attr_namespace, attr_local = _local_name(name)
            lowered = attr_local.lower()
            if attr_namespace is not None or lowered.startswith("on") or lowered == "href":
                return False
            if _UNSAFE_VALUE.search(attr_value):
                return False
    return True


def _validate_svg_data(value: str) -> str:
    markup = decode_svg_data(value)
    if markup is None or not is_safe_svg(markup):
        raise ValueError("svg_data must be a data URI holding a plain SVG image")
    return value


LoadoutKey = Annotated[str, StringConstraints(min_length=1, max_length=32)]
LoadoutValue = Annotated[str, StringConstraints(max_length=64)]


class AvatarAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str
    slot: str
    name: str
    tier: str
    required_value: int = 0
    color_channel: str | None = None
    is_unlocked: bool = True


class AvatarManifestResponse(BaseModel):
    items_by_slot: dict[str, list[AvatarAssetResponse]]


class AvatarSaveRequest(BaseModel):
    loadout: dict[LoadoutKey, LoadoutValue | None] = Field(..., max_length=32)
    svg_data: Annotated[
        str, Field(max_length=SVG_DATA_MAX_LENGTH), AfterValidator(_validate_svg_data)
    ]


class UserAvatarResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    loadout: dict[str, Any]
    svg_data: str
    version: int
