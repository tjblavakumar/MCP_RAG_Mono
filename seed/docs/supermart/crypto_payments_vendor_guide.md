# SuperMart Crypto Payments Vendor Guide

## 1. Approved vendor and onboarding

SuperMart accepts cryptocurrency payments through one approved vendor, Coinbase Commerce. The vendor is risk tier 2. Onboarding needs a completed vendor security questionnaire, a signed data processing agreement and an Information Security review of the integration design. No other crypto payment vendor may be used without a new review.

## 2. Integration requirements

- API keys are stored in the secrets vault and never in source code or test fixtures.
- Webhook calls from the vendor are verified with the HMAC signature before any processing.
- Every payment creation call carries an idempotency key.
- A payment window is 15 minutes. After that the charge expires and the customer must start again.
- Received crypto is converted to USD automatically. SuperMart does not hold crypto balances.
- Supported assets are BTC and ETH.
- The customer pays by scanning a QR code in the checkout flow.
- Any third-party crypto or signing library used for the integration follows the Payments Security Standard (pinned versions, dependency scan).

## 3. Incident handling and vendor service levels

The vendor service level is 99.9 percent monthly availability. Suspected key exposure or a failed signature spike is reported to the Information Security on-call role immediately, and the affected key is rotated within 24 hours. The vendor relationship is reviewed every six months by the Payments Product Owner and the Architect. Contacts are roles only: Payments Product Owner, Architect, Information Security on-call.
