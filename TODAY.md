# WardWatch working demo • 16 December 2026

Today’s acceptance test is a browser on this PC. One resident files a photo report. A second resident finds it nearby and supports it. Refreshing must preserve the report and count. No paid service, external messages, AI claims or deployment.

## Known blockers
Docker was stopped. The ordinary server requires hosted sign-in and a photo directory. The upload quota can fill with abandoned drafts. The previous dependency advisory remains a release blocker until verified separately. Use synthetic content only.

## Order and ownership
1. Local service (1–2 hours estimated). Add scripts/local_demo.py and focused tests. Launch a separate development-only FastAPI instance on 127.0.0.1:8091 using the existing local wardwatch_test database, dedicated demo photo directory and two deterministic citizen accounts. Check local database before provisioning. Refuse hosted settings. Keep the normal app unchanged. Limit this instance to the expected host and origin. Confirm profiles and real report operations.
2. Demo entry (1 hour). In IdentityPanel, detect client-config demo mode and present two labelled local users. Use the existing profile and reporting components. Switching must clear the previous draft. Verify selection, switching and normal configuration with component tests.
3. Reporting experience (1–2 hours). In ReportingPanel add demo-only sample coordinates and a generated sample image so no private photo is needed. Let members open saved evidence on demand. Test sample submission and image cleanup. Keep manual entry and existing retry logic.
4. Integration (1 hour). Start Docker Desktop and the pinned Compose database. Verify schema, build web assets, run Python and browser-component checks, exercise create, nearby, support, reload and image read against the live service. Document the start command, stop command and limitations. Record each upgrade with local time and confidence. Recheck only the new batch once.

## Shared contract
GET /api/v1/client-config returns configured false, demo true and residents (array of label and token strings) only on the separate demo instance. Pass the selected token to the existing API client. ReportingPanel accepts optional demo boolean. Use 12.9716, 77.5946 for sample searches and reports. Tokens last for this local process. Anyone on this PC can use both demo identities.

## Recovery and scope
Stop with Ctrl+C. Leave the database volume and user files intact. Normal startup must never expose demo accounts. If Docker fails, diagnose it before declaring persistence functional. Supabase, AI analysis, reviewer decisions and public hosting stay outside this milestone.

## Revised priority • Recruiter walkthrough
The following replaces the two-resident-only acceptance test above. Keep the conventional app separate and implement this in the local demo. Use a schematic, clickable neighbourhood map labelled as illustrative. Project points into a fixed Bengaluru area. Distances must come from actual database geography.
1. Map and duplicate check (2 hours). On marker selection show detail. On map pick or category change fetch active same-category matches within 150 metres, sorted by distance. Block submission until the check succeeds. Offer support or explicit separate submission before photo upload. Verify a near hit, far miss and real count.
2. Progress (2 hours). In demo mode a supporting resident can simulate acknowledgement, work and repair. Require after evidence and a different supporting resident to confirm. Store changes and times in the database. Verify skipped transitions fail and reload preserves state.
3. Dashboard (1 hour). Count active and resolved reports, compute mean time from creation to first acknowledgement. Use no invented metrics. Seed a few labelled synthetic issues once, with an illustrative before and after image. Validate against live database and browser.
4. Run the full checks and recheck pending batches in order. No AI, public service, map provider or complex administrator workflow.
