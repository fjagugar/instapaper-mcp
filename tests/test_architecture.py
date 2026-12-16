"""Enforce the dependency rule: the domain and its ports never import the SDK or MCP."""

import ast
from pathlib import Path

import pytest

import instapaper_mcp

PACKAGE_DIR = Path(instapaper_mcp.__file__).parent
FORBIDDEN = {"instapaper", "fastmcp", "mcp"}
# Layers the domain must not depend on either (they depend on it).
FORBIDDEN_INTERNAL = {"instapaper_mcp.adapters", "instapaper_mcp.api", "instapaper_mcp.server"}

PURE_MODULES = sorted(
    path for package in ("domain", "ports") for path in (PACKAGE_DIR / package).rglob("*.py")
)


def imported_modules(path: Path) -> set[str]:
    """Return every absolute module name the file at ``path`` imports."""
    package = ".".join(path.relative_to(PACKAGE_DIR.parent).with_suffix("").parts[:-1])
    return imports_in(path.read_text(), package)


def imports_in(source: str, package: str) -> set[str]:
    """Return every module ``source`` imports, resolving relative imports from ``package``."""
    names: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.rsplit(".", node.level - 1)[0]
                module = f"{base}.{node.module}" if node.module else base
            else:
                module = node.module or ""
            names.add(module)
    return names


def is_forbidden(module: str) -> bool:
    if module.split(".")[0] in FORBIDDEN:
        return True
    return any(module == layer or module.startswith(layer + ".") for layer in FORBIDDEN_INTERNAL)


def test_pure_modules_found() -> None:
    names = {path.stem for path in PURE_MODULES}
    assert {"models", "errors", "validation", "services", "reading_list"} <= names


@pytest.mark.parametrize("path", PURE_MODULES, ids=lambda p: str(p.relative_to(PACKAGE_DIR)))
def test_domain_and_ports_do_not_import_frameworks(path: Path) -> None:
    offending = sorted(module for module in imported_modules(path) if is_forbidden(module))
    assert offending == [], f"{path.relative_to(PACKAGE_DIR)} imports {offending}"


@pytest.mark.parametrize(
    "source",
    [
        "import instapaper",
        "from instapaper import Instapaper",
        "import fastmcp.exceptions",
        "from mcp.types import ToolAnnotations",
        "from ..adapters import instapaper_sdk",
        "from instapaper_mcp.api.tools import create_mcp_server",
        "def f():\n    import fastmcp\n",
    ],
)
def test_checker_detects_forbidden_imports(source: str) -> None:
    """Guard against the checker silently passing everything."""
    modules = imports_in(source, "instapaper_mcp.domain")
    assert any(is_forbidden(module) for module in modules), modules


def test_checker_allows_domain_imports() -> None:
    source = "from instapaper_mcp.domain.errors import DomainError\nfrom . import models\n"
    modules = imports_in(source, "instapaper_mcp.domain")
    assert modules == {"instapaper_mcp.domain.errors", "instapaper_mcp.domain"}
    assert not any(is_forbidden(module) for module in modules)
