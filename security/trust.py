"""Transparent source classification; this is NOT a malware scanner."""
from dataclasses import dataclass
from core.models import TrustLevel

@dataclass(frozen=True)
class TrustAssessment:
    level: TrustLevel
    reason: str

def assess_apt(package_id: str) -> TrustAssessment:
    if package_id:
        return TrustAssessment(
            TrustLevel.MANAGED,
            "Installed package is recorded by dpkg. OpenStore has not independently "
            "verified its repository origin or scanned its contents.",
        )
    return TrustAssessment(TrustLevel.UNVERIFIED, "No owning system package was identified.")

def assess_flatpak(origin: str) -> TrustAssessment:
    if origin.strip().lower() == "flathub":
        return TrustAssessment(
            TrustLevel.KNOWN_SOURCE,
            "The configured Flathub remote is recognized. This does not prove "
            "that the individual publisher is verified or that the app is malware-free.",
        )
    return TrustAssessment(
        TrustLevel.UNVERIFIED,
        f"Repository '{origin or 'unknown'}' is not on OpenStore's recognized-source list.",
    )

def assess_remote_catalog(source: str) -> TrustAssessment:
    return TrustAssessment(
        TrustLevel.KNOWN_SOURCE,
        f"{source} package metadata was fetched over HTTPS. OpenStore checks the downloaded "
        "file against the catalog SHA-256 when available, but does not yet verify the "
        "repository metadata signature. Downloading does not install or execute the package.",
    )

def assess_native(source: str) -> TrustAssessment:
    return TrustAssessment(
        TrustLevel.MANAGED,
        f"{source} package manager handles repository metadata and package verification. "
        "OpenStore has not independently audited the repository or scanned the package.",
    )

def is_visible(level: TrustLevel, show_unverified: bool = False) -> bool:
    if level == TrustLevel.WARNING:
        return False
    if level == TrustLevel.UNVERIFIED:
        return show_unverified
    return True
