# KLIVAS — Regional privacy / cookies matrix

Version: 2026-11-26. Operational product guidance, not legal advice. Live HTML: `/legal/regions`.

## Design rule
Build to the **strictest applicable baseline** (EU ePrivacy opt-in for non-essential), then add US opt-out / GPC / “Do Not Sell or Share” surfaces.

## EU / EEA / UK
- **Laws:** GDPR + ePrivacy Art. 5(3); UK GDPR + PECR.
- **Cookies:** prior consent for non-essential; reject as easy as accept; necessary (session/CSRF/oauth) exempt.
- **Core processing basis:** contract Art. 6(1)(b), not a pre-OAuth marketing checkbox.
- **Rights:** access, erase, portability, objection; complaint to DPA (PL: UODO).

## United States (state patchwork)
No federal cookie opt-in. Typical obligations: notice, access/delete, opt-out of sale/share/targeted advertising, honor **GPC** where required (CA/CO/CT/MT/TX/… growing list). CPRA also: correct, limit sensitive PI.

KLIVAS MVP: no ad pixels; DNS link on `/account`; GPC → `gpc_opt_out` consent record.

## Other
Canada PIPEDA, Brazil LGPD, Switzerland nFADP — covered by same transparency + rights endpoints.

## Product surfaces
`/privacy`, `/terms`, `/legal/regions`, cookie notice (`consent.js`), `/account` export/delete, audit log.
