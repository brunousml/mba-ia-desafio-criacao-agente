"""Static delivery contract tests for Wave 5 (C-03 .env.example and C-09 README)."""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
README_PATH = PROJECT_ROOT / "README.md"
ENV_EXAMPLE_PATH = PROJECT_ROOT / ".env.example"

REQUIRED_README_SECTIONS = ("Arquitetura", "Garantias", "Como rodar")
REQUIRED_ENV_VARS = frozenset(
    {
        "LLM_PROVIDER",
        "GOOGLE_API_KEY",
        "GEMINI_MODEL",
        "OLLAMA_MODEL",
        "OLLAMA_API_BASE",
        "CONDOMINIUM_DB",
        "SESSIONS_DB",
        "AURORA_HOST",
        "AURORA_LOCALE",
        "AURORA_API_PORT",
        "AURORA_ADK_WEB_PORT",
    }
)
SYMBOL_REF_PATTERN = re.compile(r"`([A-Za-z0-9_./-]+\.py):([A-Za-z_][A-Za-z0-9_.]*)`")


def _extract_section(markdown: str, heading: str) -> str:
    pattern = re.compile(
        rf"^##\s+{re.escape(heading)}\s*$\n(.*?)(?=^##\s+|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(markdown)
    assert match is not None, f"README.md is missing required section '## {heading}'."
    return match.group(1)


def _symbol_exists_in_ast(tree: ast.Module, symbol: str) -> bool:
    parts = symbol.split(".")
    if len(parts) == 1:
        target = parts[0]
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name == target:
                    return True
            elif isinstance(node, ast.Assign):
                for assign_target in node.targets:
                    if isinstance(assign_target, ast.Name) and assign_target.id == target:
                        return True
            elif (
                isinstance(node, ast.AnnAssign)
                and isinstance(node.target, ast.Name)
                and node.target.id == target
            ):
                return True
        return False

    if len(parts) == 2:
        class_name, member_name = parts
        for node in tree.body:
            if isinstance(node, ast.ClassDef) and node.name == class_name:
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        if child.name == member_name:
                            return True
                    elif isinstance(child, ast.Assign):
                        for assign_target in child.targets:
                            if (
                                isinstance(assign_target, ast.Name)
                                and assign_target.id == member_name
                            ):
                                return True
                    elif (
                        isinstance(child, ast.AnnAssign)
                        and isinstance(child.target, ast.Name)
                        and child.target.id == member_name
                    ):
                        return True
        return False

    return False


@pytest.mark.static
def test_c09_readme_sections_and_guarantee_symbols_exist() -> None:
    """C-09: README has required sections and every file:symbol cited in Garantias exists."""
    content = README_PATH.read_text(encoding="utf-8")
    for section in REQUIRED_README_SECTIONS:
        _extract_section(content, section)

    guarantees_body = _extract_section(content, "Garantias")
    refs = SYMBOL_REF_PATTERN.findall(guarantees_body)
    assert len(refs) >= 5, f"Expected at least 5 file:symbol references in Garantias, found {refs}"

    for rel_path, symbol in refs:
        file_path = PROJECT_ROOT / rel_path
        assert file_path.is_file(), f"README Garantias references missing file: {rel_path}"
        tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
        assert _symbol_exists_in_ast(tree, symbol), (
            f"README Garantias references missing symbol '{symbol}' in {rel_path}"
        )


@pytest.mark.static
def test_c03_env_example_has_all_names_without_values() -> None:
    """C-03: .env.example lists all expected environment variable names with empty values."""
    lines = ENV_EXAMPLE_PATH.read_text(encoding="utf-8").splitlines()
    found_vars: set[str] = set()
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        assert "=" in line, f"Invalid line in .env.example (missing '='): {raw_line!r}"
        name, value = line.split("=", 1)
        assert name.strip(), f"Empty variable name in .env.example: {raw_line!r}"
        assert value.strip() == "", f".env.example must not contain values, found {name}={value!r}"
        found_vars.add(name.strip())

    missing = REQUIRED_ENV_VARS - found_vars
    assert not missing, f".env.example is missing required variable names: {sorted(missing)}"
