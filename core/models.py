"""Shared application-catalog data structures."""
from dataclasses import dataclass
from enum import Enum

class TrustLevel(str, Enum):
    TRUSTED = "Trusted"
    MANAGED = "Package-managed"
    KNOWN_SOURCE = "Known source"
    UNVERIFIED = "Unverified"
    WARNING = "Security warning"

@dataclass(frozen=True)
class Application:
    app_id: str
    name: str
    package_id: str
    source: str
    version: str = ""
    description: str = ""
    category: str = "Other"
    remote: str = ""
    installed: bool = False
    install_scope: str = ""
    homepage: str = ""
    popularity: float = 0.0
    trust: str = "Repository-managed"
    download_url: str = ""
    checksum: str = ""
    package_filename: str = ""
    icon_path: str = ""
    popularity_source: str = ""
    appstream_metadata: bool = False

    @property
    def key(self) -> str:
        return f"{self.source}:{self.package_id}"
