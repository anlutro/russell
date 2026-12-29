import os
import os.path
import re
import pytest
import russell.cli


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


def test_new_post(russell_dir):
    russell.cli.new_post("New post")
    assert russell_dir.join("posts", "new-post.md").check()


@pytest.fixture
def russell_dir_with_posts(tmpdir, monkeypatch):
    def write(path, title, *meta):
        lines = ["# " + title, *meta, "", "Post body here"]
        tmpdir.join(path).write("\n".join(lines), ensure=True)

    write(
        "posts/old.md", "Old post", "pubdate: 2020-05-01 12:00 +0000", "tags: Foo, Bar"
    )
    write("posts/2021/new.md", "New post", "pubdate: 2021-05-01 12:00 +0000")
    # no pubdate, so this gets the date of the file
    write("posts/undated.md", "Undated post", "tags: baz")
    write("drafts/draft.md", "Draft post", "pubdate: 2022-05-01 12:00 +0000")
    monkeypatch.chdir(tmpdir)


def get_listed_files(capsys):
    header, *lines = capsys.readouterr().out.splitlines()
    assert header.split() == ["DATE", "TITLE", "TAGS", "FILE"]
    return [os.path.basename(line.split()[-1]) for line in lines]


def test_list_posts(russell_dir_with_posts, capsys):
    russell.cli.list_posts()
    assert get_listed_files(capsys) == ["undated.md", "new.md", "old.md"]


def test_list_posts_output(russell_dir_with_posts, capsys):
    russell.cli.list_posts(search="old")
    assert capsys.readouterr().out.splitlines() == [
        "DATE        TITLE     TAGS      FILE",
        "2020-05-01  Old post  Foo, Bar  " + os.path.join("posts", "old.md"),
    ]


def test_list_posts_filters(russell_dir_with_posts, capsys):
    russell.cli.list_posts(search="NEW")
    assert get_listed_files(capsys) == ["new.md"]
    russell.cli.list_posts(tags=["foo"])
    assert get_listed_files(capsys) == ["old.md"]
    russell.cli.list_posts(tags=["foo", "baz"])
    assert get_listed_files(capsys) == ["undated.md", "old.md"]
    russell.cli.list_posts(drafts=True)
    assert get_listed_files(capsys) == ["draft.md"]


def test_list_posts_without_matches(russell_dir_with_posts, capsys):
    russell.cli.list_posts(search="nothing")
    assert capsys.readouterr().out == "No posts found\n"
