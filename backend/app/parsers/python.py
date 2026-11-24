import logging
import re
import tomllib

log = logging.getLogger(__name__)


def _extract_pep508_names(deps: list) -> list[str]:
    raws = []
    for dep in deps:
        if isinstance(dep, str):
            m = re.match(r"^([A-Za-z0-9_.-]+)", dep.strip())
            if m:
                raws.append(m.group(1))
    return raws


def parse_pyproject(content: str) -> list[str]:
    raws: list[str] = []
    try:
        data = tomllib.loads(content)
        # PEP 621 dependencies
        raws.extend(_extract_pep508_names(data.get("project", {}).get("dependencies", [])))

        # PEP 621 optional-dependencies
        for opt_list in data.get("project", {}).get("optional-dependencies", {}).values():
            if isinstance(opt_list, list):
                raws.extend(_extract_pep508_names(opt_list))

        # PEP 735 dependency-groups (uv, flit)
        for grp in data.get("dependency-groups", {}).values():
            if isinstance(grp, list):
                raws.extend(_extract_pep508_names(grp))

        # Poetry tool section
        poetry = data.get("tool", {}).get("poetry", {})
        if isinstance(poetry, dict):
            for sec_name in ("dependencies", "dev-dependencies"):
                for k in poetry.get(sec_name, {}).keys():
                    if k.lower() != "python":
                        raws.append(k)
            for grp in poetry.get("group", {}).values():
                if isinstance(grp, dict):
                    for k in grp.get("dependencies", {}).keys():
                        if k.lower() != "python":
                            raws.append(k)
    except Exception as e:
        log.debug("Falling back to regex for toml: %s", e)
        for m in re.finditer(r'["\']([A-Za-z0-9_.-]+)(?:\[[^\]]*\])?(?:\s*[><=~^!].*?)?["\']', content):
            raws.append(m.group(1))
    return raws


def parse_requirements(content: str) -> list[str]:
    raws: list[str] = []
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith(("#", "--", "-r", "-f", "-i")):
            continue
        if "#egg=" in line:
            raws.append(line.split("#egg=", 1)[1].strip())
            continue
        if line.startswith("-e "):
            line = line[3:].strip()
        line = line.split(" #", 1)[0].split(";", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9_.-]+)", line)
        if m:
            raws.append(m.group(1))
    return raws


def parse_pipfile(content: str) -> list[str]:
    raws: list[str] = []
    try:
        data = tomllib.loads(content)
        for section in ("packages", "dev-packages"):
            sec = data.get(section, {})
            if isinstance(sec, dict):
                for pkg in sec.keys():
                    if isinstance(pkg, str) and pkg.strip():
                        raws.append(pkg.strip())
    except Exception as e:
        log.warning("Failed parsing Pipfile: %s", e)
    return raws
