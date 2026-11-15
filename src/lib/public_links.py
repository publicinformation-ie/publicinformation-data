"""Absolute links to data files in the published documentation.

Every file matching ``public/**/*.csv``, ``*.json``, ``*.jsonld`` and ``*.xlsx``
is stored in Git LFS (see ``.gitattributes``), so a *relative* link to one
serves a ~130-byte pointer file when the repository is browsed on GitHub —
which is where most people and agents first meet the data. The guides and
dataset READMEs therefore emit absolute ``https://data.publicinformation.ie/``
URLs, which serve the real bytes both on GitHub and on the site.

Relative targets are resolved against the linking document's own directory
below ``public/``, never against ``latest/``:

* ``latest/motions/README.md`` + ``../public-bodies/public-bodies.jsonld``
  -> ``https://data.publicinformation.ie/latest/public-bodies/public-bodies.jsonld``
* ``v1.0.0/motions/README.md`` + ``../public-bodies/public-bodies.jsonld``
  -> ``https://data.publicinformation.ie/v1.0.0/public-bodies/public-bodies.jsonld``

So a newly cut versioned snapshot pins its own ``vX.Y.Z`` paths without any
extra bookkeeping, and the mirror into ``latest/`` pins ``latest/``.
"""
import posixpath
import re
from pathlib import Path

#: Extensions whose bytes live in Git LFS, and so must be linked absolutely.
DATA_FILE_SUFFIXES = (".csv", ".json", ".jsonld", ".ndjson", ".xlsx")

#: Canonical base URI of the published data (see AGENTS.md, Hosting).
PUBLIC_BASE_URL = "https://data.publicinformation.ie"

_INLINE_LINK = re.compile(r"(?P<open>\]\()(?P<target>[^()\s]+)(?P<close>\))")
_HTML_ATTR = re.compile(r'(?P<open>\b(?:href|src)=")(?P<target>[^"]+)(?P<close>")')
_FENCE = re.compile(r"^\s*(?:```|~~~)")
_ABSOLUTE = re.compile(r"^(?:[A-Za-z][A-Za-z0-9+.\-]*:|//|/)")


def absolutize_data_links(text: str, doc_dir: str, base: str = PUBLIC_BASE_URL) -> str:
    """Rewrite relative links to data files in ``text`` as absolute URLs.

    ``doc_dir`` is the linking document's directory relative to ``public/``
    (``""`` for ``public/README.md``, ``"latest/motions"`` for
    ``public/latest/motions/README.md``). Both Markdown inline links and HTML
    ``href``/``src`` attributes are rewritten; links already absolute, anchors
    and links to non-data files (``.md``, ``.ttl``, directories) are left alone,
    as is anything inside a fenced code block.

    Raises ``ValueError`` for a data link that escapes ``public/`` — that is a
    broken link, and quietly dropping it would hide the breakage.
    """
    doc_dir = "" if doc_dir in (".", "") else doc_dir
    out: list[str] = []
    in_fence = False
    for line in text.splitlines(keepends=True):
        if _FENCE.match(line):
            in_fence = not in_fence
            out.append(line)
            continue
        if in_fence:
            out.append(line)
            continue
        line = _INLINE_LINK.sub(lambda m: _rewrite(m, doc_dir, base), line)
        line = _HTML_ATTR.sub(lambda m: _rewrite(m, doc_dir, base), line)
        out.append(line)
    return "".join(out)


def _rewrite(match: re.Match[str], doc_dir: str, base: str) -> str:
    target = match.group("target")
    absolute = absolute_target(target, doc_dir, base)
    if absolute is None:
        return match.group(0)
    return f"{match.group('open')}{absolute}{match.group('close')}"


def absolute_target(target: str, doc_dir: str, base: str = PUBLIC_BASE_URL) -> str | None:
    """The absolute URL for one link target, or None when it should stay as-is."""
    if _ABSOLUTE.match(target):
        return None
    path, suffix = _split_suffix(target)
    if not path.lower().endswith(DATA_FILE_SUFFIXES):
        return None
    resolved = posixpath.normpath(posixpath.join(doc_dir, path))
    if resolved == ".." or resolved.startswith("../"):
        raise ValueError(
            f"{target!r} in {'public/' + doc_dir if doc_dir else 'public/'} "
            "resolves outside public/; fix the link rather than absolutising it"
        )
    return f"{base}/{resolved}{suffix}"


def _split_suffix(target: str) -> tuple[str, str]:
    """Split a target at its first query or fragment delimiter."""
    for index, char in enumerate(target):
        if char in "#?":
            return target[:index], target[index:]
    return target, ""


def absolutize_readme(
    readme_path: Path | str,
    public_dir: Path | str,
    base: str = PUBLIC_BASE_URL,
) -> bool:
    """Rewrite a copied README in place. Returns True if it changed.

    Raises if the README is not below ``public_dir``; publishing a README from
    outside ``public/`` would make its relative paths meaningless.
    """
    readme_path = Path(readme_path)
    doc_dir = readme_path.parent.resolve().relative_to(Path(public_dir).resolve()).as_posix()
    original = readme_path.read_text(encoding="utf-8")
    updated = absolutize_data_links(original, doc_dir, base)
    if updated == original:
        return False
    readme_path.write_text(updated, encoding="utf-8")
    return True


def write_absolutized_readme(
    source_readme: Path | str,
    dest_readme: Path | str,
    public_dir: Path | str,
    base: str = PUBLIC_BASE_URL,
) -> bool:
    """Publish ``source_readme`` to ``dest_readme`` with absolute data links.

    Writes only when the result differs from what is already at
    ``dest_readme``, so an unchanged run writes nothing. Returns True if it
    wrote. Used by mirrors that copy file-by-file rather than the whole
    directory (``transform_active_travel_allocations.py``).
    """
    source_readme, dest_readme = Path(source_readme), Path(dest_readme)
    doc_dir = dest_readme.parent.resolve().relative_to(Path(public_dir).resolve()).as_posix()
    updated = absolutize_data_links(source_readme.read_text(encoding="utf-8"), doc_dir, base)
    if dest_readme.exists() and dest_readme.read_text(encoding="utf-8") == updated:
        return False
    dest_readme.parent.mkdir(parents=True, exist_ok=True)
    dest_readme.write_text(updated, encoding="utf-8")
    return True
