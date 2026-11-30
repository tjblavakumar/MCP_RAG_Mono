# SuperMart Payments Security Standard (Payments Security Policy PSP-01)

## 1. Purpose and scope

This standard applies to every SuperMart payment service, including cryptocurrency payment options (for example the PAY-109 class of work). It is owned by the Information Security team and reviewed every 12 months.

### Definitions

- **Third-party library**: any package or module that SuperMart does not write and that is added to a payment service build.
- **Crypto or signing library**: a third-party library that performs encryption, hashing for security purposes, key handling, token signing or signature verification.
- **High or critical finding**: a vulnerability rated high or critical by the dependency scanner, or any finding the Information Security team classifies at that level.

## 2. Third-party crypto and signing libraries

Third-party cryptographic and signing libraries are a supply-chain risk. The following requirements apply to all payment services.

- **REQ-2.1** Every third-party cryptographic or signing library must be pinned to an exact version in requirements.txt (or the language equivalent) together with package hashes. Version ranges and unpinned dependencies are not allowed.
- **REQ-2.2** Every build must run a dependency scan. A release is blocked while any high or critical finding is open on a crypto or signing library.
- **REQ-2.3** Only libraries from the SuperMart approved list may be used for cryptography and signing.
- **REQ-2.4** A software bill of materials (SBOM) is attached to each release.
- **REQ-2.5** Upgrades or replacement of these libraries need an Architect review before merge.

## 3. Keys, secrets and test fixtures

- **REQ-3.1** No hard-coded keys, wallet keys or credentials in source code or in test fixtures.
- **REQ-3.2** Secrets are stored in the secrets vault and rotated every 90 days.
- **REQ-3.3** Inbound webhook signatures are verified before the payload is processed.
- **REQ-3.4** All payment traffic uses TLS 1.2 or higher.

## 4. Release gates and exceptions

A payment service release needs all of the following:

- Unit and integration tests pass.
- Static analysis (SAST) and the dependency scan show no open high or critical findings.
- The CI/CD record for the build is attached to the Jira story.

Exceptions need written approval from the Architect and Information Security. An exception lasts at most 30 days and is recorded in the story.
