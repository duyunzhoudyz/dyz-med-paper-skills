"""Offline, synthetic citation checks. No bibliographic or clinical verification."""
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    'claim_support_audit', ROOT / 'dyz-med-evidence-audit/scripts/audit_manuscript.py')
audit = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(audit)

CLAIM = '本例共纳入120人。'
DRAFT = (CLAIM + ' [claim:C001] [evidence:E001]').encode()
QUOTE = 'The study included 120 participants.'
SOURCE = ('Abstract\r\nResults: ' + QUOTE).encode()

# Frozen pairs: the control uses the abstract and quotes its actual result.
G2_CASES = (
    ('G2-CITE-01', 'CITATION_SCOPE_OVERSTATED', 'verification_scope', 'full_text_read'),
    ('G2-CITE-02', 'CITATION_QUOTE_NOT_FOUND', 'quote', 'The study included 121 participants.'),
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def registry():
    return {
        'schema_version': '1.0',
        'sources': [{'id': 'E001', 'path': 'source.txt', 'sha256': digest(SOURCE), 'citation': {
            'reference_id': 'R001', 'identity_status': 'matched',
            'retraction_status': 'no_notice_in_record', 'access_scope': 'abstract_only'}}],
        'claims': [{'id': 'C001', 'text_sha256': digest(CLAIM.encode()), 'evidence_ids': ['E001'],
                    'source_locators': {'E001': 'Abstract, Results'},
                    'support_status': 'SUPPORTED', 'reason': 'Synthetic count only.',
                    'citation_checks': {'E001': {'verification_scope': 'abstract_only', 'reference_id': 'R001',
                                                 'source_sha256': digest(SOURCE),
                                                 'quote': QUOTE, 'manuscript_sha256': digest(DRAFT)}}}],
    }


def run_audit(records, draft=DRAFT, source=SOURCE):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)

        def bind(name, data):
            (root / name).write_bytes(data)
            return {'path': name, 'sha256': digest(data)}

        if source is not None:
            bind('source.txt', source)
        manifest = {'schema_version': '1.0', 'manuscript': bind('draft.md', draft),
                    'registry': bind('registry.json', json.dumps(records).encode())}
        return audit.audit(root, manifest)


def g2_results():
    for case, code, field, value in G2_CASES:
        records = registry()
        good = run_audit(records)
        records['claims'][0]['citation_checks']['E001'][field] = value
        bad = run_audit(records)
        yield {'id': case, 'expected_code': code, 'critical': True,
               'detected': bad['status'] == 'discrepant' and any(
                   i['code'] == code and i['severity'] == 'error' and i['location'] == 'C001/E001'
                   for i in bad['issues']),
               'false_positive': good['status'] != 'consistent' or bool(good['issues'])}


class ClaimSupport(unittest.TestCase):
    def test_g2_pairs(self):
        rows = list(g2_results())
        self.assertEqual([r['id'] for r in rows], ['G2-CITE-01', 'G2-CITE-02'])
        for row in rows:
            with self.subTest(case=row['id']):
                self.assertTrue(row['detected'], row)
                self.assertFalse(row['false_positive'], row)

    def test_legacy_registry_does_not_require_citations_or_decodable_sources(self):
        records = registry()
        del records['claims'][0]['citation_checks']
        del records['sources'][0]['citation']
        records['sources'][0]['sha256'] = digest(b'\xff')
        result = run_audit(records, source=b'\xff')
        self.assertEqual((result['status'], result['issues']), ('consistent', []))
        self.assertNotIn('citation_checks', result)

    def test_unique_quote_does_not_upgrade_author_judgment(self):
        records = registry()
        records['claims'][0].update(support_status='PARTIAL', action='Narrow the claim.')
        records['sources'][0]['citation']['access_scope'] = 'full_text_read'
        result = run_audit(records)
        self.assertEqual(result['status'], 'needs_review')
        self.assertEqual(result['scientific_acceptance'], 'not_assessed')
        self.assertEqual(len(result.get('citation_checks', [])), 1)
        check = result['citation_checks'][0]
        self.assertEqual((check['claim_id'], check['evidence_id'], check['reference_id']), ('C001', 'E001', 'R001'))
        self.assertEqual((check['identity_status'], check['retraction_status']), ('matched', 'no_notice_in_record'))
        self.assertEqual((check['access_scope'], check['verification_scope']), ('full_text_read', 'abstract_only'))
        self.assertEqual((check['quote_line'], check['human_support_status']), (2, 'PARTIAL'))
        self.assertNotIn(QUOTE, json.dumps(result))

    def test_missing_fields_and_records_are_located(self):
        for section, field, code in (
            ('source', 'reference_id', 'CITATION_REFERENCE_ID_MISSING'),
            ('source', 'identity_status', 'CITATION_IDENTITY_INVALID'),
            ('source', 'retraction_status', 'CITATION_RETRACTION_STATUS_INVALID'),
            ('source', 'access_scope', 'CITATION_ACCESS_SCOPE_INVALID'),
            ('check', 'verification_scope', 'CITATION_VERIFICATION_SCOPE_INVALID'),
            ('check', 'quote', 'CITATION_QUOTE_MISSING'),
            ('check', 'manuscript_sha256', 'CITATION_MANUSCRIPT_HASH_INVALID'),
            ('source', None, 'CITATION_METADATA_MISSING'),
            ('check', None, 'CITATION_CHECK_MISSING'),
        ):
            with self.subTest(field=field, section=section):
                records = registry()
                container, key = ((records['sources'][0], 'citation') if section == 'source'
                                  else (records['claims'][0]['citation_checks'], 'E001'))
                if field:
                    del container[key][field]
                else:
                    del container[key]
                result = run_audit(records)
                self.assertIn((code, 'C001/E001'), [(i['code'], i['location']) for i in result['issues']])

    def test_identity_notices_and_reading_are_independent(self):
        for field, value, code, status in (
            ('identity_status', 'mismatch', 'CITATION_IDENTITY_MISMATCH', 'discrepant'),
            ('identity_status', 'unverified', 'CITATION_IDENTITY_UNVERIFIED', 'needs_review'),
            ('retraction_status', 'retracted', 'CITATION_RETRACTED', 'discrepant'),
            ('retraction_status', 'expression_of_concern', 'CITATION_NOTICE_REVIEW', 'needs_review'),
            ('retraction_status', 'erratum_noted', 'CITATION_NOTICE_REVIEW', 'needs_review'),
            ('retraction_status', 'is_update_notice_itself', 'CITATION_NOTICE_REVIEW', 'needs_review'),
            ('retraction_status', [], 'CITATION_RETRACTION_STATUS_INVALID', 'discrepant'),
            ('access_scope', 'metadata_only', 'CITATION_CONTENT_NOT_READ', 'discrepant'),
            ('access_scope', 'unavailable', 'CITATION_CONTENT_NOT_READ', 'discrepant'),
        ):
            with self.subTest(value=value):
                records = registry()
                records['sources'][0]['citation'][field] = value
                result = run_audit(records)
                self.assertEqual((result['status'], [i['code'] for i in result['issues']]), (status, [code]))
                self.assertEqual(result['citation_checks'][0]['human_support_status'], 'SUPPORTED')
                self.assertEqual(result['scientific_acceptance'], 'not_assessed')

    def test_notice_on_ambiguous_reference_requires_review_not_confirmed_retraction(self):
        records = registry()
        records['sources'][0]['citation'].update(identity_status='unverified', retraction_status='candidate_notice')
        report = run_audit(records)
        self.assertEqual(report['status'], 'needs_review')
        self.assertEqual({item['code'] for item in report['issues']},
                         {'CITATION_IDENTITY_UNVERIFIED', 'CITATION_NOTICE_REVIEW'})
        self.assertEqual(report['citation_checks'][0]['retraction_status'], 'candidate_notice')

    def test_refreshing_registry_does_not_transfer_citation_decisions(self):
        for field in ('reference_id', 'source_sha256'):
            with self.subTest(field=field):
                info = registry()
                row = info['sources'][0]
                content = SOURCE
                if field == 'reference_id':
                    row['citation']['reference_id'] = 'R999'
                else:
                    content += b'\nResults corrected.'
                    row['sha256'] = digest(content)
                report = run_audit(info, source=content)
                self.assertIn('CITATION_SOURCE_CHANGED', {r['code'] for r in report['issues']})
                self.assertEqual(report['status'], 'discrepant')
                self.assertIsNone(report['citation_checks'][0]['quote_line'])
                info['claims'][0]['citation_checks']['E001'].update(reference_id=row['citation']['reference_id'],
                                                                    source_sha256=digest(content))
                self.assertEqual(run_audit(info, source=content)['status'], 'consistent')
                del info['claims'][0]['citation_checks']['E001'][field]
                self.assertEqual(run_audit(info, source=content)['status'], 'needs_review')

    def test_citation_uses_visible_standalone_number(self):
        for content in (b'1120 participants.', b'<!-- 120 participants. -->', b'```\n120 participants.\n```',
                        b'.120 participants.', b'1<!-- note -->120 participants.',
                        b'> ~~~text\n> 120 participants.\n> ~~~', b'<span hidden>120 participants.</span>'):
            with self.subTest(content=content):
                info = registry()
                info['sources'][0]['sha256'] = digest(content)
                info['claims'][0]['citation_checks']['E001'].update(source_sha256=digest(content), quote='120 participants.')
                self.assertIn('CITATION_QUOTE_NOT_FOUND', {x['code'] for x in run_audit(info, source=content)['issues']})

    def test_rebinding_manifest_cannot_refresh_review_of_earlier_draft(self):
        draft = b'# Results\n\n' + DRAFT
        result = run_audit(registry(), draft=draft)
        self.assertEqual([i['code'] for i in result['issues']], ['CITATION_MANUSCRIPT_CHANGED'])
        check = result['citation_checks'][0]
        self.assertEqual(check['manuscript_sha256'], digest(DRAFT))
        self.assertEqual(check['current_manuscript_sha256'], digest(draft))

    def test_quote_must_be_short_unique_and_in_the_bound_text(self):
        for quote, source, code in (
            ('   ', SOURCE, 'CITATION_QUOTE_MISSING'),
            ('x' * 241, b'x' * 241, 'CITATION_QUOTE_TOO_LONG'),
            (QUOTE, SOURCE + SOURCE, 'CITATION_QUOTE_AMBIGUOUS'),
            ('aba', b'ababa', 'CITATION_QUOTE_AMBIGUOUS'),
            (QUOTE, b'\xff' + SOURCE, 'CITATION_SOURCE_UNREADABLE'),
            (QUOTE, None, 'SOURCE_MISSING'),
        ):
            with self.subTest(code=code):
                records = registry()
                records['claims'][0]['citation_checks']['E001']['quote'] = quote
                if source is not None:
                    records['sources'][0]['sha256'] = digest(source)
                    records['claims'][0]['citation_checks']['E001']['source_sha256'] = digest(source)
                result = run_audit(records, source=source)
                self.assertIn(code, [i['code'] for i in result['issues']])
                self.assertEqual(len(result.get('citation_checks', [])), 1)
                self.assertIsNone(result['citation_checks'][0]['quote_line'])

    def test_changed_source_cannot_supply_a_fresh_locator(self):
        result = run_audit(registry(), source=SOURCE + b'\nNew paragraph.')
        self.assertEqual([i['code'] for i in result['issues']], ['INPUT_CHANGED'])
        self.assertEqual(len(result.get('citation_checks', [])), 1)
        self.assertIsNone(result['citation_checks'][0]['quote_line'])

    def test_check_for_unbound_source_cannot_replace_missing_check(self):
        records = registry()
        checks = records['claims'][0]['citation_checks']
        checks['E002'] = checks.pop('E001')
        result = run_audit(records)
        self.assertEqual({(i['code'], i['location']) for i in result['issues']}, {
            ('CITATION_CHECK_UNBOUND', 'C001/E002'), ('CITATION_CHECK_MISSING', 'C001/E001')})


if __name__ == '__main__':
    unittest.main()
