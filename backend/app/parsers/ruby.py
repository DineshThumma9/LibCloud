import re


def parse_gemfile(content: str) -> list[str]:
    return [
        m.group(1)
        for m in re.finditer(r'^\s*gem\s+["\']([A-Za-z0-9_-]+)["\']', content, re.MULTILINE)
    ]
