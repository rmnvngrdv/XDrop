# Dependencies and notices

XDrop code is distributed under the MIT license in LICENSE. The font has its own license.

| Component | How it is used | Where to check |
| --- | --- | --- |
| Manrope, copyright 2018 The Manrope Project Authors | Bundled TrueType font in the browser UI and the static site | [SIL Open Font License 1.1](web/OFL.txt) and [upstream](https://github.com/googlefonts/manrope) |
| Python 3 and SQLite | Application and local databases | System Python with its standard library and SQLite support |
| FFmpeg, curl, xdg-utils, CA certificates | Conversion and previews, proxy transport, opening local files and TLS | System packages supplied by the distribution |
| Secret Service and secret-tool, xdg-user-dirs, Xray-core, CJK fonts | Optional credential storage, folder discovery, VLESS and font fallback | Desktop or user installation |
| GNU tools, dpkg-deb, Node.js, desktop-file-utils | Packaging and offline checks | Build machine only |

Keep the font and its notice together. The portable archive includes both in web/. The Debian package also includes the font license in its copyright file. The repository has matching copies in docs/visit/. System programs and their libraries are installed separately. Consult the corresponding distributors for versions and licenses.

X, FxTwitter, VxTwitter, ProxyMania and the Bank of Russia are external services. Their content, names and policies remain separate from the XDrop code license. See [network access](README.md#privacy-and-network-access) before using a feature that contacts a service.
