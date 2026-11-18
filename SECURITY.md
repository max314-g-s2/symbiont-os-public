# Security policy

SymbiontOS is an appliance whose purpose is to keep data under the owner's control, so security
reports are welcome and handled with priority.

## Reporting a vulnerability

Please report vulnerabilities privately. Do not open a public issue.

- Email: **TBD (Max)**: the reporting address will be published here before the first release.
- Once the repository is public, GitHub's private vulnerability reporting ("Report a
  vulnerability" under the Security tab) can be used as well.

Please include the SymbiontOS version or commit, the affected component (installer, Console,
Companion, air-gap toggle, Library), steps to reproduce, and the impact you observed. Remove
passwords, keys, the engine API key and any personal documents from logs before sending them.

## Scope

In scope: the code in this repository: `bootstrap.sh`, the installer and its templates, `verify/`,
the Symbiont Console, the Symbiont Companion, and the configuration SymbiontOS writes on the box.

Out of scope: vulnerabilities in upstream components (Open WebUI, llama.cpp, Docling, SearXNG,
Ubuntu packages and the others listed in [THIRD_PARTY.md](THIRD_PARTY.md)). Please report those
to the upstream project. If SymbiontOS configures an upstream component insecurely, that is in
scope.

## Supported versions

There is no release yet. Once v0.1.0 is published, security fixes target the latest release.

## Security model

What SymbiontOS guarantees and what it does not is documented in `docs/security-model.md`
(written before the first release).
