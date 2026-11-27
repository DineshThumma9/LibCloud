import pytest

from app.normalization import LANG_PACKS
from app.parsers import DependencyParser, parse_pipfile, parse_workflow


class TestPipfileParser:
    def test_parse_pipfile_ignores_metadata(self):
        content = """
[[source]]
url = "https://pypi.org/simple"
verify_ssl = true
name = "pypi"

[packages]
requests = "*"
fastapi = ">=0.100.0"

[dev-packages]
pytest = ">=7.0"

[requires]
python_version = "3.11"
"""
        deps = parse_pipfile(content)
        assert "requests" in deps
        assert "fastapi" in deps
        assert "pytest" in deps
        assert "python_version" not in deps


class TestWorkflowParser:
    def test_parse_workflow_actions(self):
        content = """
name: CI
on: [push]
jobs:
  build:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: docker/setup-buildx-action@v2
      - uses: appleboy/ssh-action@v0.1.10
"""
        raws = parse_workflow(content)
        assert "actions/checkout@v4" in raws
        assert "docker/setup-buildx-action@v2" in raws
        assert "appleboy/ssh-action@v0.1.10" in raws

        parser = DependencyParser()
        pkg_dic = parser.parser(content, ".github/workflows/ci.yml")
        assert "GitHub Actions" in pkg_dic
        assert pkg_dic["GitHub Actions"].count == 2
        assert "Docker" in pkg_dic
        assert pkg_dic["Docker"].count == 1

    def test_parse_workflow_skips_local_actions(self):
        content = """
steps:
  - uses: ./.github/workflows/reusable.yml
  - uses: ./.github/actions/setup
  - uses: actions/checkout@v4
"""
        raws = parse_workflow(content)
        assert raws == ["actions/checkout@v4"]


class TestRequirementsParsing:
    @pytest.mark.parametrize(
        "fname",
        ["requirements.txt", "requirements-dev.txt", "requirements-tco.txt"],
    )
    def test_requirements_variants_use_python_parser(self, fname):
        parser = DependencyParser()
        pkg_dic = parser.parser("requests==2.32.3\nfastapi>=0.100.0\n", fname)

        assert pkg_dic["Requests"].count == 1
        assert pkg_dic["FastAPI"].count == 1
        assert pkg_dic["Requests"].dep_origin == "py"


@pytest.mark.parametrize("raw,expected_subset", [
    # 2-part path: second segment + full path, no duplicate
    ("gopkg.in/yaml.v3", ["yaml.v3", "gopkg.in/yaml.v3"]),
    # 3-part path: third segment, second segment, first three joined, full path
    ("github.com/stretchr/testify", ["testify", "stretchr", "github.com/stretchr/testify"]),
    # version suffix stripped
    ("github.com/gin-gonic/gin/v2", ["gin", "gin-gonic", "github.com/gin-gonic/gin"]),
])
def test_match_names_go(raw, expected_subset):
    pack = LANG_PACKS["go"]
    names = pack.match_names(raw, pack.clean(raw))
    for expected in expected_subset:
        assert expected in names, f"{expected!r} not in {names} for {raw!r}"
    # no duplicates
    assert len(names) == len(set(names))


@pytest.mark.anyio
async def test_maven_pom_xml_is_parsed_once_for_deps_and_urls(monkeypatch):
    import xml.etree.ElementTree as ET
    import httpx
    from app.imaging import ImageProcessor
    from app.sources.registry import RegistryStrategy

    pom_xml = """<project xmlns="http://maven.apache.org/POM/4.0.0">
      <url>https://example.org/proj</url>
      <scm><url>https://github.com/example/proj</url></scm>
      <dependencies>
        <dependency>
          <groupId>org.springframework.boot</groupId>
          <artifactId>spring-boot-starter</artifactId>
        </dependency>
      </dependencies>
    </project>"""

    calls = []
    orig_fromstring = ET.fromstring

    def counting_fromstring(text, *args, **kwargs):
        calls.append(text)
        return orig_fromstring(text, *args, **kwargs)

    monkeypatch.setattr("app.parsers.jvm.ET.fromstring", counting_fromstring)

    class DummyClient:
        async def get(self, url, headers=None, follow_redirects=True):
            if "search.maven.org" in str(url):
                return httpx.Response(
                    200,
                    json={"response": {"docs": [{"g": "com.example", "a": "proj", "latestVersion": "1.0.0"}]}},
                )
            return httpx.Response(200, text=pom_xml)

    strategy = RegistryStrategy(DummyClient(), ImageProcessor())
    links = await strategy.get_links("com.example:proj", "java")

    assert len(calls) == 1
    assert links is not None
    assert links.github_owner == "example"
    assert links.github_repo == "proj"
    assert links.custom_domain == "example.org"
