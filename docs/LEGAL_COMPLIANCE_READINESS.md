# AshenAI — Global privacy and legal readiness

**Status: implementation baseline; not legal certification or launch approval.**
**Repository:** AshenAI-Project/AshenAI
**Review baseline:** 25 December 2026
**Operator input confirmed:** individual project; Philippines selected as the jurisdiction for review; privacy-request contact supplied: xhykelshy@gmail.com.

## Changes in this pass
- Expanded the Privacy Notice with operator identity requirements, processing purposes, conditional lawful-basis language, recipient categories, international transfers, retention gaps, rights/request handling, cookies, children and incident response.
- Improved Terms with limited service-delivery rights for user content, AI-output cautions, privacy-rights preservation, consumer-rights carve-outs, fairer change/suspension language and a non-invented governing-law section.
- Kept legal-review notices. Removing them would create unjustified confidence while material facts remain unverified.

## Product facts reflected from current repository documentation
- Discord bot and same-origin authenticated dashboard; Discord OAuth/PKCE; opaque server-side sessions; CSRF-protected mutations.
- Provider credentials and OAuth tokens are documented as encrypted at rest.
- Personal dashboard inference uses the user's saved provider credential.
- Eligible Discord inference may use the operator-managed OpenRouter free-only fallback; dashboard inference does not.
- Dashboard daily usage aggregates are documented as retained up to 90 days; privacy controls include /retention, /reset, /revoke, /settings panel (for image and Great Sage voice credential management), /export, /privacy and /deletedata.
- Shared templates, characters, marketplace activity, moderation and installation metadata are processed.
- The public Privacy Notice now identifies the designated privacy-request email. The operator's verified legal name/address, complete verified subprocessor list, per-category retention schedule, age threshold and transfer-mechanism register remain to be confirmed. The operator must ensure the privacy inbox is monitored and requests are handled within applicable deadlines.

## Pseudonymous public operation
The project may present itself publicly as **AshenAI**, with **xykel** as a maintainer alias, without publishing the maintainer's personal home address or other private identity details on public project pages. The operator has confirmed an individual-project model and selected the Philippines for legal review. A privacy-request email, **xhykelshy@gmail.com**, has been designated for publication. This is a public-facing privacy choice, not legal anonymity. The alias must not be described as a company, registered entity, controller legal name or substitute for legally required disclosures. Keep private account, billing, identity-verification and recovery details out of public repositories and Discord channels. Where applicable law or a service provider requires verified identity, provide accurate information through the appropriate private channel. The designated private privacy-request channel is xhykelshy@gmail.com. Before the public Privacy Notice is final, verify whether a lawful service address, verified legal-name disclosure, DPO or representative details are required and establish a process to monitor and respond to requests sent to the designated privacy email. Do not route sensitive requests to public GitHub issues or Discord channels.

## Mandatory operator decisions before legal sign-off
1. The operator has confirmed an individual-project model and selected the Philippines for legal review. Privately verify the actual controller identity and establishment, then determine whether a legal-name disclosure, service address, DPO or local representative is legally required. The designated privacy-request email is xhykelshy@gmail.com; publish only disclosures required for users and keep non-required personal details private.
2. Confirm controller/processor roles for each data flow, including server administrators and shared-content/marketplace functions.
3. Inventory every enabled provider and infrastructure recipient: Discord, Wispbyte/hosting, OpenRouter, personal-key AI providers, image providers, TTS provider, telemetry/security tools, support and backups. Record data categories, countries, purpose, contract, retention, subprocessors and transfer mechanism.
4. Verify database tables, logs, backups, OAuth/session expiry, audit events, analytics and deletion cascade. Publish category-specific retention periods and implement missing expiry/deletion jobs.
5. Confirm cookie names, flags, lifetimes and whether analytics/third-party scripts are active. Gate non-essential tracking on consent where required.
6. Choose and technically enforce an age policy. Assess child-directed/known-child use, parental consent and age-assurance obligations in target markets.
7. Document lawful bases by purpose and jurisdiction; complete legitimate-interest assessments where relied upon; implement consent records and withdrawal where consent is used.
8. Implement and test request intake, identity verification, access/export, correction, deletion, objection/restriction, opt-out and complaint routing as applicable. Set response SLAs per law.
9. Complete cross-border transfer assessments and binding safeguards where required. Generic provider privacy policies are not a transfer mechanism.
10. Create a breach-response runbook with regulator/user notification decision trees and applicable deadlines.
11. Review marketplace IP/content moderation, reporting/appeals, illegal content handling, transparency and recommender/advertising obligations against platform laws, including the EU DSA where in scope.
12. Confirm consumer terms, refunds if monetized, pricing, renewal, suspension, complaint handling, governing law and dispute process before paid features launch.

## Philippines — conditional working-law assessment (not a jurisdiction finding)
The operator selected the Philippines as the jurisdiction for legal review and confirmed that AshenAI is operated as an individual project. This does not by itself establish the operator's legal establishment or determine the territorial scope of any statute. Do not state that Philippine law governs every AshenAI activity until those scope tests and the actual processing facts are verified.

If the operator is established in the Philippines, or the territorial-scope rules otherwise bring the relevant processing within the Data Privacy Act of 2012 (Republic Act No. 10173), assess the following before launch:
- Identify the personal information controller (PIC) and any personal information processors (PIPs); document the purpose and lawful basis for each processing activity. Do not rely on consent as a universal basis.
- Give the required transparency information, including the data collected, purposes, processing method, recipients, controller identity/contact, retention period and data-subject rights. The published notice must match the real system and provider contracts.
- Apply proportionality, legitimate purpose, transparency, security and retention limitation; implement appropriate organizational, physical and technical safeguards.
- Establish a workable process for access, correction, blocking/deletion, objection, portability where applicable, and complaints, subject to statutory conditions and exceptions.
- Assess cross-border disclosures and transfers, including accountability and appropriate contractual safeguards. NPC Advisory No. 2024-01 is a relevant official starting point, not a blanket approval for any transfer.
- Determine whether NPC registration or other compliance filings apply under the current NPC rules. Assess the PIC/PIP and Data Processing System (DPS) facts against each mandatory-registration trigger, including employee count, sensitive personal information volume, risk to data-subject rights and freedoms, and government-entity status. Separately assess whether any DPS processes personal or sensitive personal information involving automated decision-making or profiling; NPC Circular No. 2022-04 treats that category as mandatorily registrable. If the DPS is not subject to mandatory registration and the PIC/PIP does not elect voluntary registration, verify and complete the prescribed sworn declaration and undertaking rather than assuming an informal exemption. Record the evidence and the applicable route; do not claim registration, exemption or compliance until verified.
- Assess breach notification duties and deadlines under the Act, IRR and current NPC issuances; maintain an incident decision and evidence log.
- Confirm whether the individual operator is the personal information controller (PIC), a personal information processor (PIP), or both for each relevant activity. NPC guidance states that an individual PIC or PIP is a de facto Data Protection Officer (DPO). If that applies, document the operator's de facto DPO role, responsibilities, independence, resources, incident-escalation process and a suitable dedicated/public contact channel; keep any non-required private identity details out of public project pages. Do not treat the supplied privacy-request inbox as proof that all NPC DPO contact requirements are met.

The Implementing Rules and Regulations recognize specific lawful criteria beyond consent, including contract necessity, legal obligation, vital interests, public order/safety and legitimate interests, subject to their conditions. Record the chosen basis per purpose and do not describe a generic list as proof that a particular use is lawful.

Separately, assess Republic Act No. 11967 (Internet Transactions Act) only if AshenAI's actual activity falls within its covered internet transactions and the relevant territorial/market-contact rules. A free Discord bot or ordinary online presence is not automatically a covered online merchant/platform transaction. Reassess before introducing paid subscriptions, marketplace sales, commissions or other covered consumer transactions.



**Registration caution:** NPC registration is a separate transparency/oversight obligation where its criteria apply; the NPC expressly states that registration does not constitute endorsement, clearance or confirmation that processing is lawful. Determine registration applicability from the current NPC rules and facts; do not claim registration or display an NPC seal unless actually registered and entitled to do so.

## Applicability approach
Do not claim every law applies everywhere. Determine territorial scope, establishment, offering/monitoring, thresholds, exemptions and service role first. Assess at minimum:
- Philippines Data Privacy Act and NPC issuances for the operator and covered processing.
- EU GDPR and UK GDPR where territorial scope is met, including Article 3, transparency, lawful bases, rights and Chapter V transfers.
- California CCPA as amended by CPRA only if statutory scope and thresholds are met.
- US COPPA if the service is directed to children under 13 or has actual knowledge it collects their personal information.
- Brazil LGPD, Canada PIPEDA/provincial laws, Singapore PDPA, Australia Privacy Act and other national/state regimes when their scope tests are met.
- EU DSA and AI-specific rules only after assessing service classification, establishment/targeting, role, scale and relevant commencement dates.

## Acceptance criteria
- Public claims match implementation and provider contracts.
- Every processor/subprocessor and international data flow is documented.
- Rights requests are tested end-to-end, including deletion propagation and exceptions.
- Retention periods are enforced, not merely promised.
- Consent and cookie controls are technically enforced where required.
- Operator identity/contact and governing law are completed and counsel-approved.
- Automated tests cover published claims and privacy controls.
- Qualified counsel in the operator's home jurisdiction and key target markets signs off before public launch or monetization.

## Official research starting points
- Philippines Data Privacy Act of 2012 (RA 10173), National Privacy Commission: https://privacy.gov.ph/Data-Privacy-Act/
- Philippines DPA Implementing Rules and Regulations: https://privacy.gov.ph/wp-content/uploads/2023/06/IRR_RA-10173-as-amended.pdf
- NPC FAQs on registration and compliance (updated 05 January 2026): https://privacy.gov.ph/pips-and-pics/faqs/
- NPC guidance on appointing a DPO (individual PIC/PIP is a de facto DPO): https://privacy.gov.ph/appointing-a-data-protection-officer/
- NPC Circular No. 2022-04 (mandatory DPS registration, including automated decision-making/profiling, and sworn declaration route): https://privacy.gov.ph/wp-content/uploads/2023/05/Circular-2022-04.pdf
- NPC official statement on registration: registration is not an endorsement, clearance or confirmation that processing is lawful: https://privacy.gov.ph/official-statement-of-the-national-privacy-commission-as-to-the-nature-of-registration-its-jurisdiction-and-official-position/
- NPC Circular No. 2023-04, Guidelines on Consent and privacy notices: https://privacy.gov.ph/wp-content/uploads/2023/11/NPC-Circular-No.-2023-04_Guidelines-on-Consent_07Nov2023.pdf
- Philippines Internet Transactions Act of 2023 (RA 11967): https://lawphil.net/statutes/repacts/ra2023/ra_11967_2023.html
- Philippines NPC Advisory 2024-01, model clauses for cross-border transfers: https://privacy.gov.ph/wp-content/uploads/2024/06/Published-NPC-Advisory-No.-2024-01-Contractual-Clauses-for-Cross-Border-Transfers_30May24.pdf
- GDPR Regulation (EU) 2016/679: https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng
- California Attorney General, CCPA: https://oag.ca.gov/privacy/ccpa
- US FTC COPPA resources: https://www.ftc.gov/business-guidance/privacy-security/childrens-privacy
- UK ICO right to be informed: https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/individual-rights/individual-rights/right-to-be-informed/
- Brazil ANPD: https://www.gov.br/anpd/pt-br
- Canada OPC: https://www.priv.gc.ca/
- Singapore PDPC: https://www.pdpc.gov.sg/
