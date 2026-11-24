def parse_go_mod(content: str) -> list[str]:
    raws: list[str] = []
    in_block = False
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        if line.startswith("require ("):
            in_block = True
            continue
        if in_block:
            if line.startswith(")"):
                in_block = False
                continue
            parts = line.split()
            if parts:
                raws.append(parts[0])
        elif line.startswith("require "):
            parts = line[len("require "):].strip().split()
            if parts:
                raws.append(parts[0])
    return raws
