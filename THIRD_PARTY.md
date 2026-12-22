# Third-party materials

The Gentuix project code and project documentation are released under `GPL-2.0-or-later`. The [license file](LICENSE) includes the GNU GPL version 2 text. This notice identifies separately licensed material in the source tree and external components used by packaged builds.

| Material | License and provenance |
| --- | --- |
| `assets/LiberationSans-*.ttf` | Liberation Sans, distributed with its existing copyright notice and `OFL-1.1` terms. Preserve [assets/OFL.txt](assets/OFL.txt) with the fonts. |
| `data/bootstrap/gentoo-weekly.gpg` | Public Gentoo Release Engineering OpenPGP certificate. The project uses it to authenticate pinned Gentoo artifacts. |
| `data/bootstrap/livegui.iso.asc`, `data/bootstrap/livegui-20261129.iso.asc` | Detached signatures published by Gentoo for the pinned LiveGUI inputs. [Verification procedure](docs/minimal-compact.md) |
| `data/patches/pipewire/x11-bell-idempotent.patch` | MIT-licensed upstream PipeWire fix. The original author and commit are recorded in the patch. [Upstream commit](https://github.com/PipeWire/pipewire/commit/dc117ab7ea0711334b5fe4c3f7db409b3a962985) · [License](data/patches/pipewire/COPYING) |
| GTK, GLib, json-c, Xlib and FreeType | Build and runtime dependencies obtained from the host distribution. Their upstream licenses and notices apply to copies distributed with a build. [GTK](https://gitlab.gnome.org/GNOME/gtk/-/blob/gtk-3-24/COPYING) · [GLib](https://gitlab.gnome.org/GNOME/glib/-/blob/main/COPYING) · [json-c](https://github.com/json-c/json-c/blob/master/COPYING) · [libX11](https://gitlab.freedesktop.org/xorg/lib/libx11/-/blob/master/COPYING) · [FreeType](https://freetype.org/license.html) |

The public Minimal package contains Gentuix code, the fonts and their OFL notice, and a recipe for a specific signed Gentoo LiveGUI image. Its byte ranges, paths and SHA-256 digests describe the Gentoo inputs. The guest retrieves those bytes from Gentoo mirrors and assembles the kernel, initramfs and graphics files in memory. Gentoo supplies the upstream components. PyCdlib and PySquashfsImage are maintainer dependencies for indexing the pinned image and are installed separately. The source archive includes the Gentuix extraction, indexing, assembly and packaging tools.

A local development target can instead produce a complete compact runtime for lab testing. Publishing that bundle would require a separate inventory of the exact third-party components, their license notices and the complete corresponding sources and build material required by their licenses. [GNU GPL version 2, section 3](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html#section3) · [SIL Open Font License](https://openfontlicense.org/open-font-license-official-text/)
