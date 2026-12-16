#!/usr/bin/env bash
# The old command published fake HTML and inconsistent Firebase targets.
# Deliberately stop before invoking any cloud CLI during the rebuild.
set -euo pipefail
printf '%s\n' 'Deployment disabled: the legacy hackathon targets are retired.' >&2
printf '%s\n' 'Read README.md and UPGRADE_LOG.md. No cloud resources were changed.' >&2
exit 64
