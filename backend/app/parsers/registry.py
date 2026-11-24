from typing import Callable, Optional

from app.normalization import is_requirements_file
from app.parsers.go import parse_go_mod
from app.parsers.javascript import parse_package_json
from app.parsers.jvm import parse_gradle, parse_pom_xml
from app.parsers.python import parse_pipfile, parse_pyproject, parse_requirements
from app.parsers.ruby import parse_gemfile
from app.parsers.rust import parse_cargo_toml
from app.parsers.workflow import parse_workflow

FILE_PARSERS: dict[str, Callable[[str], list[str]]] = {
    "pyproject.toml": parse_pyproject,
    "package.json": parse_package_json,
    "requirements.txt": parse_requirements,
    "Pipfile": parse_pipfile,
    "pom.xml": parse_pom_xml,
    "build.gradle": parse_gradle,
    "build.gradle.kts": parse_gradle,
    "go.mod": parse_go_mod,
    "Cargo.toml": parse_cargo_toml,
    "Gemfile": parse_gemfile,
    "workflow": parse_workflow,
}


def find_parser(fname: str) -> Optional[Callable[[str], list[str]]]:
    parse_fn = FILE_PARSERS.get(fname)
    if not parse_fn and is_requirements_file(fname):
        return parse_requirements
    if not parse_fn and ("workflow" in fname.lower() or fname.endswith((".yml", ".yaml"))):
        return FILE_PARSERS.get("workflow")
    return parse_fn
