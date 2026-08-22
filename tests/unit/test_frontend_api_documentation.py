import re
from pathlib import Path

from app.main import app

_START = "<!-- OPENAPI_OPERATIONS_START -->"
_END = "<!-- OPENAPI_OPERATIONS_END -->"
_METHODS = {"get", "post", "put", "patch", "delete"}


def test_frontend_route_inventory_matches_generated_openapi() -> None:
    document_path = Path(__file__).parents[2] / "docs/api/frontend-integration.md"
    document = document_path.read_text(encoding="utf-8")
    inventory = document.split(_START, maxsplit=1)[1].split(_END, maxsplit=1)[0]
    documented = {
        (match.group("method").lower(), match.group("path"))
        for match in re.finditer(
            r"^(?P<method>GET|POST|PUT|PATCH|DELETE)\s+(?P<path>/api/v1/\S+)$",
            inventory,
            flags=re.MULTILINE,
        )
    }
    openapi = app.openapi()
    registered = {
        (method, path)
        for path, path_item in openapi["paths"].items()
        for method in path_item
        if method in _METHODS
    }

    assert documented == registered
