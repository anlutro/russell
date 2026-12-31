import argparse
import datetime
import functools
import http.server
import importlib.machinery
import importlib.util
import os
import os.path
import re
import shutil
import subprocess
import webbrowser
from pathlib import Path

import dateutil.tz
import slugify

import russell.content


def load_config_py(path=None):
    if path is None:
        path = os.getcwd() + "/config.py"
    loader = importlib.machinery.SourceFileLoader("russell_config", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def setup(dest):
    module_root = os.path.dirname(os.path.dirname(__file__))
    example_dir = os.path.join(module_root, "example")

    if os.path.exists(dest):

        def iter_copy(src_dir, dest_dir):
            for item in os.listdir(src_dir):
                src_path = os.path.join(src_dir, item)
                dest_path = os.path.join(dest_dir, item)
                if os.path.exists(dest_path):
                    continue
                if os.path.isdir(src_path):
                    shutil.copytree(src_path, dest_path)
                else:
                    shutil.copy(
                        os.path.join(example_dir, item), os.path.join(dest, item)
                    )

        iter_copy(example_dir, dest)
    else:
        shutil.copytree(example_dir, dest)
        subprocess.check_call(["python3", "-m", "venv", os.path.join(dest, ".venv")])
        subprocess.check_call(
            [
                os.path.join(dest, ".venv", "bin", "python"),
                "-m",
                "pip",
                "install",
                "-r",
                os.path.join(dest, "requirements.txt"),
            ]
        )


def new_page(title):
    path = os.path.join("pages", slugify.slugify(title) + ".md")
    if os.path.exists(path):
        print(path, "already exists!")
        return
    with open(path, "w+") as page_file:
        page_file.write("# %s\n\nPage body here" % title)
    print("Created new page in", path)


def _post_path(directory, filename, pubdate):
    directory.mkdir(parents=True, exist_ok=True)
    # A different date on disk still generates the same post URL.
    for path in directory.iterdir():
        if russell.content.strip_post_date(path.name) == filename:
            print(path, "already exists!")
            return None
    return directory / f"{pubdate.date()}-{filename}"


def new_post(title, draft=False, tags=None, subtitle=None):
    now = datetime.datetime.now(dateutil.tz.tzlocal())
    directory = Path("drafts" if draft else "posts")
    path = _post_path(directory, slugify.slugify(title) + ".md", now)
    if path is None:
        return
    data = {"pubdate": now.isoformat(" ", timespec="minutes")}
    if tags:
        data["tags"] = ", ".join(tags)
    if subtitle:
        data["subtitle"] = subtitle
    data_lines = "\n".join("%s: %s" % (tag, value) for tag, value in data.items())
    with path.open("x") as post_file:
        post_file.write("# %s\n%s\n\nPost body here\n" % (title, data_lines))
    print("Created new post in", path)


def publish(draft_file, update_pubdate=True):
    old_path = Path(os.path.abspath(draft_file))
    relative = old_path.relative_to(Path.cwd() / "drafts")
    if update_pubdate:
        pubdate = datetime.datetime.now(dateutil.tz.tzlocal())
    else:
        pubdate = russell.content.Post.from_file(old_path).pubdate

    filename = russell.content.strip_post_date(old_path.name)
    new_path = _post_path(Path("posts") / relative.parent, filename, pubdate)
    if new_path is None:
        return
    print("Moving", old_path, "to", new_path)
    with old_path.open() as old_fh, new_path.open("x") as new_fh:
        in_header = True
        for line in old_fh:
            if line == "\n":
                in_header = False
            if in_header and update_pubdate and line.startswith("pubdate:"):
                new_pubdate = pubdate.isoformat(" ", timespec="minutes")
                print("Changing pubdate to", new_pubdate)
                line = "pubdate: " + new_pubdate + "\n"
            new_fh.write(line)
    old_path.unlink()


def generate():
    russell_config = load_config_py()
    russell_config.generate()


class CustomHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    hash_pattern = re.compile(r"[0-9a-f]{8,12,16,24,32,48,64}")

    def translate_path(self, path):
        path = super().translate_path(path)
        try_paths = []

        directory, filename = path.rsplit("/", maxsplit=1)
        if "." in filename:
            file_parts = filename.split(".")
            if (
                len(file_parts) > 2
                and len(file_parts[1]) % 8 == 0
                and re.match(r"[0-9a-f]", file_parts[1])
            ):
                del file_parts[1]
                unbusted_path = "/".join([directory, ".".join(file_parts)])
                try_paths.append(unbusted_path)
        else:
            try_paths.extend([path + ".html", path + "/index.html"])

        for try_path in try_paths:
            if os.path.exists(try_path):
                return try_path
        return path


def serve(dist_dir, open_browser=False):
    try:
        httpd = http.server.HTTPServer(
            ("127.0.0.1", 8000),
            functools.partial(CustomHTTPRequestHandler, directory=dist_dir),
        )
        sa = httpd.socket.getsockname()
        if open_browser:
            browser = webbrowser.get("chromium --kiosk --app=%s")
            browser.open("http://%s:%s" % sa)
        print("Serving HTTP on http://%s:%s/ ..." % sa)
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


def get_parser():
    parser = argparse.ArgumentParser("russell")
    parser.add_argument("-v", "--verbose", action="store_true")
    parser.add_argument("-r", "--root-path", default=os.getcwd())

    cmd_subparsers = parser.add_subparsers(dest="command")

    setup_parser = cmd_subparsers.add_parser("setup")
    setup_parser.add_argument("dir")

    new_parser = cmd_subparsers.add_parser("new")
    new_subparsers = new_parser.add_subparsers(dest="new_type")

    new_page_parser = new_subparsers.add_parser("page")
    new_page_parser.add_argument("title")

    new_post_parser = new_subparsers.add_parser("post")
    new_post_parser.add_argument("title")
    new_post_parser.add_argument("-s", "--subtitle", type=str)
    new_post_parser.add_argument("-d", "--draft", action="store_true", default=False)
    new_post_parser.add_argument("-t", "--tags", type=str, nargs="*")

    publish_parser = cmd_subparsers.add_parser("publish")
    publish_parser.add_argument("draft_file")
    publish_parser.add_argument(
        "--no-update-pubdate", action="store_false", dest="update_pubdate", default=True
    )

    generate_parser = cmd_subparsers.add_parser("generate")
    generate_parser.add_argument("--root-url")

    serve_parser = cmd_subparsers.add_parser("serve")
    serve_parser.add_argument(
        "-d", "--dist-dir", default=os.path.join(os.getcwd(), "dist")
    )
    serve_parser.add_argument(
        "-o", "-b", "--open-browser", action="store_true", default=False
    )

    return parser


# this global variable is ugly, but with the way we're loading config.py we
# need it. we could invert the dependency so that we import and call a
# specific function in config.py instead of just executing the module, but
# that would be a full redesign
_args = None


def get_args():
    global _args
    return _args


def main(args=None):
    parser = get_parser()
    args = parser.parse_args()
    global _args
    _args = args

    if not args.command:
        return parser.print_help()

    if args.command == "setup":
        return setup(args.dir)
    if args.command == "new":
        if args.new_type == "page":
            return new_page(args.title)
        if args.new_type == "post":
            return new_post(
                args.title,
                draft=args.draft,
                tags=args.tags,
                subtitle=args.subtitle,
            )
    if args.command == "publish":
        return publish(args.draft_file, update_pubdate=args.update_pubdate)
    if args.command == "generate":
        return generate()
    if args.command == "serve":
        return serve(os.path.join(os.getcwd(), "dist"), open_browser=args.open_browser)


if __name__ == "__main__":
    main()
