# FinAgent identity evidence — working draft

This matrix separates implementation and synthetic checks from external acceptance. It is not a production identity or security assessment. Candidate revision and exact CI results must be recorded after the current run finishes.

| Mode | Implemented / local evidence | External verification and outstanding work |
|---|---|---|
| Password | Local synthetic supervisor and analyst sign-in were exercised in the local portal. Frontend authentication tests passed locally; these tests also cover mocked provider configurations. | Institutional account lifecycle, password policy and production deployment approval are not established. |
| Authenticator (TOTP) | A synthetic supervisor enrolled and verified an authenticator in the local portal, and supervisor document reviews were recorded. The QR setup and MFA paths remain subject to candidate CI and review. | Independent security assessment, production secrets management and institutional policy acceptance remain open. |
| Google | Sign-in implementation and mocked tests exist; the local portal previously displayed Google sign-in unavailable. | Current live-provider configuration and end-to-end provider acceptance have not been demonstrated in this work. |
| Passkey | Implementation and frontend proxy tests exist; 18 proxy tests passed locally on the candidate tree. | A complete external authenticator and production-browser acceptance is not established by proxy tests. |
| Microsoft Entra | An authorization-code flow and documented synthetic/offline tests exist. | The project's Entra runbook states that real tenant login, Conditional Access and MFA acceptance remain open. |

Source: `docs/operations/entra-web-signin.md`, current repository tests and the local synthetic workflow observed in this chat. No passwords, authentication codes, setup keys or session tokens belong in evidence.
