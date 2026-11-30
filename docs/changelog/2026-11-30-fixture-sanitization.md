# 2026-11-30 — Fixture credential sanitization

GitHub rejected the unpublished source-consolidation commit because two imported
HTML test pages contained AWS credential patterns. Their bytes matched upstream;
that provenance did not make the credential material safe to publish. No detected
credential was exercised, and its activity or ownership was not established.

Both fixtures now contain minimal HTML with their complete original Recipe JSON-LD.
Unrelated authentication, advertising and page-application configuration is gone.
The original 47-file fixture inventory and SHA pin are unchanged. A separately
pinned [sanitization manifest](../../upstream/mealie/sanitized-fixtures.json)
authorizes exactly these two replacements and records original/replacement blob
IDs. All other fixtures and the 639-file backend contract remain unchanged.

## Validation

- Root suite: 179 tests, 170 passed, 9 skipped.
- Working-tree limited pattern scan: zero findings. The original rejected tree
  produced seven access-key pattern occurrences confined to these two pages;
  scanner output did not disclose matching values.
- Complete Recipe nodes match fingerprints of the original upstream nodes.
- Offline parsing in the cached Mealie image passed: Detroit pizza retains eight
  ingredients, five steps and twelve keywords; noodles retains ten ingredients,
  six steps and twelve keywords.
- All 47 fixtures, including 18 ZIPs, match the merged approved inventory, and
  source packaging includes the sanitization provenance.

No full UI build or production deployment was required for this fixture-only fix.
Owned test directories and containers were cleaned. Shared caches and historical
Git objects were retained; no history was purged merely for cleanup.

The user authorized replacing the single rejected unpublished commit and retrying
a normal push. Push protection must not be bypassed, and a force-push is not part
of this remediation. This record does not itself assert the remote push outcome.

See [source integrity](../architecture/source-layout.md) and
[publication checks](../operations/developer-workflow.md#check-source-before-publishing).
