"""Write a portable ZIP and checksum with stable order and metadata."""
import argparse
import hashlib
import shutil
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path)
parser.add_argument("archive", type=Path)
parser.add_argument("source_date_epoch", type=int)
options = parser.parse_args()
stamp = datetime.fromtimestamp(options.source_date_epoch, UTC).timetuple()[:6]
with ZipFile(options.archive, "w", compression=ZIP_DEFLATED) as package:
    for path in sorted(options.source.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"Unexpected symbolic link {path.name}")
        if path.is_file():
            item = ZipInfo(path.relative_to(options.source.parent).as_posix(), stamp)
            item.compress_type = ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            with package.open(item, "w") as output, path.open("rb") as source:
                shutil.copyfileobj(source, output)
with options.archive.open("rb") as archive:
    digest = hashlib.file_digest(archive, "sha256").hexdigest()
options.archive.with_suffix(".zip.sha256").write_text(
    f"{digest}  {options.archive.name}\n", encoding="ascii", newline="\n",
)
