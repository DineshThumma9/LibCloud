import logging
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional, Union

from app.models import PKGInfo
from app.normalization import (
    LANG_PACKS,
    detect_lang,
    filter_reason,
    is_workspace_pkg,
    lookup_norm,
)
from app.parsers.registry import find_parser
from app.reporting.csv import write_csv_rows

log = logging.getLogger(__name__)


class DependencyParser:

    def __init__(self):
        self.can_records: list[dict] = []
        self._seen_filtered: set[tuple[str, str, str]] = set()
        self.unnormalized_records: list[dict] = []
        self._seen_unnormalized: set[tuple[str, str, str]] = set()
        self._unnorm_counts: Counter = Counter()

    def parser(
        self,
        pkg_content: str,
        pkg_origin: str,
        repo_owner: str = "",
        repo_name: str = "",
        exclude: Optional[set[str]] = None,
    ) -> defaultdict[str, PKGInfo]:
        pkg_dic = defaultdict(PKGInfo)
        fname = Path(pkg_origin).name

        parse_fn = find_parser(fname)
        if not parse_fn:
            return pkg_dic

        manifest_lang = detect_lang(pkg_origin)
        for raw in parse_fn(pkg_content):
            if exclude and raw.strip().lower() in exclude:
                self._record_filtered(
                    raw, raw, pkg_origin, fname, manifest_lang or "", "workspace_member"
                )
                continue
            norm, lang = self.normalize_pkg(
                raw, pkg_origin, repo_owner=repo_owner, repo_name=repo_name
            )
            if norm and lang:
                pkg = pkg_dic[norm]
                pkg.count += 1
                pkg.dep_origin = lang
                pkg.manifest = fname
                pkg.origin_paths.add(pkg_origin)
                pkg.raw_names.add(raw)
        return pkg_dic

    def normalize_pkg(
        self,
        dep_name: str,
        dep_origin: str,
        repo_owner: str = "",
        repo_name: str = "",
    ) -> tuple[Optional[str], Optional[str]]:
        fname = Path(dep_origin).name
        lang = detect_lang(dep_origin)

        if not lang:
            self._record_filtered(
                dep_name, dep_name, dep_origin, fname, "unknown", "unsupported_manifest"
            )
            return None, None

        pack = LANG_PACKS[lang]
        cleaned = pack.clean(dep_name)
        names = pack.match_names(dep_name, cleaned)

        rejection = filter_reason(lang, dep_name, cleaned, names)
        if rejection:
            self._record_filtered(
                dep_name, rejection.name, dep_origin, fname, lang, rejection.reason
            )
            return None, None

        norm_name = lookup_norm(lang, names)
        if not norm_name:
            if is_workspace_pkg(dep_name, cleaned, repo_owner, repo_name):
                self._record_filtered(
                    dep_name, cleaned, dep_origin, fname, lang, "workspace_prefix"
                )
                return None, None
            self._record_unnormalized(dep_name, cleaned, dep_origin, fname, lang)
            return cleaned, lang

        return norm_name, lang

    def _record_filtered(
        self,
        raw_name: str,
        cleaned_name: str,
        dep_origin: str,
        fname: str,
        language: str,
        reason: str,
    ) -> None:
        record_key = (raw_name, cleaned_name, dep_origin)
        if record_key in self._seen_filtered:
            return
        self._seen_filtered.add(record_key)
        self.can_records.append({
            "raw_name": raw_name,
            "cleaned_name": cleaned_name,
            "norm_name": "",
            "dep_origin": fname,
            "origin_path": dep_origin,
            "language": language,
            "reason": reason,
        })

    def _record_unnormalized(
        self,
        raw_name: str,
        cleaned_name: str,
        dep_origin: str,
        fname: str,
        language: str,
    ) -> None:
        self._unnorm_counts[(raw_name, cleaned_name, language, fname, dep_origin)] += 1
        record_key = (raw_name, cleaned_name, dep_origin)
        if record_key in self._seen_unnormalized:
            return
        self._seen_unnormalized.add(record_key)
        self.unnormalized_records.append({
            "raw_name": raw_name,
            "cleaned_name": cleaned_name,
            "dep_origin": fname,
            "origin_path": dep_origin,
            "language": language,
            "reason": "missing_normalization",
        })

    def export_filtered_csv(self, filepath: Union[str, Path] = "filtered_packages.csv") -> Path:
        out_path = write_csv_rows(
            filepath,
            ["raw_name", "cleaned_name", "norm_name", "dep_origin", "language", "reason", "origin_path"],
            self.can_records,
        )
        log.info("✓ Exported %d filtered/noise package records to %s", len(self.can_records), out_path)
        return out_path

    def unnormalized_rows(self) -> list[dict]:
        return [
            {
                "cleaned_name": cln_pkg,
                "raw_name": raw_name,
                "count": count,
                "language": lang,
                "dep_origin": fname,
                "origin_path": dep_origin,
            }
            for (raw_name, cln_pkg, lang, fname, dep_origin), count in self._unnorm_counts.most_common()
        ]

    def export_unnormalized_csv(self, filepath: Union[str, Path] = "unnormalized_packages.csv") -> Path:
        rows = self.unnormalized_rows()
        out_path = write_csv_rows(
            filepath,
            ["cleaned_name", "raw_name", "count", "language", "dep_origin", "origin_path"],
            rows,
        )
        log.info("✓ Exported %d unnormalized package records to %s", len(rows), out_path)
        return out_path
