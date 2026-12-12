import logging
import re
import tomllib

log = logging.getLogger(__name__)

_DEP_SECTIONS = ("dependencies", "dev-dependencies", "build-dependencies")


def _is_path_dep(value) -> bool:
    """True for a local dependency (`{ path = "..." }`) rather than a registry crate."""
    return isinstance(value, dict) and "path" in value


def _registry_dep_keys(section) -> list[str]:
    if not isinstance(section, dict):
        return []
    return [key for key, value in section.items() if not _is_path_dep(value)]


def _path_dep_keys(section) -> list[str]:
    if not isinstance(section, dict):
        return []
    return [key for key, value in section.items() if _is_path_dep(value)]


def _target_sections(data: dict):
    for target_cfg in data.get("target", {}).values():
        if isinstance(target_cfg, dict):
            yield target_cfg


def parse_cargo_toml(content: str) -> list[str]:
    raws: list[str] = []
    try:
        data = tomllib.loads(content)
        for sec in _DEP_SECTIONS:
            raws.extend(_registry_dep_keys(data.get(sec)))
        raws.extend(_registry_dep_keys(data.get("workspace", {}).get("dependencies")))
        for target_cfg in _target_sections(data):
            for sec in _DEP_SECTIONS:
                raws.extend(_registry_dep_keys(target_cfg.get(sec)))
    except Exception as e:
        log.debug("Falling back to regex for Cargo.toml: %s", e)
        for m in re.finditer(r'^\s*([A-Za-z0-9_-]+)\s*=', content, re.MULTILINE):
            raws.append(m.group(1))
    return raws


def cargo_workspace_names(contents) -> set[str]:
    """Collect local crate names across a repo's Cargo manifests.

    A workspace member declares its own ``[package].name`` and often depends on
    sibling crates via ``{ path = ... }`` or ``foo = { workspace = true }``.
    Those names are internal to the scanned repo, not external packages, so callers
    can exclude them before dependency normalization/resolution.
    """
    names: set[str] = set()
    for content in contents:
        try:
            data = tomllib.loads(content)
        except Exception:
            continue

        package = data.get("package")
        if isinstance(package, dict) and package.get("name"):
            names.add(str(package["name"]).strip().lower())

        for sec in _DEP_SECTIONS:
            names.update(k.strip().lower() for k in _path_dep_keys(data.get(sec)))
        names.update(
            k.strip().lower()
            for k in _path_dep_keys(data.get("workspace", {}).get("dependencies"))
        )
        for target_cfg in _target_sections(data):
            for sec in _DEP_SECTIONS:
                names.update(k.strip().lower() for k in _path_dep_keys(target_cfg.get(sec)))

    return names
