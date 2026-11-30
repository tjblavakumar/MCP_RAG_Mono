# Demo document seed

`python -m seed.seed_kb` (run inside the `mcp_server` container, or locally with the server on port 8001) loads:

| Name in the knowledge base | Source |
|---|---|
| FFIEC IT Handbook - Information Security (2016) | `docs/ffiec/ffiec_information_security.pdf`, public US-government document. Provenance, sha256 and page count are in `docs/ffiec/MANIFEST.json`. |
| SuperMart Payments Security Standard (Payments Security Policy PSP-01) | Built at seed time from `docs/supermart/payments_security_standard.md` (fictional). |
| SuperMart Crypto Payments Vendor Guide | Built at seed time from `docs/supermart/crypto_payments_vendor_guide.md` (fictional). |

The seed reads local files only. ffiec.gov answers automated requests with a CAPTCHA (HTTP 403), so the FFIEC booklet is
vendored: it was downloaded in a browser from the official page on ithandbook.ffiec.gov and committed with its manifest.

Re-running the seed skips documents that already exist (by name). To start from an empty knowledge base, stop the
server and delete its `chroma/`, `metadata.json` and `uploads/` data, then start it and seed again.

Exit codes: 0 ok (prints `SEED_OK docs=<n> chunks=<m>`), 2 server unreachable, 3 an ingest failed or the server stopped
responding during ingest.
