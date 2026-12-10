# Kittlibr 📚✨

Kittlibr is a cross-platform reading, library management, and story discovery suite designed for web and Android.

## Features

- **Immersive Reading Engine**: Customizable typography (Google Fonts), adjustable font sizes, and eye-health reading themes (*OLED True Black, Sepia, Reverse Sepia, Mocha, Grass, Galaxy, Sci-Fi, Kawaii*).
- **Metadata-First Discovery**: Search Open Library, import OPDS/Atom catalog entries, or apply declarative WebToEpub/LNReader-compatible metadata selectors for permitted HTTPS sources. Candidates require an explicit user decision; discovery does not download books or chapters.
- **File Identification**: Compare file signatures with filename extensions, report mismatches, and import supported EPUB, Markdown, and text files.
- **Storage & Sync**: WebDAV and Rclone storage synchronization.
- **Calibre Template & Multi-Select Manager**: Automated file renaming templates (`{category}/{genre}/{title} - {author}.{ext}`) and batch AI metadata cleanup.
- **Modular Extension Roles**: Keep metadata sources, web metadata scrapers, file-download providers, and acquisition/reader handoffs separate.

For per-component language choices and coding conventions, see the [Kittlibr development guidelines](docs/DEVELOPMENT_GUIDELINES.md).

For the supported WebToEpub and LNReader metadata contracts, see [metadata extension compatibility](docs/METADATA_EXTENSION_COMPATIBILITY.md).

For the locked milestone roadmap, testing strategy, and human testing playbook, see the [metadata discovery plan](docs/METADATA_DISCOVERY_PLAN.md).

---

## Extension Suggestion List

Kittlibr keeps extension responsibilities distinct:

1. **Metadata sources** return catalog facts as candidates (the PWA includes Open Library search).
2. **Web metadata scrapers** use a declarative CSS-selector subset for permitted sources. This accepts Kittlibr-compatible WebToEpub/LNReader metadata rules; it does not execute extension scripts or collect chapters.
3. **File-download providers** are a separate role and are not invoked by metadata discovery.
4. **Acquisition and reader handoffs** describe device-aware links without treating a metadata result as a downloaded file.

The PWA does not harvest Cloudflare cookies, bypass verification or access controls, or automatically download catalog acquisition links.

---

## 🛠️ Installation & Setup (DIY)

Kittlibr supports zero-setup local offline reading as well as one-command Docker and native server deployments.

See the complete guide in [**`INSTALL.md`**](INSTALL.md):
- **Local-First Zero-Setup Mode**: Read local folders on Web/APK with no server running.
- **Docker & Docker Compose**: Complete OOB stack deployment via `./docker-run.sh`.
- **Native Host & Termux (Android)**: Run loopback daemons on any machine or mobile device.
- **Speed-Tuned Rclone Config**: Non-FUSE JSON-RPC settings for maximum cloud transfer speed.

---

## License

MIT License. See `LICENSE` for details.
