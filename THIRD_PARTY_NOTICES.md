# Third-party components

Family Privacy's own code and documentation are under the [PolyForm Noncommercial License 1.0.0](LICENSE.md). The components below keep their own terms, which that license does not change.

Family Privacy uses original application code. The upstream opt-out projects were reviewed as design references. Their source is not combined into this application.

* Optery, Inc. directory data and adaptations in `app/catalog/optery*` remain separately licensed under CC BY-NC-SA 4.0. Preserve attribution, change notices, noncommercial use and share-alike requirements. See [license](app/catalog/OPTERY-LICENSE.md) and [provenance](app/catalog/README.md).
* Delistd data is separately attributed under the [MIT notice](app/catalog/DELISTD-LICENSE.txt). The datasets and their terms do not grant permission to use any website or mailbox.
* Distributed web packages including React, React DOM, Scheduler, Lucide, qrcode-generator and Inter have notices in [web/public/licenses.txt](web/public/licenses.txt), also served at `/licenses.txt`. No remote font or asset service is needed.
* Python package licenses ship in their installed distribution metadata. Keep them intact. Psycopg is dynamically imported and replaceable. Preserve LGPL obligations when redistributing binaries, including access to corresponding library source and replacement rights. Review [license inventory](docs/research/license-inventory.md) and lockfiles before distribution. Container base operating systems and package binaries have their own terms. No prebuilt images are distributed here.
