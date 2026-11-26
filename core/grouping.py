"""Group equivalent package records into one user-facing application."""
from collections import OrderedDict


def group_applications(applications):
    """Group provider records by their shared AppStream/application ID.

    Deliberately do not merge on display name alone: unrelated apps can share
    names, while matching reverse-DNS IDs are a much safer identity signal.
    """
    groups = OrderedDict()
    for app in applications:
        identity = (app.app_id or "").strip().casefold()
        if not identity:
            identity = f"{app.source.casefold()}:{app.package_id.casefold()}"
        groups.setdefault(identity, []).append(app)

    def provider_order(app):
        return (not app.installed, 0 if app.source == "APT" else 1,
                (app.remote or "").casefold(), app.package_id.casefold())

    return [tuple(sorted(group, key=provider_order)) for group in groups.values()]
