# Security policy

**Deutsch:** Sicherheitslücken bitte nicht als öffentliches Issue melden, sondern über die private Meldefunktion von GitHub („Report a vulnerability" im Reiter Security). Falsche Zahlen oder Zuordnungen sind keine Sicherheitslücken, sondern Datenfehler: dafür gibt es das Formular „Datenfehler". Datenschutzanfragen und andere vertrauliche Anliegen nimmt [dasselbe private Formular](https://github.com/LucaAlv/open-parlament/security/advisories/new) an, ohne GitHub-Konto die E-Mail-Adresse [info-open-parlament@proton.me](mailto:info-open-parlament@proton.me). [Vollständige deutsche Übersetzung](SECURITY.de.md); the English version is authoritative.

## Reporting

- Use GitHub's private vulnerability reporting („Report a vulnerability" on the repository's Security tab). Without a GitHub account, write to [info-open-parlament@proton.me](mailto:info-open-parlament@proton.me).
- Do not open a public issue for a vulnerability.

## Private matters that are not vulnerabilities

Write to [info-open-parlament@proton.me](mailto:info-open-parlament@proton.me) or use the same [private form](https://github.com/LucaAlv/open-parlament/security/advisories/new), which needs a GitHub account, for requests that do not belong in a public issue. People named in the data or in a speech can ask for access, correction or erasure, or object to the processing (Art. 15, 16, 17 and 21 GDPR). Press enquiries can go the same way.

- The request is not published. The operator reads it; the form is processed by GitHub, the e-mail by the mail provider Proton.
- Write only what the request needs, and do not attach a copy of an identity document. If something is missing, the operator asks.
- If the text of a speech or contribution is removed on request, the next release leaves it out. Speaker, page and counts stay, and the request appears only as a neutral reference number. Releases already published do not change.

## In scope

- **Injection through source text into HTML.** DIP, protocol XML, bundestag.de or abgeordnetenwatch text that reaches a generated page unescaped, or a link `href` with a scheme that is not allowed.
- **Leaked keys.** `DIP_API_KEY` or an LLM provider key in the repository, its history, build output, an export or a release asset.
- **A tampered download.** A release asset or export file that does not match its published `SHA256SUMS` or manifest `sha256`. The release script (`scripts/publish_release.py`) writes both.

## Out of scope

- A wrong figure, a wrong attribution or a misparsed speech. These are data errors: use the „Datenfehler" form.
- Vulnerabilities in DIP, bundestag.de, abgeordnetenwatch or GitHub themselves. Report them to their operators.
- Denial of service against static hosting.
- Missing security headers on a static site without logins or forms. Revisit if the site gains any input.
- Reports produced only by automated scanners, without a demonstrated impact.

## Supported versions

Only the latest `main` and the latest data release (`data-<YYYY.MM.DD>`). Old releases are not patched; a fix ships in the next release.

## What to expect

One person runs the project. Reports are read and answered at the operator's discretion. There is no bounty and no fixed response time. This does not apply to data-protection requests: they are answered within the period the GDPR sets, normally one month (Art. 12(3)).
