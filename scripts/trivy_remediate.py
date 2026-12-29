#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path


SEVERITIES = {"UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"}

def get_merge_delay(vulnerabilities, misconfigurations, secrets):
    delays = {
        "CRITICAL": 0,
        "HIGH": 7,
        "MEDIUM": 30,
        "LOW": 90,
    }

    findings = vulnerabilities + misconfigurations + secrets

    if not findings:
        return -1

    severities = [
        finding["severity"].upper()
        for finding in findings
    ]

    if any(severity not in delays for severity in severities):
        return -1

    # Use the shortest delay: the highest severity wins.
    return min(delays[severity] for severity in severities)


def safe_text(value, limit=300):
    """Sanitize text before adding it to the report."""
    text = str(value or "")
    text = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    return text[:limit]


def safe_repository_path(target):
    """Prevent findings from writing outside the checked-out repository."""
    if not target:
        return None

    root = Path.cwd().resolve()
    path = (root / target).resolve()

    try:
        path.relative_to(root)
    except ValueError:
        return None

    return path if path.is_file() else None


def load_report(filename):
    with open(filename, "r", encoding="utf-8") as file:
        return json.load(file)


def extract_findings(report):
    vulnerabilities = []
    misconfigurations = []
    secrets = []

    for result in report.get("Results", []):
        target = safe_text(result.get("Target", "unknown"), 500)

        for item in result.get("Vulnerabilities", []) or []:
            severity = safe_text(item.get("Severity")).upper()

            if severity not in SEVERITIES:
                continue

            vulnerabilities.append({
                "id": safe_text(item.get("VulnerabilityID")),
                "package": safe_text(item.get("PkgName")),
                "installed": safe_text(item.get("InstalledVersion")),
                "fixed": safe_text(item.get("FixedVersion")),
                "severity": severity,
                "target": target,
            })

        for item in result.get("Misconfigurations", []) or []:
            severity = safe_text(item.get("Severity")).upper()

            if severity not in SEVERITIES:
                continue

            cause = item.get("CauseMetadata") or {}

            misconfigurations.append({
                "id": safe_text(item.get("ID")).upper(),
                "title": safe_text(item.get("Title")),
                "message": safe_text(item.get("Message")),
                "severity": severity,
                "target": target,
                "line": cause.get("StartLine"),
            })

        for item in result.get("Secrets", []) or []:
            severity = safe_text(item.get("Severity")).upper()

            if severity not in SEVERITIES:
                continue

            # Never copy secret values, matches, or source-code excerpts.
            secrets.append({
                "id": safe_text(item.get("RuleID")),
                "severity": severity,
                "target": target,
                "line": item.get("StartLine"),
            })

    return vulnerabilities, misconfigurations, secrets


def fixed_version(value):
    """Extract the first simple version from Trivy's fixed-version field."""
    if not value:
        return None

    match = re.search(
        r"(?<![A-Za-z0-9])v?(\d+(?:\.\d+)+(?:[-+][A-Za-z0-9.-]+)?)",
        str(value),
    )

    return match.group(1) if match else None


def normalize_python_name(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def update_python_requirements(vulnerabilities):
    path = Path("requirements.txt")

    if not path.is_file():
        return []

    lines = path.read_text(encoding="utf-8").splitlines()
    changes = []

    for finding in vulnerabilities:
        package = finding["package"]
        version = fixed_version(finding["fixed"])

        if not package or not version:
            continue

        wanted = normalize_python_name(package)

        for index, line in enumerate(lines):
            stripped = line.strip()

            if (
                not stripped
                or stripped.startswith("#")
                or stripped.startswith(("-", "git+", "http://", "https://"))
            ):
                continue

            match = re.match(
                r"^(\s*)([A-Za-z0-9_.-]+)(\[[^\]]+\])?\s*(.*?)(\s+#.*)?$",
                line,
            )

            if not match:
                continue

            current_name = normalize_python_name(match.group(2))

            if current_name != wanted:
                continue

            extras = match.group(3) or ""
            comment = match.group(5) or ""
            replacement = (
                f"{match.group(1)}{match.group(2)}{extras}=={version}{comment}"
            )

            if replacement != line:
                lines[index] = replacement
                changes.append(
                    f"Updated Python dependency {package} to {version} "
                    "in requirements.txt"
                )

            break

    if changes:
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return changes


def update_npm_dependencies(vulnerabilities):
    path = Path("adminui/package.json")

    if not path.is_file():
        return []

    try:
        package_data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []

    changes = []

    for finding in vulnerabilities:
        package = finding["package"]
        version = fixed_version(finding["fixed"])

        if not package or not version:
            continue

        for section in (
            "dependencies",
            "devDependencies",
            "optionalDependencies",
        ):
            dependencies = package_data.get(section, {})

            if package not in dependencies:
                continue

            old_version = dependencies[package]
            if old_version != version:
                dependencies[package] = version
                changes.append(
                    f"Updated npm dependency {package} to {version} "
                    "in adminui/package.json"
                )

    if changes:
        path.write_text(
            json.dumps(package_data, indent=2) + "\n",
            encoding="utf-8",
        )

    return changes


def fix_ds_0009(finding):
    """
    Fix a Dockerfile WORKDIR '.' finding.

    This specific fix changes the relative dot path to an absolute root path.
    Other DS-0009 cases are left untouched for review.
    """
    if finding["id"] != "DS-0009":
        return None

    path = safe_repository_path(finding["target"])

    if path is None:
        return None

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None

    line_number = finding.get("line")

    if isinstance(line_number, int) and 1 <= line_number <= len(lines):
        candidates = [line_number - 1]
    else:
        candidates = list(range(len(lines)))

    for index in candidates:
        original = lines[index]

        match = re.match(
            r"^(\s*WORKDIR\s+)\.(\s*(?:#.*)?)$",
            original,
            re.IGNORECASE,
        )

        if not match:
            continue

        lines[index] = f"{match.group(1)}/{match.group(2)}"

        try:
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError:
            return None

        return (
            f"Fixed DS-0009 in {finding['target']}, "
            f"line {index + 1}: WORKDIR . → WORKDIR /"
        )

    return None


def apply_misconfiguration_fixes(misconfigurations):
    changes = []

    for finding in misconfigurations:
        change = fix_ds_0009(finding)

        if change:
            changes.append(change)

    return changes


def write_report(
    output,
    vulnerabilities,
    misconfigurations,
    secrets,
    changes,
):
    lines = [
        "# Trivy automatic remediation report",
        "",
        "Secret values and source-code excerpts are intentionally excluded.",
        "",
        "## Summary",
        "",
        f"- Dependency vulnerabilities: {len(vulnerabilities)}",
        f"- Misconfigurations: {len(misconfigurations)}",
        f"- Secret findings: {len(secrets)}",
        f"- Automatic corrections applied: {len(changes)}",
        "",
        "## Corrections applied",
        "",
    ]

    if changes:
        lines.extend(f"- {safe_text(change)}" for change in changes)
    else:
        lines.append("- No automatic corrections were applicable.")

    lines.extend(["", "## Dependency vulnerabilities", ""])

    if vulnerabilities:
        for item in vulnerabilities:
            lines.append(
                f"- **{item['id']}** — {item['package']}: "
                f"{item['installed']} → "
                f"{item['fixed'] or 'no fixed version reported'} "
                f"({item['severity']}); {item['target']}"
            )
    else:
        lines.append("- None.")

    lines.extend(["", "## Misconfigurations", ""])

    if misconfigurations:
        for item in misconfigurations:
            line = item["line"] or "unknown"
            lines.append(
                f"- **{item['id']}** — {item['title']} "
                f"({item['severity']}); {item['target']}, line {line}"
            )
    else:
        lines.append("- None.")

    lines.extend(["", "## Secret findings", ""])

    if secrets:
        lines.append(
            "- Secret findings detected. Detailed secret-derived metadata is "
            "intentionally excluded from this report. Review Trivy output in a "
            "restricted environment and rotate exposed credentials."
        )
    else:
        lines.append("- None.")

    lines.extend([
        "",
        "## Review notes",
        "",
        "- Dependency updates must be tested for compatibility.",
        "- Only explicitly implemented misconfiguration fixes are applied.",
        "- Secret findings require credential rotation.",
        "- Review all changes before merging this pull request.",
        "",
    ])

    merge_delay = get_merge_delay(
        vulnerabilities,
        misconfigurations,
        secrets,
    )

    if merge_delay == -1:
        policy_text = "Automatic merging disabled: unknown or no findings."
    else:
        policy_text = f"Automatic merging after {merge_delay} calendar days."

    lines.extend([
        "",
        "## Automatic merge policy",
        "",
        policy_text,
        "",
        f"<!-- trivy-merge-delay-days: {merge_delay} -->",
        "",
    ])

    Path(output).write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Automatically remediate supported Trivy findings."
    )
    parser.add_argument("--report", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    report = load_report(args.report)

    vulnerabilities, misconfigurations, secrets = extract_findings(report)

    changes = []
    changes.extend(update_python_requirements(vulnerabilities))
    changes.extend(update_npm_dependencies(vulnerabilities))
    changes.extend(apply_misconfiguration_fixes(misconfigurations))

    write_report(
        args.output,
        vulnerabilities,
        misconfigurations,
        secrets,
        changes,
    )

    print(f"Vulnerability findings: {len(vulnerabilities)}")
    print(f"Misconfiguration findings: {len(misconfigurations)}")
    print(f"Secret findings: {len(secrets)}")
    print(f"Automatic corrections applied: {len(changes)}")


if __name__ == "__main__":
    main()