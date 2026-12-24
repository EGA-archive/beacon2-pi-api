
#!/usr/bin/env python3

import argparse
import json
import re
from pathlib import Path


def load_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def safe_text(value):
    """Keep reports free of multiline or accidental secret content."""
    return re.sub(r"[\r\n\t]+", " ", str(value or ""))[:250]


def update_requirements(finding):
    package = finding.get("PkgName", "")
    fixed = finding.get("FixedVersion", "")

    if not package or not fixed:
        return False

    path = Path("requirements.txt")
    if not path.exists():
        return False

    lines = path.read_text(encoding="utf-8").splitlines()
    changed = False
    output = []

    for line in lines:
        match = re.match(
            r"^(\s*)([A-Za-z0-9_.-]+)(\[[^\]]+\])?"
            r"(\s*)(.*)$",
            line
        )

        if not match or match.group(2).lower() != package.lower():
            output.append(line)
            continue

        indent, name, extras, spacing, remainder = match.groups()

        # Only rewrite simple requirement declarations.
        if remainder.strip() and not remainder.lstrip().startswith(("=", ">", "<", "!", "~")):
            output.append(line)
            continue

        if remainder.strip() and not re.match(
            r"^(==|===|>=|<=|~=|!=|>|<)",
            remainder.strip()
        ):
            output.append(line)
            continue

        output.append(
            f"{indent}{name}{extras or ''}=={fixed}"
        )
        changed = True

    if changed:
        path.write_text("\n".join(output) + "\n", encoding="utf-8")

    return changed


def update_npm(finding):
    package = finding.get("PkgName", "")
    fixed = finding.get("FixedVersion", "")

    if not package or not fixed:
        return False

    path = Path("adminui/package.json")
    if not path.exists():
        return False

    data = load_json(path)
    changed = False

    for section in ("dependencies", "devDependencies",
                    "optionalDependencies"):
        deps = data.get(section, {})
        if package in deps:
            deps[package] = fixed
            changed = True

    if changed:
        path.write_text(
            json.dumps(data, indent=2) + "\n",
            encoding="utf-8"
        )

    return changed


def apply_rules(findings, rules):
    applied = []

    for category, items in findings.items():
        for finding in items:
            finding_id = (
                finding.get("VulnerabilityID")
                or finding.get("ID")
                or finding.get("RuleID")
                or finding.get("Category")
                or ""
            )

            target = finding.get("Target", "")
            title = finding.get("Title", "")

            for rule in rules:
                if rule.get("category") != category:
                    continue

                if rule.get("id") != finding_id:
                    continue

                rule_file = Path(rule["file"])

                if not rule_file.exists():
                    continue

                # Secret changes must be explicitly configured.
                if category == "secrets" and not rule.get(
                    "secret_remediation", False
                ):
                    continue

                original = rule_file.read_text(encoding="utf-8")
                updated, count = re.subn(
                    rule["pattern"],
                    rule["replacement"],
                    original,
                    count=rule.get("count", 1)
                )

                if count:
                    rule_file.write_text(
                        updated, encoding="utf-8"
                    )
                    applied.append(
                        f"{category}: {finding_id} in {rule_file}"
                    )
                    break

    return applied


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", required=True)
    parser.add_argument("--rules", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    report_path = Path(args.report)
    if not report_path.exists():
        raise SystemExit("Trivy report was not generated.")

    report = load_json(report_path)
    rules = load_json(args.rules)

    findings = {
        "vulnerabilities": [],
        "misconfigurations": [],
        "secrets": []
    }

    for result in report.get("Results", []):
        target = result.get("Target", "")

        for item in result.get("Vulnerabilities", []):
            item["Target"] = target
            findings["vulnerabilities"].append(item)

        for item in result.get("Misconfigurations", []):
            item["Target"] = target
            findings["misconfigurations"].append(item)

        for item in result.get("Secrets", []):
            item["Target"] = target
            findings["secrets"].append(item)

    total = sum(len(items) for items in findings.values())

    if total == 0:
        print("No HIGH or CRITICAL findings.")
        return

    applied = []
    pending = []

    # Dependency updates
    for item in findings["vulnerabilities"]:
        fixed = item.get("FixedVersion")
        package = item.get("PkgName", "")
        target = item.get("Target", "")

        changed = False

        if fixed and target.endswith("requirements.txt"):
            changed = update_requirements(item)

        elif fixed and target.endswith("package-lock.json"):
            changed = update_npm(item)

        # package-lock.json is generated from package.json.
        if changed:
            applied.append(
                f"Dependency update: {package} -> {fixed}"
            )
        else:
            pending.append(
                f"Dependency: {package}; "
                f"installed: {item.get('InstalledVersion', 'unknown')}; "
                f"fixed: {fixed or 'no fixed version supplied'}; "
                f"file: {target}"
            )

    # Apply explicitly configured rules.
    rule_changes = apply_rules(findings, rules)
    applied.extend(rule_changes)

    # Report all findings, without exposing secret values.
    lines = [
        "# Trivy automatic remediation report",
        "",
        f"Total HIGH/CRITICAL findings: {total}",
        "",
        "## Findings",
        ""
    ]

    for category, items in findings.items():
        lines.append(f"### {category.title()} ({len(items)})")

        for item in items:
            finding_id = (
                item.get("VulnerabilityID")
                or item.get("ID")
                or item.get("RuleID")
                or item.get("Category")
                or "Unknown"
            )

            lines.append(
                f"- **{safe_text(finding_id)}** — "
                f"{safe_text(item.get('Title', 'Finding'))}; "
                f"severity: {safe_text(item.get('Severity', 'unknown'))}; "
                f"file: `{safe_text(item.get('Target', 'unknown'))}`"
            )

        lines.append("")

    lines.extend(["## Changes applied", ""])

    if applied:
        lines.extend(f"- {safe_text(change)}" for change in applied)
    else:
        lines.append("No automatic changes were applied.")

    lines.extend(["", "## Items requiring review", ""])

    if pending:
        lines.extend(f"- {safe_text(item)}" for item in pending)
    else:
        lines.append(
            "No dependency findings were left pending by the updater."
        )

    lines.extend([
        "",
        "## Secret handling",
        "",
        "Secret values are intentionally excluded from this report. "
        "Rotate exposed credentials and configure replacements in "
        "GitHub Secrets. Removing a secret from a file does not "
        "invalidate the exposed credential.",
        "",
        "## Review requirements",
        "",
        "This is an automatically generated draft. Review all changes, "
        "run application tests, and confirm the findings are resolved "
        "before merging."
    ])

    Path(args.output).write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8"
    )

    print(f"Findings: {total}")
    print(f"Automatic changes: {len(applied)}")
    print(f"Pending review items: {len(pending)}")


if __name__ == "__main__":
    main()
