#!/usr/bin/env python3
"""Synchronize only declared shared resources while keeping every skill self-contained."""
import argparse
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAIRS = [
    ('dyz-med-translate/scripts/compare_protected.py', 'dyz-med-deai/scripts/compare_protected.py'),
    ('dyz-med-translate/references/protected-content-cli.md', 'dyz-med-deai/references/protected-content-cli.md'),
] + [('dyz-med-evidence-audit/scripts/quote_locator.py', f'dyz-med-{name}/scripts/quote_locator.py')
     for name in ('guideline', 'revision', 'manuscript-diagnose')] + [
    ('dyz-med-writing-plan/references/writing-craft.md', f'dyz-med-{name}/references/writing-craft.md')
     for name in ('introduction', 'discussion', 'abstract', 'deai', 'translate')] + [
    ('dyz-med-deai/references/clinical-style-card.md', f'dyz-med-{name}/references/clinical-style-card.md')
    for name in ('writing-plan', 'introduction', 'discussion', 'abstract')
]


# These CLIs also run as single files copied into a paper project.
PRODUCERS = ('dyz-med-results/scripts/check_result_consistency.py',
             'dyz-med-screening-pipeline/scripts/compute_prisma_counts.py',
             'dyz-med-cnki/scripts/verify_references.py')


def snapshot_function(script):
    tree = ast.parse(script)
    node, = (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'dependency_snapshot')
    return ast.get_source_segment(script, node)


def synchronize(root, apply=False):
    changed = []
    for source, target in PAIRS:
        a, b = root/source, root/target
        if not a.resolve().is_relative_to(root.resolve()) or not b.resolve().is_relative_to(root.resolve()):
            raise ValueError('Shared resource escapes repository')
        data = a.read_bytes()
        if not b.exists() or b.read_bytes() != data:
            changed.append(target)
            if apply:
                b.parent.mkdir(parents=True, exist_ok=True)
                b.write_bytes(data)
    passport = root / 'dyz-med-passport/scripts/validate_passport.py'
    if not passport.resolve().is_relative_to(root.resolve()):
        raise ValueError('Passport escapes repository')
    canonical = snapshot_function(passport.read_text(encoding='utf-8'))
    for target in PRODUCERS:
        path = root / target
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError('Producer escapes repository')
        script = path.read_bytes().decode('utf-8')
        existing = snapshot_function(script)
        if existing != canonical:
            changed.append(target)
            if apply:
                path.write_bytes(script.replace(existing, canonical, 1).encode('utf-8'))
    return {'consistent': not changed or apply, 'changed': changed, 'applied': apply}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    report = synchronize(ROOT, args.apply)
    print(json.dumps(report))
    return 0 if report['consistent'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
