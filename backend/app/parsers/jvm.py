import logging
import re
import xml.etree.ElementTree as ET

log = logging.getLogger(__name__)


def parse_pom_xml_with_urls(content: str) -> tuple[list[str], list[str]]:
    """Parse Maven POM XML once, returning (dependencies, project_and_scm_urls)."""
    raws: list[str] = []
    pom_urls: list[str] = []
    try:
        root = ET.fromstring(content)
        for child in root:
            tag = child.tag.split("}")[-1]
            if tag == "url" and child.text:
                pom_urls.append(child.text.strip())
            elif tag == "scm":
                for scm_child in child:
                    if scm_child.tag.split("}")[-1] == "url" and scm_child.text:
                        pom_urls.append(scm_child.text.strip())
        for dep in root.iter():
            if dep.tag.endswith("dependency"):
                gid, aid = None, None
                for child in dep:
                    if child.tag.endswith("groupId") and child.text:
                        gid = child.text.strip()
                    elif child.tag.endswith("artifactId") and child.text:
                        aid = child.text.strip()
                if gid and aid:
                    raws.append(f"{gid}:{aid}")
    except Exception as e:
        log.debug("Falling back to regex for pom: %s", e)
        for m in re.finditer(
            r'<dependency>\s*<groupId>([^<]+)</groupId>\s*<artifactId>([^<]+)</artifactId>',
            content,
            re.DOTALL,
        ):
            raws.append(f"{m.group(1).strip()}:{m.group(2).strip()}")
    return raws, pom_urls


def parse_pom_xml(content: str) -> list[str]:
    return parse_pom_xml_with_urls(content)[0]


def parse_gradle(content: str) -> list[str]:
    raws: list[str] = []
    for m in re.finditer(
        r'(?:implementation|api|testImplementation|compileOnly|runtimeOnly|annotationProcessor)\s*\(?["\']([^:"\'\s]+):([^:"\'\s]+)(?::[^"\']*)?["\']\)?',
        content,
    ):
        raws.append(f"{m.group(1)}:{m.group(2)}")
    for m in re.finditer(
        r'group:\s*["\']([^"\']+)["\'],\s*name:\s*["\']([^"\']+)["\']',
        content,
    ):
        raws.append(f"{m.group(1)}:{m.group(2)}")
    return raws
