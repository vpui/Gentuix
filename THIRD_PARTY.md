# Third-party materials

The Gentuix project code and project documentation are released under `GPL-2.0-or-later`. The [license file](LICENSE) includes the GNU GPL version 2 text. This notice identifies separately licensed material in the source tree and external components used by packaged builds.

| Material | License and provenance |
| --- | --- |
| `assets/LiberationSans-*.ttf` | Liberation Sans, distributed with its existing copyright notice and `OFL-1.1` terms. Preserve [assets/OFL.txt](assets/OFL.txt) with the fonts. |
| `data/bootstrap/gentoo-weekly.gpg` | Public Gentoo Release Engineering OpenPGP certificate. The project uses it to authenticate pinned Gentoo artifacts. |
| `data/bootstrap/livegui.iso.asc` | Detached signature published by Gentoo for the pinned LiveGUI input. [Verification procedure](docs/minimal-compact.md) |
| GTK, GLib, json-c, Xlib and FreeType | Build and runtime dependencies obtained from the host distribution. Their upstream licenses and notices apply to copies distributed with a build. [GTK](https://gitlab.gnome.org/GNOME/gtk/-/blob/gtk-3-24/COPYING) · [GLib](https://gitlab.gnome.org/GNOME/glib/-/blob/main/COPYING) · [json-c](https://github.com/json-c/json-c/blob/master/COPYING) · [libX11](https://gitlab.freedesktop.org/xorg/lib/libx11/-/blob/master/COPYING) · [FreeType](https://freetype.org/license.html) |

The compact Minimal build extracts binaries, drivers, libraries and data from a pinned, signed Gentoo image. Before releasing that package, record the exact component versions, carry over the applicable license notices and provide complete corresponding sources and relevant build scripts where required by those licenses. The Gentuix source archive covers Gentuix itself. [GNU GPL version 2, section 3](https://www.gnu.org/licenses/old-licenses/gpl-2.0.html#section3) · [SIL Open Font License](https://openfontlicense.org/open-font-license-official-text/)
