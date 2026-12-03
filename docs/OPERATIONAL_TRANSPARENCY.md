# Permanent requirement: complete operational transparency

Status: RECORDED (permanent requirement for V1, V2 and the v6.8.0 GUI). Not implemented as a registry yet. This file lives in the V1 repository; the V2 repository has not been touched and must adopt the same requirement when it is next authorised. No production deployment is authorised by this document.

**Principle.** Kodiaq Intelligence never hides an operational problem, a degraded function, a missing measurement or an uncertainty. Minimalism governs presentation, not the availability of information. The motorist can always find out what the app is doing, what it knows, what it does not know, and why. Where the cause has not been established the message says so.

## 1. Status registry (to build)
One registry, one record per status code, used by every screen and every intelligence level (Motorist, Insight, Engineer):

| field | meaning |
|---|---|
| `code` | unique, stable identifier (for example `ADAPTER.LINK.LOST`); also the internationalisation key |
| `message` | the exact user-facing sentence, from a message catalogue keyed by `code` (no hard-coded strings in screens) |
| `severity` / colour | semantic: ok, info, attention, fault, unknown; always paired with an icon or word (never colour alone) |
| `subsystem` | which subsystem it belongs to (below) |
| `state` | the subsystem's current operating state |
| `reason` | the observed reason, or the literal text "cause not established" |
| `since`, `duration` | timestamp of the transition and elapsed time |
| `freshness` | age of the measurement behind it |
| `impact` | what does and does not work as a result |
| `recovery` | what the app is doing automatically (for example "retrying in 20 s, attempt 3") |
| `action` | what the motorist should do, or "none needed" |
| `details` | expandable technical evidence (counters, last error text, timings), available at every level on demand |

Messages are built from observed evidence (a counter, an error name, a timestamp), never from a guess.

## 2. Independent subsystems
Each has its own status; none is merged into a single health light: Bluetooth availability; Bluetooth permissions; adapter discovery; adapter connection; ECU communication; measurement freshness; GPS acquisition; motion-sensor acquisition; journey recording; road recording; fuel measurement; storage and persistence; backup and recovery; external services; offline availability; vehicle condition; application updates; analytical confidence; privacy protection. A summary may list the subsystems that need attention, but it must name them.

## 3. Message rules
Forbidden: "Something went wrong", "Error", "Limited functionality", an amber "Connected" with no explanation, "Healthy" when measurements are insufficient. Required: say what happened and what it means for the motorist. Reference wording: "Bluetooth connected: ECU not responding." "Connection lost: automatic reconnection in progress." "Phone-only recording active: engine measurements unavailable." "GPS signal lost: location recording paused." "Storage full: new measurements cannot be saved." "Forecast unavailable: insufficient historical evidence." Simulated conditions are always identified as simulated. Unknown stays "unknown", never zero, never healthy.

## 4. Three levels of disclosure
1. a concise status, visible immediately; 2. a plain-language explanation and the recommended action; 3. the full technical evidence on demand. Important operational failures are visible in every intelligence level; the motorist never needs Engineer mode to learn that something is wrong.

## 5. System Activity Log
A private, chronological log of meaningful transitions: connection events, recording interruptions, recovery, storage problems, application errors. Each entry: timestamp, event code, cause (or "not established"), affected functionality, recovery outcome. Repetitive events are collapsed (counted, not repeated). Search, filtering, configurable retention. Safe diagnostic export that excludes credentials, Bluetooth addresses, private locations, speed history and anything identifying (enforced by the same detectors as `tools/privacy_audit.py`, tested). The log is local, included in the complete backup, and never uploaded.

## 6. Verification (required for the registry)
A documented status catalogue; a test for every reachable state and transition; stale information never shown as current; contradictory states impossible to display together (a test enumerates pairs); text, colour and real subsystem behaviour checked against each other; unknown conditions remain unknown; simulated conditions identified as simulated; message identifiers are i18n-ready; no raw strings in screen code (a static check).

## 7. Review of the v6.7.5 connectivity messages against these principles (read-only review)
Evidence: `index.html` `setStatus` calls, `road/connection.js` `text()`, the journey line `jrInfoUi`.

| # | finding | principle |
|---|---|---|
| 1 | One line (`#status`) carries adapter, ECU and trip state together ("Connected · trip running"). | independent subsystems |
| 2 | "Adapter connected — waiting for vehicle data" is correct and amber, but gives no reason ("ignition off or ECU silent: not established"), no duration and no recovery description. | reason, duration, recovery |
| 3 | "Connection lost", "Not connected", "Stopped", "Automatic connection is off" do not say why, whether reconnection is happening and how soon, or that a journey is still being recorded from the phone. | exact messages, impact |
| 4 | "Connection lost — reconnecting" is good but omits the attempt count and next-attempt time that the manager already knows (`counts`, backoff). | recovery activity |
| 5 | "saving is struggling: back up soon" is vague. The journal knows whether it is retrying (`persist: retrying`) or full (`persist: full`), how many buckets are held and the error name. | exact messages, evidence |
| 6 | GPS state exists separately, but a GPS loss during a journey does not say "location recording paused" or that distance for that time is unknown. | impact |
| 7 | "Recording a journey: x km · phone only · adapter not connected" is good (separate line, coverage stated) but has no freshness and no reason for phone-only. | freshness, reason |
| 8 | A link that hangs silently shows "waiting for vehicle data"; the app cannot tell a hung link from an ignition-off ECU and should say "cause not established". | unknown stays unknown |
| 9 | Messages are literals scattered through `index.html`; no codes; not i18n-ready. | message identifiers |
| 10 | Simulated adapter: the red SIMULATED banner exists and is tested. | simulated is identified (met) |
| 11 | Stale tiles show "–" rather than the last value (met); the ECU TTL and freshness windows are numbers the status text does not report. | freshness |
| 12 | "Healthy" is not claimed anywhere in the connectivity messages (met); analytical-confidence and vehicle-condition messages were not part of this review. | no false health |
| 13 | There is no System Activity Log. The adapter log (`#log`) is a developer text area, unfiltered and unsearchable, and may contain adapter replies; it must not be exported as is. | activity log, safe export |

None of this is fixed in v6.7.5b (the instruction is to review, not to change code during verification). The smallest safe step is to give each existing message a code and a catalogue entry without changing its wording, then add the missing fields, then the log; that is a v6.8.0-era work item and a prerequisite for the GUI states in docs/V6.8.0_GUI_REQUIREMENTS.md.
