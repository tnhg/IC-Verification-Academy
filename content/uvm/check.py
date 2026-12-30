"""Offline consistency checks for the pinned source and the lesson anchors."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CORE = HERE / "core"
COMMIT = "78c06547a2a0a29b3dc9dcafae62b75b2ff61544"
UPSTREAM = "https://github.com/accellera-official/uvm-core/blob/"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check():
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf8"))
    blobs = manifest["blobs"]
    require(manifest["sha"] == COMMIT, "Unexpected upstream revision")
    actual = {p.relative_to(CORE).as_posix() for p in CORE.rglob("*") if p.is_file()}
    require(actual == set(blobs), f"Snapshot file set changed: {actual ^ set(blobs)}")
    for name, expected in blobs.items():
        data = (CORE / name).read_bytes()
        digest = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        require(digest == expected, f"Snapshot file changed: {name}")

    rows = json.loads((HERE / "index.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "reporting.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "sequence.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "objects.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "signoff.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "config.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "random.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "event.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "tlm.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "factory.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "drain.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "byte.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "lock.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "vseq.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "bash.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "pred.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "broadcast.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "field.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "barrier.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "tap.json").read_text(encoding="utf8"))
    rows += json.loads((HERE / "pack.json").read_text(encoding="utf8"))
    require(rows and len({row["id"] for row in rows}) == len(rows), "Empty or duplicate IDs")
    for row in rows:
        topic = row["id"]
        path = row["file"].removeprefix("core/")
        require(path in blobs and path.startswith("src/"), topic)
        src = (CORE / path).read_text(encoding="utf8").splitlines()
        start, end = row["line"], row["end"]
        require(1 <= start <= end <= len(src) and any(src[start-1:end]), topic)
        require(row["url"] == f"{UPSTREAM}{COMMIT}/{path}#L{start}-L{end}", topic)
        require(all(row[key] for key in ("title", "subtitle", "minutes", "exercise", "pitfall")), topic)
        require(row["body"] and all(s["title"] and s["text"] for s in row["body"]), topic)
        quiz = row["quiz"]
        require(quiz["q"] and quiz["why"] and len(set(quiz["options"])) == len(quiz["options"]) == 3, topic)
        require(quiz["answer"] in range(3), topic)
    print(f"PASS {len(blobs)} snapshot files, {len(rows)} source anchors and quizzes.")


if __name__ == "__main__":
    check()
