# Trivy automatic remediation report

Secret values and source-code excerpts are intentionally excluded.

## Summary

- Dependency vulnerabilities: 75
- Misconfigurations: 4
- Secret findings: 0
- Automatic corrections applied: 27

## Corrections applied

- Updated Python dependency PyJWT to 2.14.0 in requirements.txt
- Updated Python dependency PyJWT to 2.13.0 in requirements.txt
- Updated Python dependency PyJWT to 2.14.0 in requirements.txt
- Updated Python dependency PyJWT to 2.15.0 in requirements.txt
- Updated Python dependency PyJWT to 2.14.0 in requirements.txt
- Updated Python dependency PyJWT to 2.15.0 in requirements.txt
- Updated Python dependency PyJWT to 2.13.0 in requirements.txt
- Updated Python dependency aiohttp to 3.14.3 in requirements.txt
- Updated Python dependency aiohttp to 3.14.4 in requirements.txt
- Updated Python dependency aiohttp to 3.14.0 in requirements.txt
- Updated Python dependency aiohttp to 3.14.1 in requirements.txt
- Updated Python dependency aiohttp to 3.14.2 in requirements.txt
- Updated Python dependency aiohttp to 3.14.4 in requirements.txt
- Updated Python dependency aiohttp to 3.14.0 in requirements.txt
- Updated Python dependency aiohttp to 3.14.1 in requirements.txt
- Updated Python dependency cryptography to 49.0.0 in requirements.txt
- Updated Python dependency cryptography to 48.0.1 in requirements.txt
- Updated Python dependency cryptography to 49.0.0 in requirements.txt
- Updated Python dependency paramiko to 3.4.0 in requirements.txt
- Updated Python dependency paramiko to 5.0.0 in requirements.txt
- Updated Python dependency pymongo to 4.18.3 in requirements.txt
- Updated Python dependency pymongo to 4.18.2 in requirements.txt
- Updated Python dependency pymongo to 4.6.3 in requirements.txt
- Updated Python dependency pymongo to 4.18.1 in requirements.txt
- Updated Python dependency pymongo to 4.18.2 in requirements.txt
- Updated Python dependency pymongo to 4.18.3 in requirements.txt
- Fixed DS-0009 in Dockerfile, line 55: WORKDIR . → WORKDIR /

## Dependency vulnerabilities

- **CVE-2026-15307** — Django: 4.2.30 → 5.2.17, 6.0.8 (HIGH); adminui/requirements.txt
- **CVE-2026-114582** — Django: 4.2.30 → 5.2.19, 6.0.10, 6.1.3 (MEDIUM); adminui/requirements.txt
- **CVE-2026-15830** — Django: 4.2.30 → 5.2.17, 6.0.8, 6.1.1 (MEDIUM); adminui/requirements.txt
- **CVE-2026-53877** — Django: 4.2.30 → 5.2.16, 6.0.7 (MEDIUM); adminui/requirements.txt
- **CVE-2026-53878** — Django: 4.2.30 → 5.2.16, 6.0.7 (MEDIUM); adminui/requirements.txt
- **CVE-2026-77050** — Django: 4.2.30 → 5.2.18, 6.0.9, 6.1.2 (MEDIUM); adminui/requirements.txt
- **CVE-2026-84429** — Django: 4.2.30 → 5.2.18, 6.0.9, 6.1.2 (MEDIUM); adminui/requirements.txt
- **CVE-2026-87890** — Django: 4.2.30 → 5.2.18, 6.0.9, 6.1.2 (MEDIUM); adminui/requirements.txt
- **CVE-2026-87975** — Django: 4.2.30 → 5.2.18, 6.0.9, 6.1.2 (MEDIUM); adminui/requirements.txt
- **CVE-2026-113593** — Django: 4.2.30 → 5.2.19, 6.0.10, 6.1.3 (LOW); adminui/requirements.txt
- **CVE-2026-48587** — Django: 4.2.30 → 5.2.15, 6.0.6 (LOW); adminui/requirements.txt
- **CVE-2026-48588** — Django: 4.2.30 → 5.2.16, 6.0.7 (LOW); adminui/requirements.txt
- **CVE-2026-6873** — Django: 4.2.30 → 5.2.15, 6.0.6 (LOW); adminui/requirements.txt
- **CVE-2026-8404** — Django: 4.2.30 → 5.2.15, 6.0.6 (LOW); adminui/requirements.txt
- **CVE-2026-102268** — PyJWT: 2.12.0 → 2.14.0 (CRITICAL); adminui/requirements.txt
- **CVE-2026-102267** — PyJWT: 2.12.0 → 2.14.0 (HIGH); adminui/requirements.txt
- **CVE-2026-102271** — PyJWT: 2.12.0 → 2.14.0 (HIGH); adminui/requirements.txt
- **CVE-2026-48526** — PyJWT: 2.12.0 → 2.13.0 (HIGH); adminui/requirements.txt
- **GHSA-pxh4-856f-4h89** — PyJWT: 2.12.0 → 2.14.0 (HIGH); adminui/requirements.txt
- **CVE-2026-101917** — PyJWT: 2.12.0 → 2.14.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-101918** — PyJWT: 2.12.0 → 2.15.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-102269** — PyJWT: 2.12.0 → 2.14.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-102270** — PyJWT: 2.12.0 → 2.14.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-102274** — PyJWT: 2.12.0 → 2.14.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-102275** — PyJWT: 2.12.0 → 2.15.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-103001** — PyJWT: 2.12.0 → no fixed version reported (MEDIUM); adminui/requirements.txt
- **CVE-2026-48522** — PyJWT: 2.12.0 → 2.13.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-48523** — PyJWT: 2.12.0 → 2.13.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-48525** — PyJWT: 2.12.0 → 2.13.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-48524** — PyJWT: 2.12.0 → 2.13.0 (LOW); adminui/requirements.txt
- **CVE-2026-111064** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-111066** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-123817** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128124** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128126** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128127** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128128** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128129** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128130** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128131** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-128132** — aiohttp: 3.13.4 → 3.14.4 (HIGH); adminui/requirements.txt
- **CVE-2026-69244** — aiohttp: 3.13.4 → 3.14.3 (HIGH); adminui/requirements.txt
- **CVE-2026-111063** — aiohttp: 3.13.4 → 3.14.4 (MEDIUM); adminui/requirements.txt
- **CVE-2026-111065** — aiohttp: 3.13.4 → 3.14.4 (MEDIUM); adminui/requirements.txt
- **CVE-2026-111748** — aiohttp: 3.13.4 → 3.14.4 (MEDIUM); adminui/requirements.txt
- **CVE-2026-111750** — aiohttp: 3.13.4 → 3.14.4 (MEDIUM); adminui/requirements.txt
- **CVE-2026-128125** — aiohttp: 3.13.4 → 3.14.4 (MEDIUM); adminui/requirements.txt
- **CVE-2026-34993** — aiohttp: 3.13.4 → 3.14.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-47265** — aiohttp: 3.13.4 → 3.14.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-54273** — aiohttp: 3.13.4 → 3.14.1 (MEDIUM); adminui/requirements.txt
- **CVE-2026-54274** — aiohttp: 3.13.4 → 3.14.1 (MEDIUM); adminui/requirements.txt
- **CVE-2026-54276** — aiohttp: 3.13.4 → 3.14.1 (MEDIUM); adminui/requirements.txt
- **CVE-2026-54277** — aiohttp: 3.13.4 → 3.14.1 (MEDIUM); adminui/requirements.txt
- **CVE-2026-54278** — aiohttp: 3.13.4 → 3.14.1 (MEDIUM); adminui/requirements.txt
- **CVE-2026-59881** — aiohttp: 3.13.4 → 3.14.2 (MEDIUM); adminui/requirements.txt
- **CVE-2026-69243** — aiohttp: 3.13.4 → 3.14.2 (MEDIUM); adminui/requirements.txt
- **CVE-2026-111749** — aiohttp: 3.13.4 → 3.14.4 (LOW); adminui/requirements.txt
- **CVE-2026-50269** — aiohttp: 3.13.4 → 3.14.0 (LOW); adminui/requirements.txt
- **CVE-2026-54275** — aiohttp: 3.13.4 → 3.14.1 (LOW); adminui/requirements.txt
- **CVE-2026-54279** — aiohttp: 3.13.4 → 3.14.1 (LOW); adminui/requirements.txt
- **CVE-2026-54280** — aiohttp: 3.13.4 → 3.14.1 (LOW); adminui/requirements.txt
- **CVE-2026-69247** — cryptography: 46.0.7 → 50.0.0 (HIGH); adminui/requirements.txt
- **CVE-2026-69249** — cryptography: 46.0.7 → 49.0.0 (HIGH); adminui/requirements.txt
- **GHSA-537c-gmf6-5ccf** — cryptography: 46.0.7 → 48.0.1 (HIGH); adminui/requirements.txt
- **CVE-2026-69248** — cryptography: 46.0.7 → 49.0.0 (MEDIUM); adminui/requirements.txt
- **CVE-2023-48795** — paramiko: 2.7.2 → 3.4.0 (MEDIUM); adminui/requirements.txt
- **CVE-2026-44405** — paramiko: 2.7.2 → 5.0.0 (LOW); adminui/requirements.txt
- **CVE-2026-106435** — pymongo: 4.0.1 → 4.18.3 (HIGH); adminui/requirements.txt
- **CVE-2026-96748** — pymongo: 4.0.1 → 4.18.2 (HIGH); adminui/requirements.txt
- **CVE-2026-96749** — pymongo: 4.0.1 → 4.18.2 (HIGH); adminui/requirements.txt
- **CVE-2024-5629** — pymongo: 4.0.1 → 4.6.3 (MEDIUM); adminui/requirements.txt
- **CVE-2026-88029** — pymongo: 4.0.1 → 4.18.1 (MEDIUM); adminui/requirements.txt
- **CVE-2026-96747** — pymongo: 4.0.1 → 4.18.2 (MEDIUM); adminui/requirements.txt
- **CVE-2024-34062** — tqdm: 4.62.3 → 4.66.3 (LOW); adminui/requirements.txt
- **CVE-2026-106435** — pymongo: 4.18.2 → 4.18.3 (HIGH); requirements.txt

## Misconfigurations

- **DS-0002** — Image user should not be 'root' (HIGH); Dockerfile, line unknown
- **DS-0009** — WORKDIR path not absolute (HIGH); Dockerfile, line 55
- **DS-0026** — No HEALTHCHECK defined (LOW); Dockerfile, line unknown
- **DS-0026** — No HEALTHCHECK defined (LOW); adminui/Dockerfile, line unknown

## Secret findings

- None.

## Review notes

- Dependency updates must be tested for compatibility.
- Only explicitly implemented misconfiguration fixes are applied.
- Secret findings require credential rotation.
- Review all changes before merging this pull request.


## Automatic merge policy

Automatic merging after 0 calendar days.

<!-- trivy-merge-delay-days: 0 -->
