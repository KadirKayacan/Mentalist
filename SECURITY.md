# Security policy

Mentalist only queries publicly visible profile pages and APIs. It does not
authenticate, scrape private data, or store credentials.

## Reporting a vulnerability

Please open a private security advisory on the repository (or email the
maintainer if the repository is private). Include:

- affected version (`mentalist --version`),
- a minimal reproduction,
- impact assessment.

Do not include real personal data, cookies or API tokens in reports.

## Scope

In scope:

- code execution or injection vulnerabilities,
- unsafe handling of configuration/proxy input,
- cache or report files exposing sensitive local data,
- TLS verification bypasses.

Out of scope:

- rate limiting or blocks applied by third-party sites,
- detection gaps on sites that deliberately hide profiles from automation,
- results caused by intentionally forged DNS/proxy setups.
