# OpenStore technical guide

## Architecture

```
Qt interface
  ├── CatalogWorker (QThread)
  │     ├── AppStream CLI → APT application metadata
  │     └── Flatpak CLI → configured remote catalog + installed state
  ├── Application model → normalized package metadata
  └── QProcess / subprocess argv
        ├── pkexec apt-get → PolicyKit authorization
        └── flatpak → per-user install / update / uninstall
```

## How the catalog is built

The APT backend asks `appstreamcli list-categories` for standard desktop categories. AppStream is the distribution-provided metadata format for graphical applications; it contains application IDs, names, summaries, categories, package names and sometimes homepage information. APT package indexes provide candidate versions, while dpkg records installed versions.

The Flatpak backend lists configured remotes and asks each one for application metadata with `flatpak remote-ls --app --columns=...`. It separately queries user and system installations so OpenStore can tell whether an app is already installed and where it lives.

Both backends create the same immutable `Application` dataclass. The interface therefore does not need to know how an APT package differs internally from a Flatpak ref.

## Installing software

When the user confirms an operation, OpenStore validates the package identifier and constructs a program plus an argument list. For APT it runs:

```bash
pkexec /usr/bin/apt-get install -y -- PACKAGE
```

The `--` ends option parsing, and the package name remains one argument. `pkexec` requests authorization using the desktop's PolicyKit agent. OpenStore itself does not run as root.

For Flatpak it runs:

```bash
flatpak install --user --noninteractive REMOTE APP_ID
```

Flatpak downloads the application and required runtimes, verifies commits against the configured remote's trust configuration, and records the installation. APT downloads packages and dependencies and verifies repository metadata/package hashes and signatures using the configured APT trust chain.

Updates and removals are also delegated to the relevant package manager. OpenStore does not unpack .deb files or Flatpak OSTree objects itself.

## Process handling

The UI uses `QProcess` for package operations. That keeps the Qt event loop responsive while the native package manager runs. Standard output and standard error are streamed into the operation log. A non-zero exit status is reported as a failure; after successful operations the catalog is refreshed.

Catalog discovery runs in a `QThread`, because enumerating AppStream categories and remote catalogs can take several seconds. Its result is returned to the main thread through a Qt signal.

## Security boundaries

- Never pass repository-supplied strings to a shell.
- Use a fixed executable and a separate argument list.
- Validate package IDs before building commands.
- Require an explicit confirmation before install, update or removal.
- Let PolicyKit authorize privileged APT and system-wide Flatpak changes.
- Do not confuse a configured remote with a verified publisher.
- Do not describe signature verification as a malware scan.

## Current scope

APT and Flatpak are implemented. Snap, AppImage, vulnerability intelligence, independent popularity statistics, richer screenshots, publisher identity verification and cancellation are future work. The Popular picks category is curated, not a download ranking.
