# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it privately:

- Use GitHub's private vulnerability reporting on this repository (Security tab → Report a vulnerability), or
- email uttamkumar9234567@gmail.com with the subject "PatchProof security".

Include the PatchProof version (`patchproof --version`), the steps to reproduce, and what an attacker could do. You can expect an acknowledgement within 7 days.

## What is in scope

- Ways for a diff, a patch, a test file, or a repository's Git config to run code on the reviewer's machine, or to reach the network from a test run.
- Ways to read files outside the container, or to write outside the temporary workspace.
- Secrets that PatchProof prints or saves in a report and that it should have redacted.

## Known limits (not treated as vulnerabilities by themselves)

These are documented in the README:

- A patch can fake test results from inside the test run. PatchProof cross-checks the results, but this cannot be fully prevented.
- Containers reduce risk but do not make hostile code completely safe.
- Access to Docker is effectively root on the host unless Docker runs rootless.
- Secret redaction is pattern-based and best-effort.
- Dependencies of the original commit are installed with network access, and that install runs the repository's build code.

## Supported versions

Only the latest release on the `main` branch is supported.
