# OpenStore

**Software without boundaries.**

OpenStore is an open-source application catalog for Linux. It gives you one graphical place to discover desktop applications across several Linux package ecosystems, including APT, DNF, Pacman and Flatpak.

The project is released under the **MIT License**. Its source code is public so anyone can inspect it, learn from it, modify it, or contribute.

## What OpenStore does

Linux distributions use different package managers and repositories. OpenStore brings supported application catalogs together in one interface:

- **Native APT catalog** on Debian- and Ubuntu-based systems.
- **Native DNF catalog** on Fedora-based systems.
- **Native Pacman catalog** on Arch-based systems.
- **Flatpak catalog** from the Flatpak remotes configured on your system.
- **Remote Fedora and Arch catalogs**, which let you browse applications from those repositories even when you are using another distribution.

OpenStore detects your Linux distribution and uses its native package manager for supported system installations. Application cards show useful metadata such as names, descriptions, categories and icons. Repository metadata is cached locally to make later refreshes faster.

## How it works

1. OpenStore detects your distribution and available package-management tools.
2. It loads the relevant local and enabled remote application catalogs.
3. You browse and search for applications in the graphical interface.
4. When you install, remove or update software from your native system repositories, OpenStore calls the system's package manager with a separate, safely constructed argument list.
5. The operating system's PolicyKit authorization system asks for administrator approval when a privileged system change is needed. OpenStore itself does not run as root.

Browsing, searching and downloading supported foreign-distribution package archives do not require administrator privileges. Fedora RPM and Arch package downloads from a different distribution are **download-only**; OpenStore does not offer to install those foreign packages into your host system.

## Administrator password and permissions

OpenStore does **not** ask for your administrator password just to start, browse, search or download files. A password/authorization prompt may appear when you request a system-level installation, removal or update. That prompt is provided by your desktop's PolicyKit authentication agent, not by an OpenStore password form.

OpenStore delegates privileged work to the native package manager (such as APT, DNF or Pacman). The application itself remains an ordinary, unprivileged desktop process.

## Security and transparency

OpenStore is fully open source under the MIT License. You can review the code and report issues or propose changes.

The project uses HTTPS for remote downloads and checks SHA-256 hashes against repository metadata when available. Native package operations are delegated to the host distribution's package manager, which remains responsible for its normal package verification and dependency handling.

**Important security limits:**
- OpenStore has not undergone an independent security audit or malware certification.
- No software project can honestly promise that an application is guaranteed to contain no malware.
- Repository metadata signatures are not yet independently verified by OpenStore.
- A checksum from unauthenticated metadata is not the same as a publisher signature.
- OpenStore does not currently include an independent malware scanner or vulnerability feed.

Please review the source and use trusted repositories. Security reports and responsible disclosures are welcome through GitHub Issues.

## Catalog details

- Fedora catalog: targets Fedora 45 and the host CPU architecture.
- Arch catalog: targets x86_64 and aarch64 official core/extra repositories.
- The first metadata refresh can download sizable catalog and icon metadata; later refreshes use local caches.
- Arch application listings are filtered using official repository file databases and desktop-launcher metadata.
- Popularity sorting uses public Arch Linux pkgstats usage percentages. These are voluntary Arch-community reports, not a universal popularity measurement for all Linux users.
- Snap and AppImage support are not implemented yet.

## Install and run from source

Requirements: Python 3.10+ and the packages listed in `requirements.txt`.

```bash
git clone https://github.com/westholtflorian1-beep/OpenStore.git
cd OpenStore
./install.sh
./run.sh
```

You can also run it without installing the desktop launcher:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python main.py
```

## Run tests

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Contributing

Contributions, bug reports, documentation improvements and security reviews are welcome. Please open an issue before starting a large change so the approach can be discussed.

## License

MIT. See [LICENSE](LICENSE).
