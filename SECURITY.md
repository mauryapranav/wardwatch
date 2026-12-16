# Current security gate

Do not deploy the rebuild or the legacy hackathon services yet.

On 26 October 2026, `uv run --locked pip-audit --progress-spinner off` found
**CVE-2026-114603** in `opentelemetry-api 1.44.0`. Its fix is 1.45.1, but the
installed ADK 2.13.0 package requires OpenTelemetry API/SDK <=1.44.

This is an unresolved dependency gate. No advisory is ignored, and no unsupported
dependency override is used. Local offline tests/imports may continue. The new app
must not expose ADK's generic server or ingest untrusted tracing headers; deployment
requires a compatible patched ADK dependency set and a passing advisory scan.
An absence of a demonstrated attack on the application is not a fixed package.

References:

- [OpenTelemetry fixed release](https://github.com/open-telemetry/opentelemetry-python/releases/tag/v1.45.1)
- [Upstream advisory](https://github.com/open-telemetry/opentelemetry-python/security/advisories/GHSA-xcq7-p3pf-p88h)

The legacy Firebase rules and cloud resources retain the findings from the audit.
Removing local deployment targets does not update previously deployed resources.
