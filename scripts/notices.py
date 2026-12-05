"""Bundle available notices without collecting credentials or runtime state."""
import shutil
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

root = Path(sys.argv[1]) / "licenses"
root.mkdir(exist_ok=True)
names = ["aiohttp", "aioice", "aiortc", "av", "cryptography", "pywin32", "pyinstaller"]
seen = set()
index = []
while names:
    name = canonicalize_name(names.pop())
    if name in seen:
        continue
    seen.add(name)
    try:
        package = distribution(name)
    except PackageNotFoundError:
        continue
    index.append(f"{name} {package.version}")
    for requirement in package.requires or []:
        dependency = Requirement(requirement)
        if dependency.marker is None or dependency.marker.evaluate({"extra": ""}):
            names.append(dependency.name)
    for entry in package.files or []:
        if entry.name.upper().startswith(("COPYING", "LICENSE", "NOTICE", "AUTHORS")) or "licenses" in entry.parts:
            source = Path(package.locate_file(entry))
            if source.is_file():
                destination = root / name / entry
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
python_license = Path(sys.base_prefix) / "LICENSE.txt"
if python_license.is_file():
    shutil.copyfile(python_license, root / "CPython-LICENSE.txt")
for library in ("tcl", "tk"):
    found = next(Path(sys.base_prefix).glob(f"tcl/{library}*/license.terms"), None)
    if found:
        shutil.copyfile(found, root / f"{library.upper()}-LICENSE.txt")
(root / "components.txt").write_text("\n".join(sorted(index)) + "\n", encoding="utf-8")
