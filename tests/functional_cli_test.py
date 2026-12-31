import os
import os.path
import re
from datetime import datetime
from unittest.mock import patch

import pytest

import russell.cli
from russell.content import Post


@pytest.fixture(params=(True, False))
def russell_dir_variation(tmpdir, request):
    if request.param:
        return tmpdir.join("existing")
    return tmpdir.mkdir("newdir")


def test_setup_new_and_existing(russell_dir_variation):
    d = russell_dir_variation
    russell.cli.setup(str(d))
    assert d.join("config.py").check()
    assert d.join("requirements.txt").check()
    assert d.join(".gitignore").check()
    assert d.join("style.sass").check()
    assert d.join("pages").check()
    assert d.join("pages", "test-page.md").check()
    assert d.join("posts", "test-post.md").check()
    assert d.join("templates", "archive.html.jinja").check()
    assert d.join("templates", "index.html.jinja").check()
    assert d.join("templates", "layout.html.jinja").check()
    assert d.join("templates", "page.html.jinja").check()
    assert d.join("templates", "post.html.jinja").check()


@pytest.fixture(scope="module")
def russell_dir(request, tmpdir_factory):
    name = request.node.name
    name = re.sub(r"[\W]", "_", name)
    MAXVAL = 30
    if len(name) > MAXVAL:
        name = name[:MAXVAL]
    tmpdir = tmpdir_factory.mktemp(name, numbered=True)
    russell.cli.setup(str(tmpdir))
    os.chdir(str(tmpdir))
    return tmpdir


def test_new_page(russell_dir):
    russell.cli.new_page("New page")
    assert russell_dir.join("pages", "new-page.md").check()


@pytest.mark.parametrize("draft, directory", [(False, "posts"), (True, "drafts")])
def test_new_post(tmp_path, monkeypatch, draft, directory):
    monkeypatch.chdir(tmp_path)
    now = datetime.fromisoformat("2024-02-29 12:30+05:30")
    with patch("russell.cli.datetime.datetime") as clock:
        clock.now.return_value = now
        russell.cli.new_post("New post", draft=draft)
    post = tmp_path / directory / "2024-02-29-new-post.md"
    assert Post.from_file(post).pubdate == now


def test_publish_updates_date_once(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    draft = tmp_path / "drafts" / "2020-01-02-my-post.md"
    draft.parent.mkdir()
    draft.write_text("# Title\npubdate: 2020-01-02\n\npubdate: in the body\n")
    now = datetime.fromisoformat("2024-03-01 00:15+08:00")
    with patch("russell.cli.datetime.datetime") as clock:
        clock.now.return_value = now
        russell.cli.publish(draft)
    assert not draft.exists()
    post = tmp_path / "posts" / "2024-03-01-my-post.md"
    assert Post.from_file(post).pubdate == now
    assert post.read_text().endswith("\n\npubdate: in the body\n")


@pytest.mark.parametrize(
    "pubdate",
    [
        "2019-12-31 23:30 -0500",
        datetime(2019, 12, 31).astimezone().strftime("%Y-%m-%d %H:%M %Z"),
    ],
)
def test_publish_keeps_pubdate_of_undated_draft(tmp_path, monkeypatch, pubdate):
    monkeypatch.chdir(tmp_path)
    draft = tmp_path / "drafts" / "my-post.md"
    draft.parent.mkdir()
    contents = f"# Title\npubdate: {pubdate}\n\nBody\n"
    draft.write_text(contents)
    russell.cli.publish(draft, update_pubdate=False)
    assert (tmp_path / "posts" / "2019-12-31-my-post.md").read_text() == contents


@pytest.mark.parametrize("name", ["my-post.md", "2020-01-02-my-post.md"])
def test_publish_preserves_existing_post_and_draft(tmp_path, monkeypatch, name):
    monkeypatch.chdir(tmp_path)
    post = tmp_path / "posts" / name
    post.parent.mkdir()
    post.write_text("# Original\n\nBody")
    draft = tmp_path / "drafts" / "my-post.md"
    draft.parent.mkdir()
    draft.write_text("# Draft\n\nBody")
    russell.cli.publish(draft)
    assert list(post.parent.iterdir()) == [post]
    assert post.read_text() == "# Original\n\nBody"
    assert draft.read_text() == "# Draft\n\nBody"


def test_new_post_skips_undated_post(russell_dir):
    russell_dir.join("posts", "new-post.md").write("# Original\n\nBody")
    russell.cli.new_post("New post")
    assert not russell_dir.join("posts").listdir("*-new-post.md")
    assert russell_dir.join("posts", "new-post.md").check()
