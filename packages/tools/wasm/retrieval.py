"""Build an isolated QMD index and record reproducible retrieval checks."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from layout import PACKAGE
from corpus import REFS, document, files
from sources import ROOT, write_json

MODEL_REV = "0f741b5a6585bd53aeb15cd1372c56f2a0f65e12"
MODEL_HASH = "b5ce9d77a3fc4b3b39ccb5643c36777911cc4eb46a66962eadfa3f5f60490d63"
MODEL_URI = "https://huggingface.co/ggml-org/embeddinggemma-300M-GGUF/resolve/" + MODEL_REV + "/embeddinggemma-300M-Q8_0.gguf"
QUERIES = [
    ("Go glue gojs", "calling a standard Go Wasm export from a TypeScript Worker", "cloudflare/go-worker.md"),
    ("wasm-bindgen TypeScript Wrangler", "call a Rust library function from a JavaScript Worker", "cloudflare/rust-module-worker.md"),
    ("worker-build missing build/index.js", "diagnose the generated entry point for a complete Rust Worker", "cloudflare/rust-worker.md"),
    ("wasm-tools imports", "identify host and binary format when WebAssembly instantiation fails", "guides/diagnose.md"),
    ("wasm-tools LinkError", "wasm-tools validate and print a core module to diagnose a missing WebAssembly import and WASI LinkError", "guides/diagnose.md"),
    ("Binaryen throughput", "measure Wasm size, first request, and sustained throughput", "guides/measure.md"),
]


def check(model, pilot):
    if not model.is_file():
        raise ValueError(f"Missing pinned model. Download {MODEL_URI}")
    with model.open("rb") as handle:
        if file_digest(handle, "sha256").hexdigest() != MODEL_HASH:
            raise ValueError("Pinned model checksum mismatch")
    with TemporaryDirectory(prefix="wasm-qmd-") as directory:
        base = Path(directory)
        env = dict(os.environ, QMD_CONFIG_DIR=str(base / "config"),
                   XDG_CACHE_HOME=str(base / "cache"), QMD_EMBED_MODEL=str(model.resolve()))

        def qmd(*args):
            result = subprocess.run(["qmd", "--index", "wasm-references", *args], env=env,
                                    text=True, capture_output=True, check=False, timeout=600)
            if result.returncode:
                raise RuntimeError(f"QMD {args[0]}: {result.stderr.strip()} {result.stdout.strip()}")
            return result.stdout

        def results(mode, query, collection, limit=5, min_score=None):
            options = ("--min-score", str(min_score)) if min_score is not None else ()
            raw = json.loads(qmd(mode, query, "-c", collection, "-n", str(limit),
                                 "--format", "json", *options))
            return [{"file": unquote(urlsplit(row["file"]).path.lstrip("/")),
                     "score": row["score"]} for row in raw]

        source = PACKAGE / "tests/pilot/docs/refs" if pilot else REFS
        qmd("collection", "add", str(source), "--name", "references")
        qmd("embed", "-c", "references")
        tests = [("binary format", "how are binary format and imports related", "wasm/binary.md")] if pilot else [
            row for row in QUERIES if (source / row[2]).is_file()
        ]
        if not tests:
            guide = next(path for path in files(source) if document(path)[0].get("x-wasm-stage") == "distilled")
            label = document(guide)[0]["title"]
            tests = [(label, label, guide.relative_to(source).as_posix())]
        queries = []
        for lex, semantic, expected in tests:
            lexical = results("search", lex, "references")
            vector = results("vsearch", semantic, "references")
            target = qmd("get", "qmd://references/" + expected)
            if document(source / expected)[0].get("title") not in target:
                raise RuntimeError(f"QMD could not retrieve {expected}")
            queries.append({"lexical_query": lex, "semantic_query": semantic, "expected": expected,
                            "lexical": lexical, "vector": vector,
                            "lexical_rank": rank(lexical, expected), "semantic_rank": rank(vector, expected),
                            "retrieved": bool(target.strip())})
        neighbors = None if pilot else neighborhood(base, qmd, results)
        return {"qmd": qmd("--version").strip(), "model_revision": MODEL_REV,
                "model_sha256": MODEL_HASH, "files": len(files(source)),
                "queries": queries, "inferred_neighbors": neighbors}


def rank(result, expected):
    return next((i for i, entry in enumerate(result, 1) if entry["file"] == expected), None)


def neighborhood(base, qmd, results):
    view = base / "refined-view"
    docs = {}
    for path in files():
        fields, _, _ = document(path)
        if fields.get("x-wasm-stage") == "refined":
            relative = path.relative_to(REFS).as_posix()
            target = view / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
            docs[relative] = fields["title"] + ". " + fields["description"]
    if not docs:
        return {}
    qmd("collection", "add", str(view), "--name", "refined")
    qmd("embed", "-c", "refined")
    return {name: [row for row in results("vsearch", label, "refined", limit=6, min_score=.01)
                   if row["file"] != name][:5] for name, label in docs.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot", action="store_true")
    args = parser.parse_args()
    result = check(args.model, args.pilot)
    write_json(args.output, result)
    if args.pilot and not all(
        row["lexical_rank"] and row["semantic_rank"] and row["retrieved"] for row in result["queries"]
    ):
        raise SystemExit("Pilot retrieval did not return its expected document in both modes")


if __name__ == "__main__":
    main()
