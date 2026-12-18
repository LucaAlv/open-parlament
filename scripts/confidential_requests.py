"""Where a person sends a request that must not be public (ADR 0003, D5).

Two routes: the project's e-mail address, and GitHub's private vulnerability
reporting, whose form (``.github/VULNERABILITY_REPORT.yml``) takes
data-protection requests too. DATA.md and every release's CHANGES.md print this
section, because a reader of a release may never see the repository's front page
and the site with its Impressum may not be online.
"""
from __future__ import annotations

EMAIL = "info-open-parlament@proton.me"
FORM_URL = "https://github.com/LucaAlv/open-parlament/security/advisories/new"
SECTION = (
    "## Vertrauliche Anfragen",
    "",
    "Wer in den Daten vorkommt oder in einer Rede genannt wird, kann Auskunft, Berichtigung oder Löschung verlangen "
    "oder Widerspruch einlegen (Art. 15, 16, 17 und 21 DSGVO), ohne das öffentlich zu tun: per E-Mail an "
    f"[{EMAIL}](mailto:{EMAIL}) oder, mit einem GitHub-Konto, über das [vertrauliche Formular auf GitHub]({FORM_URL}). "
    "Das Formular ist auch das für Sicherheitslücken. Bitte kein öffentliches Issue anlegen und keine Ausweiskopie "
    "mitschicken.",
)
