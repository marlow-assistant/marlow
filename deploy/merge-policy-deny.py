#!/usr/bin/env python3
"""Merge an instance's own deny list into its rendered permission policy.

    merge-policy-deny.py RENDERED_POLICY < policy-deny.json

update.sh renders every instance's policy from deploy/marlow-settings.json,
which is shared. An instance can need denies the others don't: one signed in
to another person's Claude account inherits that account's claude.ai
connectors (docs/tasks/marlow-for-l.md), and a deny is what hides them -- a
deny entry takes the tool out of the CLI's listing entirely. Hand-editing the
live policy doesn't work, because update.sh overwrites it on every deploy.

The list is a JSON array of permission rules, kept in the instance's
root-owned /opt/marlow/... dir and fed on stdin by root's shell, so the
instance user needs no access to it and the agent can't edit it.

Fails closed: anything but a list of non-empty strings exits non-zero and
leaves RENDERED_POLICY untouched, and update.sh stops before installing it.
"""
import json
import sys


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: merge-policy-deny.py RENDERED_POLICY < policy-deny.json", file=sys.stderr)
        return 2
    path = sys.argv[1]
    try:
        extra = json.load(sys.stdin)
    except ValueError as e:
        print(f"policy-deny.json is not JSON: {e}", file=sys.stderr)
        return 1
    if not isinstance(extra, list) or not all(isinstance(r, str) and r.strip() for r in extra):
        print("policy-deny.json must be a JSON array of non-empty permission rules, "
              'e.g. ["mcp__claude_ai_Gmail"]', file=sys.stderr)
        return 1

    with open(path, encoding="utf-8") as f:
        policy = json.load(f)
    deny = policy["permissions"]["deny"]
    for rule in extra:
        if rule not in deny:
            deny.append(rule)
            print(f"   + instance deny: {rule}")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(policy, f, indent=2, ensure_ascii=False)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
