"""Render linked Wasm example guides inside the book's output directory."""

import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import sys
from urllib.parse import quote, unquote, urlsplit, urlunsplit

MARKDOWN_LINK = re.compile(
    r"(?P<prefix>\]\(<?|^[ \t]{0,3}\[[^\]\n]+\]:[ \t]*<?)(?P<url>[^\s()<>]+)",
    re.MULTILINE,
)


def chapters(items):
    for item in items:
        if "Chapter" in item:
            chapter = item["Chapter"]
            yield chapter
            yield from chapters(chapter["sub_items"])


def include_examples(book, source_root, examples_root):
    guides = list(chapters(book["items"]))
    guide_paths = {
        (source_root / chapter["source_path"]).resolve(): PurePosixPath(chapter["path"])
        for chapter in guides
    }
    pending = {}

    def rewrite(content, source, book_path):
        def replace(match):
            url = urlsplit(match["url"])
            if url.scheme or url.netloc or not url.path or url.path.startswith("/"):
                return match[0]
            target = (source.parent / unquote(url.path)).resolve()
            if target.is_relative_to(examples_root) and target.suffix == ".md":
                relative = target.relative_to(examples_root)
                destination = PurePosixPath("examples", *relative.parts)
                if relative.name.lower() == "readme.md":
                    destination = destination.with_name("index.md")
                pending[target] = destination
            elif source.is_relative_to(examples_root) and target in guide_paths:
                destination = guide_paths[target]
            else:
                return match[0]
            path = quote(posixpath.relpath(destination, book_path.parent))
            return match["prefix"] + urlunsplit(url._replace(path=path))

        return MARKDOWN_LINK.sub(replace, content)

    for chapter in guides:
        source = (source_root / chapter["source_path"]).resolve()
        chapter["content"] = rewrite(chapter["content"], source, guide_paths[source])

    if pending:
        book["items"].append({"PartTitle": "Examples"})
    rendered = set()
    while pending:
        source, destination = pending.popitem()
        if source in rendered:
            continue
        rendered.add(source)
        heading = source.parent.name if source.name.lower() == "readme.md" else source.stem
        book["items"].append({"Chapter": {
            "name": heading.replace("-", " ").capitalize(),
            "content": rewrite(source.read_text(encoding="utf-8"), source, destination),
            "number": None,
            "sub_items": [],
            "path": destination.as_posix(),
            "source_path": posixpath.relpath(source, source_root),
            "parent_names": [],
        }})


def main():
    context, book = json.load(sys.stdin)
    root = Path(context["root"]).resolve()
    include_examples(book, root / context["config"]["book"]["src"], root.parent / "assets/examples")
    json.dump(book, sys.stdout)


if __name__ == "__main__":
    main()
