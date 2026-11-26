"""Download repository packages into ~/Downloads/OpenStore with checksum validation."""
import hashlib
import re
import sys
import urllib.request
from pathlib import Path


def download_package(url, expected_sha256, filename):
    if not url.startswith("https://"):
        raise ValueError("OpenStore only downloads repository packages over HTTPS.")
    if (not re.fullmatch(r"[A-Za-z0-9_.+@-]{1,240}", filename or "")
            or filename in {".", ".."} or Path(filename).name != filename):
        raise ValueError("The repository supplied an unsafe package filename.")
    request = urllib.request.Request(url, headers={"User-Agent": "OpenStore/0.1"})
    destination_dir = Path.home() / "Downloads" / "OpenStore"
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / filename
    temporary = destination.with_suffix(destination.suffix + ".part")
    digest = hashlib.sha256()
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as output:
            if not response.geturl().startswith("https://"):
                raise ValueError("The download redirected away from HTTPS.")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                digest.update(chunk)
        actual = digest.hexdigest()
        if expected_sha256 and actual.lower() != expected_sha256.lower():
            raise ValueError("SHA-256 mismatch. The downloaded package was rejected.")
        temporary.replace(destination)
        print(f"Saved: {destination}")
        print(f"SHA-256: {actual}")
        if not expected_sha256:
            print("WARNING: Repository metadata did not provide a SHA-256 checksum.")
        return destination
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Usage: python -m core.downloads URL SHA256 FILENAME")
    try:
        download_package(*sys.argv[1:])
    except Exception as exc:
        print(f"Download failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
