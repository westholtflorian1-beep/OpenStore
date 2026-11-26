"""Detect the host Linux distribution and native package provider."""
import platform

def distro_info():
    try:
        info = platform.freedesktop_os_release()
    except (OSError, AttributeError):
        info = {}
    distro_id = info.get("ID", "unknown").lower()
    id_like = info.get("ID_LIKE", "").lower().split()
    family_tokens = [distro_id, *id_like]
    if any(token in {"arch", "manjaro", "endeavouros"} for token in family_tokens):
        family, native = "arch", "Pacman"
    elif any(token in {"fedora", "rhel", "centos"} for token in family_tokens):
        family, native = "fedora", "DNF"
    elif any(token in {"debian", "ubuntu", "linuxmint", "pop", "elementary"} for token in family_tokens):
        family, native = "debian", "APT"
    else:
        family, native = "unknown", None
    return {
        "id": distro_id,
        "name": info.get("PRETTY_NAME", distro_id.title()),
        "family": family,
        "native_source": native,
    }

def source_compatibility(source):
    """Return (compatible, explanation); Flatpak is cross-distribution."""
    if source == "Flatpak":
        return True, "Flatpak applications are designed to run across supported Linux distributions."
    native = distro_info()["native_source"]
    if native is None:
        return False, "OpenStore cannot identify this distribution's native package manager."
    if source == native:
        return True, f"{source} is the native package provider on this system."
    return False, (
        f"{source} is not the native package provider on this system "
        f"(detected {native}). The package may require incompatible libraries, "
        "system components or distribution-specific dependencies."
    )
