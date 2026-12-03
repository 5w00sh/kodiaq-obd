# Future capability: Parking Intelligence (recorded for prioritisation)

Status: RECORDED ONLY. No implementation, external service registration, expenditure or deployment is authorised. It must not interrupt v6.7.5b or delay the refined v6.8.0 GUI.

## Objective
Help motorists understand possible parking restrictions, avoid unnecessary parking costs and manage parking sessions. Advisory only: the motorist must always check the roadside signs.

## To investigate
1. Automatic parking detection from the phone and vehicle measurements (engine off, ignition state, motion, adapter loss, Bluetooth, activity). Stopping the engine never means the vehicle is legally parked.
2. Residents' permit zones; time-dependent restrictions; maximum stay and no-return periods; paid parking and session expiry; loading bays and restricted areas; temporary restrictions and suspensions.
3. Personal permit management and expiry reminders; a private last-parked location; optional countdown notifications; parking expenditure and total ownership cost.

## Data sources to assess
Traffic Regulation Orders (local authority publications and the national digital TRO programme), local authority open data, OpenStreetMap parking tags, and licensed providers. For each: coverage, freshness, positional accuracy, licence and attribution terms, operating cost, and international scalability. Keep **zone-level** information (a permit zone, a controlled parking zone) strictly apart from **individual bay or kerbside** restrictions, and show which one an observation rests on.

## Principles
- Missing restriction data is never permission to park: say "no restriction data here", never "you can park".
- Uncertainty is shown: GPS error, opposite sides of a road with different rules, temporary suspensions, incomplete or stale datasets, and the data date.
- Permits, sessions, history and parked locations are local and private by default; no account, no upload. Any external lookup must not send a precise location without explicit consent and is a separate security and privacy decision.
- Few notifications: none repeated for familiar places; reminders only for sessions and permits the motorist set up; no artificial urgency.
- Appears inside the existing five screens (for example Car for permits, Journeys for a stop, Home for an active countdown). No new primary tab.
- The Android web app cannot reliably notify when closed. Investigate the native Android requirements (foreground service or exact alarms, notification permission, battery optimisation, background location policy, Play Store review) before promising any closed-app reminder.

## Dependencies
Journey recorder and recovery (v6.7.5b), the five-screen GUI (v6.8.0), the privacy and complete-backup framework (permit and session data must join the backup contract), and the native-service decision.
