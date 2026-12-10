"""Resolve archive-member output paths without crossing the selected root."""
from pathlib import Path, PurePosixPath
import re


def safe_destination(root, member):
    """Reject traversal, drive/stream syntax, empty names and existing symlinks."""
    if not isinstance(member, str) or not member or "\x00" in member:
        raise ValueError("Invalid archive member name")
    name = member.replace("\\", "/")
    parts = name.split("/")
    if name.startswith("/") or any(part in ("", ".", "..") for part in parts):
        raise ValueError("Absolute/traversing archive member")
    for part in parts:
        if ":" in part or part.endswith((" ", ".")) or re.match(
            r"^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)", part, re.I
        ):
            raise ValueError("Unsafe platform member name")
    root = Path(root).resolve()
    candidate = root.joinpath(*PurePosixPath(name).parts)
    current = root
    for part in parts:
        current = current / part
        if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
            raise ValueError("Output member crosses a filesystem link")
    if not candidate.resolve().is_relative_to(root):
        raise ValueError("Output member escapes root")
    return candidate


def write_new(path, data):
    """Create a file once; refuse to overwrite accepted or unrelated output."""
    path = preflight_targets([path])[0]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(data)


def preflight_targets(paths, sources=()):
    """Reject all existing/aliased/colliding outputs before a batch creates files."""
    sources = [Path(source).resolve() for source in sources]
    result, identities = [], set()
    for value in paths:
        path = Path(value).absolute()
        current = path
        while current != current.parent:
            if current.is_symlink() or (hasattr(current, "is_junction") and current.is_junction()):
                raise ValueError("Output crosses a filesystem link")
            current = current.parent
        resolved = path.resolve()
        identity = str(resolved).casefold()
        if identity in identities:
            raise ValueError("Duplicate or case-colliding output destination")
        identities.add(identity)
        if resolved in sources or any(str(resolved).casefold() == str(source).casefold() for source in sources):
            raise ValueError("Output aliases an input source")
        if path.exists():
            raise FileExistsError("Output already exists: " + str(path))
        ancestor = path.parent
        while not ancestor.exists() and ancestor != ancestor.parent:
            ancestor = ancestor.parent
        if not ancestor.is_dir():
            raise ValueError("Output ancestor is not a directory")
        if path.parent.exists() and any(item.name.casefold() == path.name.casefold() for item in path.parent.iterdir()):
            raise FileExistsError("Case-colliding output already exists: " + str(path))
        result.append(path)
    # A member called ``scene`` and another called ``scene/text`` cannot both be
    # files. Detect this before the first member is created, on every platform.
    for path in result:
        for ancestor in path.parents:
            if str(ancestor.resolve()).casefold() in identities:
                raise ValueError("Output file conflicts with another member's parent directory")
    return result
