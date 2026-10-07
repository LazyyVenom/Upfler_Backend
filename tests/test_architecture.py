import pathlib

APP = pathlib.Path(__file__).resolve().parent.parent / "app"


def sources(package: str) -> list[pathlib.Path]:
    return [
        path
        for path in (APP / package).rglob("*.py")
        if "__pycache__" not in path.parts
    ]


def offenders(package: str, needles: tuple[str, ...]) -> list[str]:
    found = []
    for path in sources(package):
        text = path.read_text()
        if any(needle in text for needle in needles):
            found.append(str(path.relative_to(APP)))
    return found


def test_utils_stay_pure():
    assert not offenders(
        "utils", ("sqlalchemy", "from app.models", "from fastapi", "from app.services")
    )


def test_routes_do_not_query_models_directly():
    assert not offenders("routes", ("db.query(",))


def test_services_do_not_import_routes():
    assert not offenders("services", ("from app.routes",))


def test_models_are_a_leaf_layer():
    assert not offenders("models", ("from app.services", "from app.routes", "from app.schemas"))


def test_no_legacy_utils_modules_remain():
    remaining = {path.name for path in sources("utils")}
    assert remaining == {"__init__.py", "dates.py", "username.py"}
