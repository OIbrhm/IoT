# ADR-011: Security and privacy baseline

- **Status:** Proposed (draft)
- **Date:** 2026-11-17

## Context
The system handles **health data**, which is special category data under **UK GDPR Article 9**. Threats include eavesdropping on radio links, spoofed commands to the motors, and unauthorised access to sessions.

## Decision
1. **BLE:** LE Secure Connections pairing and bonding; encrypted, authenticated characteristics.
2. **ESP-NOW:** encrypted peer links (local master keys).
3. **API:** HTTPS; JWT authentication; **athlete** and **coach** roles; **explicit, revocable share grants** enforced in PostgreSQL row-level security.
4. **Data minimisation:** no video stored or committed; only pose landmarks.
5. **Repo visibility** is decided by the author only; private until submission.
6. **Report:** a STRIDE threat-model table and an Article 9 discussion (consent, minimisation, retention).

## Consequences
- Encryption adds a 4-byte MIC per BLE packet (small bandwidth cost; see the bandwidth lesson).
- Cloud deployment remains a stretch goal; sharing is demonstrated locally.

## Alternatives considered
- Unencrypted development links: easier debugging, but indefensible for health data.
