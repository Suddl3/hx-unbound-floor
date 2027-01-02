"""The user manual (manual/*.md) as web pages with a side menu and a search that needs no server.

  python tools/manual_site/build.py OUT_FOLDER        (needs the package "markdown", see requirements-dev.txt)

The pages workflow runs it for the project website. The same pages read on GitHub as they are, so nothing here may need a
special mark in them: the menu comes from the "Contents" list of manual/README.md."""
from __future__ import annotations

import html
import json
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parents[1] / "manual"
ON_GITHUB = "https://github.com/Suddl3/hx-unbound-floor/blob/main/"


def slug(heading, separator="-"):
    """The anchor GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")


def web_name(page):
    """README.md -> index.html, nam.md -> nam.html, also in a subfolder."""
    return re.sub(r"README\.md$", "index.html", page).replace(".md", ".html")


def read_pages(manual=MANUAL):
    return {path.relative_to(manual).as_posix(): path.read_text(encoding="utf-8") for path in sorted(manual.rglob("*.md"))}


def title_of(text):
    return re.search(r"(?m)^# (.*)$", text)[1]


def menu_of(contents):
    """[(page or None for a group's name, words)] from the Contents list."""
    menu = [("README.md", "Contents")]
    for line in contents.split("## Contents", 1)[1].split("\n## ")[0].split("\n"):
        if group := re.match(r"\*\*(.*)\*\*$", line):
            menu.append((None, group[1]))
        elif entry := re.match(r"\d+\. \[(.*?)\]\((.*?)\)", line):
            menu.append((entry[2], entry[1]))
    return menu


def search_index(pages):
    """One entry for each section: u = address, h = heading, p = page title, b = its words."""
    index = []
    for page, text in pages.items():
        shown = re.sub(r"(?s)<!--.*?-->", "", text)
        for section in re.split(r"(?m)^(?=#{1,3} )", shown):
            heading = re.match(r"(#+) (.*)", section)
            if heading:
                anchor = "" if heading[1] == "#" else "#" + slug(heading[2])
                index.append({"u": web_name(page) + anchor, "h": heading[2], "p": title_of(text),
                              "b": re.sub(r"[*`|>#\[\]]|\(.*?\)", " ", section)})
    return index


def body_of(text):
    """The page's HTML, its links pointing at web pages (or at GitHub, for files outside the manual)."""
    import markdown
    text = re.sub(r"(?m)^(\s*)- \[ \] ", "\\1- \u2610 ", text)       # (a tick box)
    text = re.sub(r"(?m)^( {3})(?=\S)", "    ", text)               # (GitHub nests a list at 3 spaces, this package at 4)
    body = markdown.markdown(text, extensions=["tables", "toc", "sane_lists"], extension_configs={"toc": {"slugify": slug}})

    def link(match):
        target = match[1]
        if target.startswith(("http", "#")):
            return match[0]
        if outside := re.match(r"(?:\.\./)+((?:helix-floor|docs|floor-web)/.*)", target):
            return f'href="{ON_GITHUB}{outside[1]}"'
        name, mark, anchor = target.partition("#")
        return f'href="{web_name(name)}{mark}{anchor}"'
    return re.sub(r'href="([^"]*)"', link, body)


def page_html(page, text, menu):
    up = "../" * page.count("/")
    links = []
    for target, words in menu:
        here = " aria-current=page" if target == page else ""
        links.append(f"<b>{words}</b>" if target is None else f'<a href="{up}{web_name(target)}"{here}>{words}</a>')
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title_of(text))}</title>
<link rel="stylesheet" href="{up}style.css">
<div class="g">
<nav>
<a href="{up}../floor-web/">Build the firmware</a>
<input type="search" id="q" placeholder="Search the manual" aria-label="Search the manual">
<div id="r" aria-live="polite"></div>
<details open><summary>Menu</summary>{"".join(links)}</details>
</nav>
<main>{body_of(text)}</main>
</div>
<script>const ROOT="{up}"</script>
<script src="{up}search.js"></script>
<script src="{up}search-box.js"></script>
</html>
"""


def build(out, manual=MANUAL):
    """Write the site to the folder out (new, or empty). Returns the number of pages."""
    out = Path(out)
    shutil.copytree(manual, out, ignore=shutil.ignore_patterns("*.md"), dirs_exist_ok=True)
    for name in ("style.css", "search-box.js"):
        shutil.copy(HERE / name, out / name)
    pages = read_pages(manual)
    menu = menu_of(pages["README.md"])
    (out / "search.js").write_text("const IDX=" + json.dumps(search_index(pages), ensure_ascii=False), encoding="utf-8")
    for page, text in pages.items():
        target = out / web_name(page)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(page_html(page, text, menu), encoding="utf-8")
    return len(pages)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    print(build(sys.argv[1]), "pages")
