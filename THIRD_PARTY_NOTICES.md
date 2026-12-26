# Third-party components

[Wave 3 provenance](docs/brokers/wave-3.md) lists the updated Delistd
review, unchanged OpenOptOut pins, Microsoft protocol documentation,
California registration comparison and archived JavaScript references.
Only URL references and checksums are used for the broker scripts.
No upstream plug-in, script contents, raw filings or new runtime dependency
is redistributed by this work.

Family Privacy's own code and documentation are under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). The components below keep their own terms, which that license does not change.

Family Privacy uses original application code. No code, selectors or templates from other opt-out projects are included.
See the [Wave 2 source register](docs/brokers/wave-2-sources.md) for pinned
comparison sources, component licenses, first-party observations and reuse decisions.

The [December route review](docs/brokers/route-evidence.md) cites public
guides as research leads. Test markup, paths, sender addresses and receipts
are synthetic. The supplied research archive, source pages, suggested patch
and audit program are outside the distribution. No third-party guide grants
recipient authorization or a right to redistribute its contents.

Guided checklist badges and warnings summarize the existing local guide
notes. The source links and dataset licenses remain in place. These hints
do not establish a current requirement on a live site.

* Optery, Inc. directory data and adaptations in `app/catalog/optery*` remain separately licensed under CC BY-NC-SA 4.0. Preserve attribution, change notices, noncommercial use and share-alike requirements. See [license](app/catalog/OPTERY-LICENSE.md) and [provenance](app/catalog/README.md).
* Delistd data is separately attributed under the [MIT notice](app/catalog/DELISTD-LICENSE.txt). The datasets and their terms do not grant permission to use any website or mailbox.
* Distributed web packages including React, React DOM, Scheduler, Lucide, qrcode-generator and Inter have notices in [web/public/licenses.txt](web/public/licenses.txt), also served at `/licenses.txt`. No remote font or asset service is needed.
* Python package licenses ship in their installed distribution metadata. Keep them intact. Psycopg is dynamically imported and replaceable. Preserve LGPL obligations when redistributing binaries, including access to corresponding library source and replacement rights. Review [license inventory](docs/license-inventory.md) and lockfiles before distribution. Container base operating systems and package binaries have their own terms. Prebuilt images use the pinned Python, Debian and Microsoft Playwright base images in the Dockerfile. Preserve the installed license files and source offers, including those under /usr/share/doc, when distributing an image. The renderer bundles the pinned Playwright Python bindings and the browser binaries shipped with its base.
* The optional reviewed renderer uses Microsoft's Playwright Python image and Chromium. [Playwright 1.66.1](https://github.com/microsoft/playwright/tree/v1.66.1) and its [Docker seccomp profile](https://github.com/microsoft/playwright/blob/v1.66.1/utils/docker/seccomp_profile.json) are Apache-2.0. The upstream profile has SHA-256 cc3e61cabda6bbc1e53e54d27ba4d55a9d3be829b6dd1a596f4a7b31b1cc7849. Our copy permits chroot inside Chromium’s user namespace while the container drops every capability. See [license](deploy/Playwright-LICENSE). Browser binaries and operating system packages retain their own notices.
