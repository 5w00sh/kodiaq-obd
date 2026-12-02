# Security policy

Kodiaq OBD is a local-first Progressive Web App: your journeys, fuel records and settings stay on your own device, and there is no developer server holding customer data.

## Reporting a vulnerability

Please report security problems **privately**. Use this repository's "Report a vulnerability" option under the Security tab (GitHub private vulnerability reporting) once it is enabled. Until it is, open a public issue that says only "I have a security report; please arrange a private channel" and **do not include details, proof-of-concept code or any personal data** in the issue.

Please include the app version (shown at the top of the Log tab), the device and browser, and clear steps to reproduce, using synthetic data only.

## What to expect

- Acknowledgement of a report as soon as reasonably possible; this is a one-person project, so there is no formal response-time guarantee.
- Fixes for confirmed problems are prioritised by severity: anything that can send data off the device that should not leave it, or that lets another page read stored records, comes first.
- Coordinated disclosure: please allow a reasonable time for a fix before publishing details. Credit is given if you wish. There is no bounty programme.

## Scope

In scope: the app in this repository, its service worker, exports and reports, backup and restore, and the way it talks to a vehicle adapter or to the services it lists in its privacy notice. Out of scope: weaknesses in the browser, the operating system, the hosting platform itself or third-party services, and social engineering.

## Supported versions

Only the latest released version is supported.

## Principles this project follows

Never read or change anything on the vehicle beyond read-only diagnostic requests; never send speed, journeys, driving behaviour, vehicle identifiers or personal data to anyone without the owner's explicit, previewed action; never claim the app is free of vulnerabilities. A software bill of materials is kept in `docs/SBOM.json`, and `tools/release_gate.py` runs before every release.
