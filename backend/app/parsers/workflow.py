import re


def parse_workflow(content: str) -> list[str]:
    return [
        m.group(1)
        for m in re.finditer(r'uses:\s*["\']?([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:@[^\s"\']+)?)', content)
        if not m.group(1).startswith(".")
    ]
