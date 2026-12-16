# vim: set ts=4

# Copyright 2026 Rémi Duraffort
# This file is part of lavacli.
#
# lavacli is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# lavacli is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with lavacli.  If not, see <http://www.gnu.org/licenses/>

"""Access the official LAVA documentation.

The documentation is published on https://lava.readthedocs.io but built from
the markdown sources of the lava repository: they are read straight from
GitLab, so no markup has to be stripped. The list of pages comes from the
navigation of the mkdocs configuration.
"""

import posixpath
import re
import threading
from urllib.parse import quote

import requests
from ruamel.yaml import YAML

PROJECT = "lava/lava"
API_URL = "https://gitlab.com/api/v4/projects"
DEFAULT_REF = "master"
TIMEOUT = (10, 10)

CONFIG = "doc/mkdocs.yml"
CONTENT = "doc/content"
SNIPPETS = "doc/content/_snippets"

# mkdocs includes another file with '--8<-- "name"', or with a block listing
# one file per line between two '--8<--' markers.
SNIPPET = re.compile(r'^([ \t]*)--8<--[ \t]*"([^"]+)"[ \t]*$', re.MULTILINE)
SNIPPET_BLOCK = re.compile(
    r"^([ \t]*)--8<--[ \t]*\n(.*?)^[ \t]*--8<--[ \t]*$", re.MULTILINE | re.DOTALL
)
# A LAVA release version, also the name of its git tag: '2026.09' or a bugfix
# release like '2022.01.1'.
RELEASE = re.compile(r"^20\d{2}\.\d{2}(\.\d+)?$")

# includes max depth (to be safe)
MAX_DEPTH = 5

# The target of a markdown link pointing at another page, with its optional
# anchor. Only '.md' targets match, so images, reference definitions and the
# content of the code blocks are left alone.
LINK = re.compile(r"\]\(([^)\s]+\.md(?:#[^)\s]*)?)\)")

# mkdocs.yml holds '!!python/name:' tags that no safe loader knows about.
# Only the navigation is needed: ignore the rest instead of failing.
_yaml = YAML(typ="safe")
_yaml.constructor.add_multi_constructor("", lambda loader, suffix, node: None)
_yaml_lock = threading.Lock()

# The documentation changes per release, not per minute: cache for the
# lifetime of the process.
_refs: dict[str, str] = {}
_pages_cache: dict[str, dict[str, str]] = {}
_source_cache: dict[tuple[str, str], str] = {}
_snippet_cache: dict[tuple[str, str], str] = {}


def _get(path, ref):
    """Return one file of the lava repository, at the given ref."""
    url = (
        f"{API_URL}/{quote(PROJECT, safe='')}"
        f"/repository/files/{quote(path, safe='')}/raw"
    )
    response = requests.get(url, params={"ref": ref}, timeout=TIMEOUT)
    response.raise_for_status()
    return response.text


def _is_missing(exc):
    return exc.response is not None and exc.response.status_code == 404


def _check(page):
    """Return a page name usable as a path, or fail."""
    # The links of a page carry the anchor of the section they point at.
    page = page.partition("#")[0]
    page = page.strip("/").removesuffix(".html").removesuffix(".md")
    # 'page' comes from the caller: keep it inside the documentation.
    if ".." in page.split("/"):
        raise ValueError(f"invalid page name '{page}': expected e.g. 'admin/basics'")
    return page if page else "index"


def _snippets(text, ref, depth=0):
    """Replace the mkdocs includes of 'text' by the files they point at."""
    if depth >= MAX_DEPTH:
        return text

    def include(name, indent):
        name = name.strip()
        if not name or ".." in name.split("/"):
            return indent + name
        key = (ref, name)
        if key not in _snippet_cache:
            try:
                _snippet_cache[key] = _get(f"{SNIPPETS}/{name}", ref)
            except requests.HTTPError as exc:
                if not _is_missing(exc):
                    raise
                # Leave the include alone rather than dropping content.
                return f'{indent}--8<-- "{name}"'
        body = _snippets(_snippet_cache[key], ref, depth + 1)
        return "\n".join(indent + line for line in body.rstrip("\n").split("\n"))

    def one(match):
        return include(match.group(2), match.group(1))

    def block(match):
        indent = match.group(1)
        return "\n".join(
            include(name, indent) for name in match.group(2).split("\n") if name.strip()
        )

    return SNIPPET.sub(one, SNIPPET_BLOCK.sub(block, text))


def _links(text, page):
    """Rewrite the links of a page into the page names fetch() expects.

    mkdocs links pages by relative path, e.g. '../../foo/bar.md' from
    'a/b/page.md', which is 'foo/bar' here.
    """
    base = posixpath.dirname(page)

    def rewrite(match):
        target = match.group(1)
        path, sep, anchor = target.partition("#")
        # Another website that happens to serve a '.md' file.
        if "://" in path or path.startswith("/"):
            return match.group(0)
        name = posixpath.normpath(posixpath.join(base, path)).removesuffix(".md")
        # A link out of the documentation is left as it is.
        if name.startswith(".."):
            return match.group(0)
        return f"]({name}{sep}{anchor})"

    return LINK.sub(rewrite, text)


def pages(ref=DEFAULT_REF):
    """Return every documentation page as {page name: title}."""
    resolved = _refs.get(ref, ref)
    if resolved in _pages_cache:
        return dict(_pages_cache[resolved])

    try:
        config = _get(CONFIG, resolved)
    except requests.HTTPError as exc:
        if resolved == DEFAULT_REF or not _is_missing(exc):
            raise
        # An unreleased version has no tag: fall back to the branch.
        resolved = DEFAULT_REF
        config = _get(CONFIG, resolved)
    _refs[ref] = resolved

    found = {}

    def walk(node):
        if isinstance(node, dict):
            entries = list(node.items())
        elif isinstance(node, list):
            entries = [(None, item) for item in node]
        else:
            return
        for title, value in entries:
            # A nav entry is either 'title: page.md' or a nested section.
            if isinstance(value, str):
                if value.endswith(".md"):
                    name = value.removesuffix(".md")
                    found[name] = title if title else name
            else:
                walk(value)

    with _yaml_lock:
        data = _yaml.load(config)
    walk((data or {}).get("nav"))
    if not found:
        raise ValueError("Empty documentation index")
    _pages_cache[resolved] = found
    return dict(found)


def fetch(page, ref=DEFAULT_REF):
    """Return the markdown of one documentation page.

    'page' is a name as returned by pages(), e.g. 'admin/first-steps'.
    """
    page = _check(page)
    if ref not in _refs:
        # Resolves the ref, falling back to the branch for an unknown tag.
        pages(ref)
    resolved = _refs[ref]

    if (resolved, page) not in _source_cache:
        try:
            text = _get(f"{CONTENT}/{page}.md", resolved)
        except requests.HTTPError as exc:
            if not _is_missing(exc):
                raise
            raise ValueError(f"no such documentation page: '{page}'") from exc
        # The snippets are inlined first: their links are page links too.
        _source_cache[(resolved, page)] = _links(_snippets(text, resolved), page)
    return _source_cache[(resolved, page)]


def ref_for_version(version):
    """Return the git ref of a LAVA version string.

    A release is its own tag: '2026.09' -> '2026.09', '2022.01.1' ->
    '2022.01.1'. A development build ('2026.09.dev0130') runs commits made
    after its tag, so it gets the development branch, like anything unknown.
    """
    if isinstance(version, str) and RELEASE.match(version):
        return version
    return DEFAULT_REF
