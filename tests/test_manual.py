"""The user manual (manual/): its links, anchors and pictures, and the web pages made from it."""
from html.parser import HTMLParser
import importlib.util
from pathlib import Path
import re

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / "manual"
spec = importlib.util.spec_from_file_location("manual_site_build", ROOT / "tools" / "manual_site" / "build.py")
site = importlib.util.module_from_spec(spec)
spec.loader.exec_module(site)
PAGES = site.read_pages()


def headings(text):
    return {site.slug(re.sub(r"\[(.*?)\]\(.*?\)", r"\1", h)) for h in re.findall(r"(?m)^#+ (.*)$", text)}


@pytest.mark.parametrize("page", PAGES)
def test_links_and_pictures(page):
    for bang, alt, target in re.findall(r"(!?)\[((?:[^\]\[]|\[[^\]]*\])*)\]\(([^)\s]+)\)", PAGES[page]):
        if target.startswith("http"):
            continue
        name, _, anchor = target.partition("#")
        file = ((MANUAL / page).parent / name).resolve() if name else MANUAL / page
        assert file.exists(), target
        if anchor and file.suffix == ".md":
            assert anchor in headings(file.read_text(encoding="utf-8")), target
        if bang:
            assert len(alt) >= 8, f"{target}: say what the picture shows"


def test_every_page_is_in_the_menu():
    listed = {target for target, _ in site.menu_of(PAGES["README.md"]) if target}
    missing = {page for page in PAGES if "/" not in page} - listed
    assert not missing


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.to, self.ids = [], set()
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.ids.add(attrs.get("id"))
        self.to += [attrs[name] for name in ("href", "src") if attrs.get(name)]


def test_the_web_pages(tmp_path):
    pytest.importorskip("markdown")
    assert site.build(tmp_path) == len(PAGES)
    made = {path: Links(path.read_text(encoding="utf-8")) for path in tmp_path.rglob("*.html")}
    for path, links in made.items():
        for target in links.to:
            if target.startswith("http") or target.endswith("../floor-web/"):       # (the builder page, beside the manual)
                continue
            name, _, anchor = target.partition("#")
            file = (path.parent / name).resolve() if name else path
            assert file.exists(), f"{path.name}: {target}"
            if anchor:
                assert anchor in made[file].ids, f"{path.name}: {target}"
