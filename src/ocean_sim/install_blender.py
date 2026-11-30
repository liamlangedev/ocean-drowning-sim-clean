"""Install the official, checksum-pinned Blender release for Linux x86-64."""

import argparse
import hashlib
import platform
import shutil
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

VERSION = "4.5.3"
RELEASE = f"blender-{VERSION}-linux-x64"
URL = f"https://download.blender.org/release/Blender4.5/{RELEASE}.tar.xz"
SHA256 = "975c58fcb244273838534bba771e64ad87739216b0f9b39a888531a49a72d845"


def install(destination: Path) -> Path:
    if (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise RuntimeError("Die gepinnte Distribution benoetigt Linux x86-64.")
    destination = destination.resolve()
    executable = destination / RELEASE / "blender"
    if executable.is_file():
        return executable
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination) as temp:
        temp = Path(temp)
        archive = temp / "release.tar.xz"
        with urlopen(URL, timeout=90) as response, archive.open("wb") as stream:
            shutil.copyfileobj(response, stream, length=1024 * 1024)
        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != SHA256:
                raise RuntimeError("SHA-256 der offiziellen Blender-Distribution stimmt nicht ueberein.")
        with tarfile.open(archive, "r:xz") as package:
            package.extractall(temp, filter="data")
        if not (temp / RELEASE / "blender").is_file():
            raise RuntimeError("Blender-Binary fehlt in der Distribution.")
        (temp / RELEASE).rename(destination / RELEASE)
    return executable


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path(".tools"))
    args = parser.parse_args()
    print(install(args.directory))


if __name__ == "__main__":
    main()
