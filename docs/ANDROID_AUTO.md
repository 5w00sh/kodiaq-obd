# Future native Android app (Android Auto) - architecture note (document only)

Status 2026-11-30: DOCUMENT ONLY; no implementation is planned in this programme. Verify current Android Auto / Car App Library policy before starting.

## Why native
Android Auto lets apps in the *navigation* category show a template-based UI on the car head unit via the Car App Library. A PWA cannot do this. Browser limits also apply today (Web Serial for the ELM327, foreground-only sensors/GPS).

## Proposed shape
- Kotlin app, single module per layer: `obd` (ELM327 over Bluetooth Classic SPP via `BluetoothSocket` in a foreground service), `road` (recorder, storage, analytics), `nav` (routing client, guidance, traffic client), `car` (Car App Library `NavigationTemplate` screens), `ui` (phone UI).
- Storage: Room/SQLite mirroring the IndexedDB schema (`trips, chunks, noise, archive, archivedChunks, sources, profiles, segments, reports, register, media`) so backups/exports (schema 3, SHA-256 envelope) stay interchangeable with V1/V2.
- Core algorithms: do NOT re-implement independently. Options, in order of preference: (1) run the same `road/analytics.js` in an embedded JS engine (e.g. QuickJS) behind a thin bridge; (2) Kotlin port validated against `tests/shared/road-golden.json` and the shared fuel/routing fixtures to zero tolerance. Either way the shared golden fixtures are the acceptance test.
- Routing/traffic: the same self-hosted backend as the PWA (NAVIGATION.md, TRAFFIC.md); no API keys in the APK.
- Driver distraction: Android Auto templates restrict interaction; destination entry on the phone while parked or via voice; nothing from the reporting workflow is exposed on the head unit.
- Distribution: navigation-category apps need Google Play review; sideloaded/dev head-unit testing uses Android Auto's developer mode (verify current steps).

## Risks
Play policy for the navigation category; Bluetooth permission and background limits on current Android; keeping schemas in step with the PWA; OBD adapter behaviour differing between Web Serial and native sockets (verify on hardware: iCar2 sleeps after 30 min and wakes only by button).
