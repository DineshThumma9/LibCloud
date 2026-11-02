import logging
from typing import Optional
from app.config import settings
from app.constants import PACKAGE_REGISTRY
from app.models import PKG_MODELS, ProjectLinks
from app.sources.base import BaseStrategy

log = logging.getLogger(__name__)


class RegistryStrategy(BaseStrategy):
    async def get_links(self, pkg_name: str, dep_origin: str) -> Optional[ProjectLinks]:
        reg_template = PACKAGE_REGISTRY.get(dep_origin)
        Model = PKG_MODELS.get(dep_origin)
        if not reg_template or not Model:
            return None

        url = reg_template.format(pkg=pkg_name)
        headers = None
        if dep_origin == "rust" or "crates.io" in url:
            contact = settings.crates_contact_email or "dineshthumma15@gmail.com"
            repo_url = settings.app_repo_url or "https://github.com/DineshThumma9/LibCloud"
            headers = {
                "User-Agent": f"LibCloud-IconResolver/1.0 (contact: {contact}; {repo_url})",
                "Accept": "application/json",
            }
        data_json = await self._fetch_json(url, headers=headers)
        if data_json:
            try:
                return Model.model_validate(data_json).extract_links()
            except Exception as e:
                log.debug("Failed parsing registry links for %r: %s", pkg_name, e)
        return None
