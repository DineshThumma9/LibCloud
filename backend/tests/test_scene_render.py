from app.export.scene_render import render_scene


def _scene() -> dict:
    return {
        "canvas": {"width": 1400, "height": 900},
        "seed": "octocat",
        "nodes": [
            {
                "slug": "react",
                "name": "React",
                "count": 12,
                "x": 0.42,
                "y": 0.55,
                "r": 0.031,
                "chip": "auto",
                "letter": "R",
                "icon": "data:image/svg+xml;base64,PHN2Zy8+",
                "icon_light": "",
                "icon_dark": "",
            },
            {
                "slug": "python",
                "name": "Python",
                "count": 8,
                "x": 0.62,
                "y": 0.35,
                "r": 0.028,
                "chip": "dark",
                "letter": "P",
                "icon": "",
                "icon_light": "",
                "icon_dark": "",
            },
            {
                "slug": "go",
                "name": "Go",
                "count": 2,
                "x": 0.30,
                "y": 0.70,
                "r": 0.022,
                "chip": "transparent",
                "letter": "G",
                "icon": "",
                "icon_light": "",
                "icon_dark": "",
            },
        ],
    }


def test_all_themes_sizes_and_sorts_render():
    scene = _scene()
    for theme in ("paper", "ink", "graph", "techy", "space"):
        for size in ("web", "readme", "social"):
            for sort in ("most-used", "least-used", "balanced"):
                svg = render_scene(scene, theme, size, sort, 100)
                assert svg.startswith("<svg")
                assert svg.endswith("</svg>")
                assert "React" in svg
                assert "logo-shadow" not in svg
                assert "feDropShadow" not in svg


def test_theme_changes_the_output():
    scene = _scene()
    paper = render_scene(scene, "paper", "readme", "most-used", 100)
    ink = render_scene(scene, "ink", "readme", "most-used", 100)
    assert paper != ink
    assert "#f7f3ea" in paper
    assert "#0c0d0f" in ink


def test_star_decoration_is_deterministic():
    scene = _scene()
    first = render_scene(scene, "space", "readme", "most-used", 100)
    second = render_scene(scene, "space", "readme", "most-used", 100)
    assert first == second


def test_max_logos_filters_nodes():
    scene = _scene()
    assert render_scene(scene, "graph", "readme", "most-used", 1).count('class="logo-item"') == 1


def test_graph_theme_draws_edges():
    scene = _scene()
    assert render_scene(scene, "graph", "readme", "most-used", 100).count("<path") >= 1


def test_output_size_follows_size_preset():
    scene = _scene()
    svg = render_scene(scene, "paper", "readme", "most-used", 100)
    assert 'width="920"' in svg
    assert 'height="540"' in svg
    assert 'viewBox="0 0 920 540"' in svg


def test_chip_shape_is_independent_of_theme():
    scene = _scene()
    circle = render_scene(scene, "paper", "readme", "most-used", 100, "circle")
    square = render_scene(scene, "paper", "readme", "most-used", 100, "square")
    hexagon = render_scene(scene, "paper", "readme", "most-used", 100, "hexagon")
    cookie = render_scene(scene, "paper", "readme", "most-used", 100, "cookie")
    assert square.count("<rect") > circle.count("<rect")
    assert hexagon.count("<polygon") > circle.count("<polygon")
    assert cookie.count("<path") > circle.count("<path")
    assert circle.count("<circle") > square.count("<circle")
