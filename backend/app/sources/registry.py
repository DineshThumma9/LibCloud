import logging
from typing import Optional
from urllib.parse import quote
from app.config import settings
from app.constants import PACKAGE_REGISTRY
from app.models import PKG_MODELS, ProjectLinks
from app.sources.base import BaseStrategy

log = logging.getLogger(__name__)


class RegistryStrategy(BaseStrategy):
    async def get_links(
        self,
        pkg_name: str,
        dep_origin: str,
        visited: Optional[set[str]] = None,
        max_depth: int = 2,
    ) -> Optional[ProjectLinks]:
        if visited is None:
            visited = set()

        clean_pkg = pkg_name.lower().strip()
        if not clean_pkg or clean_pkg in visited or max_depth < 0:
            return None

        visited.add(clean_pkg)

        reg_template = PACKAGE_REGISTRY.get(dep_origin)
        Model = PKG_MODELS.get(dep_origin)
        if not reg_template or not Model:
            return None

        # Format URL for registry
        if dep_origin in ("java", "kotlin") and ":" in pkg_name:
            g, a = pkg_name.split(":", 1)
            q = f'g:"{g}" AND a:"{a}"'
            url = f"https://search.maven.org/solrsearch/select?q={quote(q)}&rows=1&wt=json"
        else:
            url = reg_template.format(pkg=quote(pkg_name))

        headers = None
        if dep_origin == "rust" or "crates.io" in url:
            contact = settings.crates_contact_email or "dineshthumma15@gmail.com"
            repo_url = settings.app_repo_url or "https://github.com/DineshThumma9/LibCloud"
            headers = {
                "User-Agent": f"LibCloud-IconResolver/1.0 (contact: {contact}; {repo_url})",
                "Accept": "application/json",
            }

        data_json = await self._fetch_json(url, headers=headers)
        if not data_json:
            return None

        try:
            model_instance = Model.model_validate(data_json)

            # For Maven (Java/Kotlin): fetch POM dependencies and links if available
            if dep_origin in ("java", "kotlin"):
                docs = data_json.get("response", {}).get("docs", [])
                if docs and isinstance(docs, list):
                    first = docs[0]
                    g = first.get("g")
                    a = first.get("a")
                    v = first.get("latestVersion")
                    if g and a and v:
                        pom_url = f"https://repo1.maven.org/maven2/{g.replace('.', '/')}/{a}/{v}/{a}-{v}.pom"
                        try:
                            resp = await self.client.get(pom_url, follow_redirects=True)
                            if resp.status_code == 200:
                                from app.parsers.jvm import parse_pom_xml
                                model_instance.dependencies = parse_pom_xml(resp.text)
                                try:
                                    import xml.etree.ElementTree as ET
                                    root = ET.fromstring(resp.text)
                                    pom_urls = []
                                    for child in root:
                                        tag = child.tag.split("}")[-1]
                                        if tag == "url" and child.text:
                                            pom_urls.append(child.text.strip())
                                        elif tag == "scm":
                                            for scm_child in child:
                                                if scm_child.tag.split("}")[-1] == "url" and scm_child.text:
                                                    pom_urls.append(scm_child.text.strip())
                                    if pom_urls:
                                        model_instance.pom_urls = pom_urls
                                except Exception:
                                    pass
                        except Exception as e:
                            log.debug("Failed fetching Maven POM for %r: %s", pkg_name, e)

            # For Rust (Crates.io): fetch dependencies if versions available and not yet loaded
            if dep_origin == "rust" and not model_instance.dependencies:
                versions = data_json.get("versions", [])
                crate_id = data_json.get("crate", {}).get("id")
                if versions and crate_id:
                    v_num = versions[0].get("num")
                    dep_url = f"https://crates.io/api/v1/crates/{crate_id}/{v_num}/dependencies"
                    try:
                        dep_json = await self._fetch_json(dep_url, headers=headers)
                        if dep_json and "dependencies" in dep_json:
                            model_instance.dependencies = dep_json["dependencies"]
                    except Exception as e:
                        log.debug("Failed fetching Crates.io dependencies for %r: %s", pkg_name, e)

            # Dynamic Target SDK Introspection Hook
            if hasattr(model_instance, "extract_target_sdk") and max_depth > 0:
                target_sdk = model_instance.extract_target_sdk(pkg_name)
                if (
                    target_sdk
                    and target_sdk.lower().strip() != clean_pkg
                    and target_sdk.lower().strip() not in visited
                ):
                    log.info("🔍 Wrapper detected: %r wraps %r. Resolving target SDK...", pkg_name, target_sdk)
                    target_links = await self.get_links(
                        target_sdk,
                        dep_origin,
                        visited=visited,
                        max_depth=max_depth - 1,
                    )
                    if target_links and (target_links.github_owner or target_links.custom_domain):
                        target_links.target_sdk = target_sdk
                        return target_links

            return model_instance.extract_links()
        except Exception as e:
            log.debug("Failed parsing registry links for %r: %s", pkg_name, e)
            return None
