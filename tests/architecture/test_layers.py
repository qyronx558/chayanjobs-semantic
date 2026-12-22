"""Keeps the layers apart: api uses services, services use modules, modules use neither."""

import ast
from pathlib import Path

import pytest

import chayan_semantic

PACKAGE = Path(chayan_semantic.__file__).parent
OWN = "chayan_semantic"
STORAGE_LIBRARIES = {"psycopg", "httpx", "huggingface_hub", "onnxruntime", "tokenizers"}
WEB_LIBRARIES = {"fastapi", "starlette", "uvicorn"}
FORBIDDEN = {
    "api": {f"{OWN}.modules", f"{OWN}.cli"} | STORAGE_LIBRARIES,
    "services": {f"{OWN}.api", f"{OWN}.cli"} | WEB_LIBRARIES,
    "modules": {f"{OWN}.api", f"{OWN}.services", f"{OWN}.cli", f"{OWN}.config", "pathlib", "pydantic"}
    | STORAGE_LIBRARIES
    | WEB_LIBRARIES,
}


def imported_names(file: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names |= {alias.name for alias in node.names}
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0, f"{file.name} uses a relative import"
            names |= {f"{node.module}.{alias.name}" for alias in node.names}
    return names


@pytest.mark.parametrize("layer", FORBIDDEN)
def test_a_layer_only_imports_what_it_may_use(layer: str) -> None:
    files = list((PACKAGE / layer).rglob("*.py"))
    violations = [
        f"{file.name} imports {name}"
        for file in files
        for name in imported_names(file)
        if any(name == banned or name.startswith(f"{banned}.") for banned in FORBIDDEN[layer])
    ]
    assert files
    assert violations == []
