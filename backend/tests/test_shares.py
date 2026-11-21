import pytest
from pydantic import ValidationError
from app.routes.shares import CreateShareRequest


def test_create_share_valid_payload():
    req = CreateShareRequest(
        username="octocat",
        svg_data="<svg></svg>",
        png_base64="data:image/png;base64,AAA",
        title="My Cloud",
    )
    assert req.username == "octocat"
    assert req.svg_data == "<svg></svg>"


def test_create_share_svg_data_too_large():
    too_large_svg = "x" * 2_000_001
    with pytest.raises(ValidationError) as exc_info:
        CreateShareRequest(svg_data=too_large_svg)
    errors = exc_info.value.errors()
    assert any("svg_data" in err["loc"] for err in errors)


def test_create_share_png_base64_too_large():
    too_large_png = "x" * 5_000_001
    with pytest.raises(ValidationError) as exc_info:
        CreateShareRequest(svg_data="<svg></svg>", png_base64=too_large_png)
    errors = exc_info.value.errors()
    assert any("png_base64" in err["loc"] for err in errors)
