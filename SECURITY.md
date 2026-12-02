# Security Policy

## Local-First Security Model
SiftFlow runs 100% locally on your machine:
- **Zero telemetry or external network calls**: No analytics, no crash reporters, no cloud sync.
- **Bound to localhost by default**: `siftflow ui` binds exclusively to `127.0.0.1` unless explicitly overridden.
- **Safe Dry-Run & Rollback**: Rules can be simulated before touching disk, and executed batches are logged in SQLite for one-click undo.
- **Content Scanning Cap**: `content_contains` rules skip files larger than 2 MB to prevent memory exhaustion.

## Reporting a Vulnerability
If you discover a security issue (e.g., path traversal in template expansion or unsafe symlink handling), please report it privately via GitHub Security Advisories or open a confidential issue rather than posting exploit details publicly. We aim to acknowledge reports within 48 hours.
