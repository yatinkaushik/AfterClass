# Third-party notices and asset provenance

AfterClass has no open-source license for its own source or artwork. The repository owner confirmed authorization to publish the project source and original brand artwork. Third-party licenses apply to their respective components. Installing or redistributing dependencies or binaries carries the applicable upstream license and notice obligations.

## Assets

| Asset | Origin and creator | Publication and attribution |
| --- | --- | --- |
| `frontend/public/icon.svg` and `frontend/src/components/BrandMark.tsx` | AfterClass wordmark and brand icon, from the project’s source | Cleared by the repository owner for this publication. No third-party artwork identified. |
| `frontend/public/portraits/aarav.webp` and `ananya.webp` | New renders from AfterClass’s procedural Pillow illustration generator, cropped and encoded as WebP | Project artwork cleared for publication. Earlier versions had no documented provenance and are excluded from the proposed public history. |
| 34 fictional profile portraits | Procedural geometric illustrations from `backend/app/services/media.py`, using colors and styling defined by the seed | Generated locally from code with no photographic input. Cleared for this project demonstration. Runtime copies are excluded from Git. |
| Blind Match artwork and interface illustrations | CSS and JSX in the project source | Original interface artwork as confirmed by the owner. UI icons drawn from Lucide retain the license below. |
| Interface icons | [Lucide contributors](https://github.com/lucide-icons/lucide/blob/main/LICENSE), including Feather origins | The ISC notice covers Lucide. The upstream license file also preserves the MIT notice for Feather-derived icons. |
| Fonts | Operating-system font stacks | The repository distributes no font files. |
| Campus references | Campus names and publicly named venues used as plain text | No campus photograph, seal or university logo ships with the source. AfterClass is independent and does not imply university endorsement. |
| Voice and music | Local microphone input for voice, textual music preferences for discovery | The repository publishes no voice recordings or music files. |
| Conversation games | Original questions and interface text authored for AfterClass. Existing Lucide icons and plain-text names of artists and works in curated choices. | The repository publishes no commercial game packs, recordings, lyrics or film assets. The Lucide notice continues to apply. |
| Double Dates | Original group icebreakers, fictional sample conversations and planning text authored for AfterClass. The UI uses the existing Lucide icons and procedural demo avatars. | The existing icon notices apply. Runtime group photos, voice and local screenshots are excluded from Git. |
| Campus Moments | Original fictional posts and a geometric campus postcard drawn by the development seeder. The UI reuses the existing Lucide icons. | The existing icon notices apply. The postcard is generated in isolated demo storage. Outbound music links share provider pages without bundling music, artwork or player code. |
| Music and Date Experiences | 42 original Pass the Aux themes, 60 original date ideas, fictional track metadata and CSS playlist covers written for AfterClass. The UI reuses the installed Lucide icons. | The existing icon notices apply. Provider names identify outbound destinations. The source includes no recordings, lyrics, album artwork, player SDKs or new third-party assets. Test captures remain local. |
| `docs/assets/screenshots/` | AfterClass UI captured on an isolated local instance with fictional seed data and procedural illustrations | Curated for project documentation. The same UI icon notices apply. No account credentials, uploads or browser chrome are included. |
| Historical screenshots and generated output | Early documentation renders, test media and TypeScript cache | Excluded from the proposed public history. The untouched historical Git bundle and local runtime artifacts stay private. |

## Software

The lockfile identifies exact JavaScript packages and resolved versions. The Python requirements file lists minimum versions. For a distribution, consult each installed package’s corresponding license and include the license text, copyright and NOTICE files when required.

| Component | Upstream license |
| --- | --- |
| React, React DOM, Vite, Tailwind CSS, Vitest, TanStack Query, Zustand, Framer Motion, React Router, React Hook Form and Zod | MIT |
| Lucide React | ISC and Feather-derived MIT notices |
| TypeScript and Playwright | Apache-2.0 |
| FastAPI, SQLAlchemy, Alembic, Pydantic, Argon2-cffi, PyJWT and Pytest | MIT |
| Starlette, Uvicorn, Websockets, and HTTPX | BSD-3-Clause |
| Pillow | MIT-CMU. See the upstream license for bundled components in binary wheels. |
| python-multipart | Apache-2.0 |
| SQLite | Public domain |
| Python, Node.js and Nginx | PSF-2.0 for CPython, Node.js MIT with bundled component notices, and BSD-2-Clause for Nginx |
| Container images and browsers | The Dockerfiles reference upstream images. Playwright downloads Chromium locally. Neither the images nor the browser binaries are part of this source publication. |

The JavaScript lockfile also includes ISC, MIT-0, Apache-2.0, 0BSD, CC-BY-4.0, BSD-2-Clause, BSD-3-Clause, BlueOak-1.0.0 and MPL-2.0 dependencies. In particular, preserve attribution for [caniuse-lite](https://github.com/browserslist/caniuse-lite/blob/main/LICENSE), and keep applicable MPL notices and source availability for [Lightning CSS](https://github.com/parcel-bundler/lightningcss/blob/master/LICENSE) and [certifi](https://github.com/certifi/python-certifi/blob/master/LICENSE) if redistributing those components. Preserve packaged notices for future production artifacts. This repository publishes source and dependency manifests.

## Installed Lucide React notice

`	ext
ISC License

Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT). All other copyright (c) for Lucide are held by Lucide Contributors 2022.

Permission to use, copy, modify, and/or distribute this software for any
purpose with or without fee is hereby granted, provided that the above
copyright notice and this permission notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES
WITH REGARD TO THIS SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF
MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE AUTHOR BE LIABLE FOR
ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN
ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.
``n
