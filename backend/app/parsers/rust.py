import logging
import re
import tomllib

log = logging.getLogger(__name__)


def parse_cargo_toml(content: str) -> list[str]:
    raws: list[str] = []
    try:
        data = tomllib.loads(content)
        sections = ("dependencies", "dev-dependencies", "build-dependencies")
        for sec in sections:
            d = data.get(sec, {})
            if isinstance(d, dict):
                raws.extend(d.keys())
        ws_deps = data.get("workspace", {}).get("dependencies", {})
        if isinstance(ws_deps, dict):
            raws.extend(ws_deps.keys())
        for target_cfg in data.get("target", {}).values():
            if isinstance(target_cfg, dict):
                for sec in sections:
                    d = target_cfg.get(sec, {})
                    if isinstance(d, dict):
                        raws.extend(d.keys())
    except Exception as e:
        log.debug("Falling back to regex for Cargo.toml: %s", e)
        for m in re.finditer(r'^\s*([A-Za-z0-9_-]+)\s*=', content, re.MULTILINE):
            raws.append(m.group(1))
    return raws
