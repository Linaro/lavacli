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

import pytest
import requests

from lavacli import docs

# mkdocs.yml holds tags that no safe loader knows about: they have to be
# ignored, not to make the whole file unreadable.
MKDOCS = """
site_name: LAVA Documentation
docs_dir: content/
markdown_extensions:
- pymdownx.superfences:
    custom_fences:
    - name: mermaid
      format: !!python/name:pymdownx.superfences.fence_code_format

nav:
- Home: index.md
- User guide:
  - First steps: user/first-steps.md
  - Basic tutorials:
    - Job definition: user/basic-tutorials/job-definition.md
- Changelog: https://example.com/changelog
"""

PAGE = """# Job definition

Let's look at this example:

```yaml
--8<-- "jobs/qemu.yaml"
```

Read [the job](../technical-references/job.md) reference, its
[priority](../technical-references/job.md#priority), the
[index](../index.md), an [image](../assets/logo.png), a
[site](https://example.com/README.md) and an [anchor](#example).

--8<--
refs.txt
--8<--
"""

PAGE_MD = """# Job definition

Let's look at this example:

```yaml
device_type: qemu
job_name: simple qemu job
```

Read [the job](user/technical-references/job) reference, its
[priority](user/technical-references/job#priority), the
[index](user/index), an [image](../assets/logo.png), a
[site](https://example.com/README.md) and an [anchor](#example).

[bandit]: https://bandit.readthedocs.io/
*[DUT]: Device Under Test
"""

FILES = {
    "doc/mkdocs.yml": MKDOCS,
    "doc/content/user/basic-tutorials/job-definition.md": PAGE,
    "doc/content/index.md": "# Welcome\n",
    "doc/content/_snippets/jobs/qemu.yaml": "device_type: qemu\njob_name: simple qemu job\n",
    # An include of includes: that is how the documentation pulls its links.
    "doc/content/_snippets/refs.txt": "--8<--\nlinks.txt\nabbr.txt\n--8<--\n",
    "doc/content/_snippets/links.txt": "[bandit]: https://bandit.readthedocs.io/\n",
    "doc/content/_snippets/abbr.txt": "*[DUT]: Device Under Test\n",
}


@pytest.fixture(autouse=True)
def caches(monkeypatch):
    monkeypatch.setattr(docs, "_refs", {})
    monkeypatch.setattr(docs, "_pages_cache", {})
    monkeypatch.setattr(docs, "_source_cache", {})
    monkeypatch.setattr(docs, "_snippet_cache", {})


def http_error(status_code):
    response = requests.Response()
    response.status_code = status_code
    return requests.HTTPError(response=response)


@pytest.fixture
def gitlab(monkeypatch):
    """Serve FILES, recording every (path, ref) that was asked for."""
    calls = []

    def get(path, ref):
        calls.append((path, ref))
        # Only 'master' and the '2026.07' tag exist.
        if ref not in ("master", "2026.07"):
            raise http_error(404)
        if path not in FILES:
            raise http_error(404)
        return FILES[path]

    monkeypatch.setattr(docs, "_get", get)
    return calls


def test_pages(gitlab):
    assert docs.pages() == {  # nosec
        "index": "Home",
        "user/first-steps": "First steps",
        "user/basic-tutorials/job-definition": "Job definition",
    }
    assert gitlab == [("doc/mkdocs.yml", "master")]  # nosec

    # The configuration is downloaded once per process.
    assert docs.pages() == docs.pages()  # nosec
    assert len(gitlab) == 1  # nosec


def test_pages_without_nav(monkeypatch, gitlab):
    monkeypatch.setitem(docs._pages_cache, "unused", {})
    monkeypatch.setattr(docs, "_get", lambda path, ref: "site_name: LAVA\n")
    with pytest.raises(ValueError, match="Empty documentation index"):
        docs.pages()


def test_fetch(gitlab):
    # The snippets are inlined, the nested ones too.
    assert docs.fetch("user/basic-tutorials/job-definition") == PAGE_MD  # nosec

    # The '.md' suffix and the leading '/' are accepted too, and the page is
    # downloaded only once.
    before = len(gitlab)
    assert docs.fetch("/user/basic-tutorials/job-definition.md") == PAGE_MD  # nosec
    assert len(gitlab) == before  # nosec


def test_fetch_root(gitlab):
    assert docs.fetch("/") == "# Welcome\n"  # nosec
    assert ("doc/content/index.md", "master") in gitlab  # nosec


def test_fetch_unknown_page(gitlab):
    with pytest.raises(ValueError, match="no such documentation page: 'nope'"):
        docs.fetch("nope")


@pytest.mark.parametrize("page", ["../../../etc/passwd", "a/../../b", "..", "a/../b"])
def test_fetch_outside_the_documentation(gitlab, page):
    with pytest.raises(ValueError, match="invalid page name"):
        docs.fetch(page)


def test_fetch_server_error(monkeypatch, gitlab):
    def get(path, ref):
        raise http_error(500)

    monkeypatch.setattr(docs, "_get", get)
    with pytest.raises(requests.HTTPError):
        docs.fetch("index")


def test_fetch_keeps_an_unknown_snippet(monkeypatch, gitlab):
    monkeypatch.setitem(FILES, "doc/content/index.md", '--8<-- "gone.yaml"\n')
    try:
        assert docs.fetch("index") == '--8<-- "gone.yaml"\n'  # nosec
    finally:
        FILES["doc/content/index.md"] = "# Welcome\n"


def test_released_version(gitlab):
    assert len(docs.pages("2026.07")) == 3  # nosec
    docs.fetch("index", "2026.07")
    # Everything is read at the tag of the release the instance runs.
    assert {ref for _, ref in gitlab} == {"2026.07"}  # nosec


def test_unreleased_version_falls_back_to_master(gitlab):
    assert len(docs.pages("9999.01")) == 3  # nosec
    assert gitlab == [  # nosec
        ("doc/mkdocs.yml", "9999.01"),
        ("doc/mkdocs.yml", "master"),
    ]

    # The fallback is remembered: the missing tag is not asked for again.
    docs.fetch("index", "9999.01")
    assert gitlab[-1] == ("doc/content/index.md", "master")  # nosec


@pytest.mark.parametrize(
    "version,ref",
    [
        ("2026.09", "2026.09"),
        ("2026.11", "2026.11"),
        ("2022.01.1", "2022.01.1"),
        # Development builds run commits made after their tag.
        ("2026.09.dev0130", "master"),
        ("2026.09-dirty", "master"),
        (None, "master"),
        ((2026, 9), "master"),
    ],
)
def test_ref_for_version(version, ref):
    assert docs.ref_for_version(version) == ref  # nosec


def test_fetch_accepts_a_link_target(gitlab):
    """A rewritten link, pasted as it is, has to be fetchable."""
    assert docs.fetch("index#welcome") == "# Welcome\n"  # nosec
    assert ("doc/content/index.md", "master") in gitlab  # nosec


def test_links_out_of_the_documentation_are_kept(monkeypatch, gitlab):
    # 'index' sits at the root: '../' escapes the documentation.
    monkeypatch.setitem(FILES, "doc/content/index.md", "[x](../setup.md)\n")
    try:
        assert docs.fetch("index") == "[x](../setup.md)\n"  # nosec
    finally:
        FILES["doc/content/index.md"] = "# Welcome\n"
