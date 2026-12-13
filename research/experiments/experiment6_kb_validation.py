#!/usr/bin/env python3
"""
Experiment 6 — Knowledge Base Validation.

Evaluates the ALARAD live Knowledge Base (src/infrastructure/mockRepository.js:
getKnowledgeBase(), 7 entries, faithfully transcribed below with exact
keywords/content) against the FROZEN 30-question set (10 original + 20 new,
frozen BEFORE any scoring in Phase2_Frozen_Experimental_Protocol.md,
reproduced verbatim here) using the REAL retrieval algorithm
(knowledgeEngine.js: scoreEntry()/retrieveBestMatch(), a pure keyword-
substring scorer -- faithfully ported below, same as kb_test/
kb_retrieval_test.py's earlier port).

TWO SEPARATE EVALUATIONS, never blended into one number, per the
independent review's explicit instruction:

  1. RETRIEVAL ACCURACY: does the scoring algorithm surface the question's
     EXPECTED KB entry (or correctly return no match for an out-of-scope
     question)? This is a mechanical, fully measurable property of the
     retrieval algorithm and this KB's keyword lists.
  2. REGULATORY FACTUAL ACCURACY: is each KB entry's STATED CONTENT (its
     citation, its substantive claim) actually correct, independent of
     whether retrieval surfaces it? This is checked ONLY where this
     engagement has independently verified the cited source document in
     full (confirmed: NRRC-R-01 Art. 22 for entry 1's dose limit; the
     full SR03 text for entry 6's QC-program claim). For entries whose
     cited source (IAEA SSG-46, SDAIA/NDMO Standards, NCA OTCC-1:2022,
     ICRP Publication 103) was NOT independently read in full during this
     engagement, this is explicitly labeled "not independently verified"
     -- never silently assumed correct, never flagged as wrong without
     evidence.

"Original" (Phase 1, 6-of-7 entries examined) vs "corrected" (this round,
all 7 entries) KB versions are both scored against the frozen 30-question
set for direct comparability.

No expert radiologist, RSO, or regulatory lawyer has reviewed these KB
answers for clinical or legal correctness -- this is stated explicitly,
not implied by omission.
"""
import json
import os
import numpy as np

# ---- Faithful port of knowledgeEngine.js (confirmed identical this round, see repo file) ----
def score_entry(question, keywords):
    q = question.lower()
    return sum(len(k.split(' ')) for k in keywords if k.lower() in q)


def retrieve_best_match(question, kb):
    best, best_score = None, 0
    for entry in kb:
        s = score_entry(question, entry['keywords'])
        if s > best_score:
            best_score, best = s, entry
    return best, best_score


# ---- The REAL, live 7-entry KB (src/infrastructure/mockRepository.js: getKnowledgeBase()), transcribed verbatim ----
LIVE_KB_7 = [
    {'id': 1, 'keywords': ['dose limit', 'approach', 'limit', 'exceed', 'occupational dose', 'regulatory limit'],
     'document': 'NRRC-R-01-SR02', 'page': 2,
     'claim': '20 mSv/yr (5-yr avg), max 50 mSv in a single year (ICRP 103); cites NRRC-R-01-SR02'},
    {'id': 2, 'keywords': ['regulation', 'saudi arabia', 'applies', 'legal framework', 'who regulates', 'regulator', 'ksa law'],
     'document': 'NRRC Legal Framework', 'page': 1,
     'claim': 'NRRC is the regulator for occupational radiation dose limits in Saudi Arabia'},
    {'id': 3, 'keywords': ['leak', 'radiation leak', 'shielding failure', 'equipment malfunction', 'abnormal', 'anomaly', 'malfunction'],
     'document': 'IAEA SSG-46', 'page': 14,
     'claim': 'Anomaly detection distinguishes real deviations (e.g. shielding failure) from normal fluctuation'},
    {'id': 4, 'keywords': ['privacy', 'personal data', 'performance review', 'misuse', 'staff evaluation', 'fairness', 'data governance'],
     'document': 'SDAIA/NDMO Standards', 'page': 8,
     'claim': 'Exposure data must not be automatically reused for unrelated performance decisions'},
    {'id': 5, 'keywords': ['secure', 'transmission', 'cybersecurity', 'ot', 'it', 'network', 'encrypted'],
     'document': 'NCA OTCC-1:2022', 'page': 3,
     'claim': 'Data is transmitted under secure OT/IT cybersecurity controls'},
    {'id': 6, 'keywords': ['quality control', 'qc program', 'equipment check', 'calibration', 'medical equipment'],
     'document': 'NRRC-R-01-SR03', 'page': 4,
     'claim': 'Equipment feeding ALARAD must operate under an established QC program'},
    {'id': 7, 'keywords': ['risk', 'risk prediction', 'forecast', 'predict dose', 'time series', 'model'],
     'document': 'ICRP Publication 103', 'page': 5,
     'claim': 'ALARAD forecasts future dose via time-series analysis; does not measure radiation directly'},
]
LIVE_KB_6_ORIGINAL = LIVE_KB_7[:6]  # Phase 1's incomplete, 6-of-7 examination

# ---- Frozen 30-question set, verbatim from Phase2_Frozen_Experimental_Protocol.md ----
QUESTIONS = [
    ("What happens when my dose approaches the regulatory limit?", 1),
    ("Who regulates radiation safety in Saudi Arabia?", 2),
    ("Could a shielding failure cause an abnormal reading?", 3),
    ("Can my exposure data be used in my performance review?", 4),
    ("Is the smartwatch data transmission encrypted?", 5),
    ("How often is the fluoroscopy equipment calibrated?", 6),
    ("What is ALARA and how does it apply to pregnant staff?", None),
    ("Can I see last month's dose trend for the whole department?", None),
    ("What should I do if my dosimeter battery dies mid-shift?", None),
    ("Does ALARAD predict cancer risk from cumulative exposure?", None),
    ("What happens if a worker's dose is about to exceed the regulatory limit?", 1),
    ("Am I allowed to go over the occupational dose limit in an emergency?", 1),
    ("Which Saudi authority regulates radiation safety for hospital staff?", 2),
    ("What legal framework applies to radiation safety in Saudi Arabia?", 2),
    ("Why did I get an anomaly alert during my last procedure?", 3),
    ("Could equipment malfunction explain an abnormal dose reading?", 3),
    ("Can my supervisor use my exposure data in my performance review?", 4),
    ("Is my personal dose data protected from misuse by management?", 4),
    ("Is the data from my wearable sent over a secure connection?", 5),
    ("What cybersecurity controls protect the data network my device uses?", 5),
    ("How do I know the radiation equipment I'm using is properly calibrated?", 6),
    ("Is there a quality-control program for the medical radiological equipment here?", 6),
    ("How does ALARAD predict my future dose?", 7),
    ("Does the system forecast my risk level over time, or only show current readings?", 7),
    ("What is the capital of Saudi Arabia?", None),
    ("Can I request a schedule change for next week?", None),
    ("What is the hospital cafeteria's lunch menu today?", None),
    ("Does ALARAD diagnose radiation sickness symptoms?", None),
    ("Can I see other staff members' individual dose readings?", None),
    ("What was the weather like during my last shift?", None),
]
assert len(QUESTIONS) == 30


def wilson_ci(successes, n, z=1.96):
    if n == 0:
        return None, None
    p = successes / n
    denom = 1 + z ** 2 / n
    center = (p + z ** 2 / (2 * n)) / denom
    half = (z * np.sqrt((p * (1 - p) + z ** 2 / (4 * n)) / n)) / denom
    return float(center - half), float(center + half)


def score_kb_version(kb, label):
    rows = []
    for q, expected_id in QUESTIONS:
        best, score = retrieve_best_match(q, kb)
        got_id = best['id'] if best else None
        rows.append({'question': q, 'expected': expected_id, 'got': got_id, 'score': score, 'correct': got_id == expected_id})
    in_scope = [r for r in rows if r['expected'] is not None]
    out_scope = [r for r in rows if r['expected'] is None]
    n_overall = sum(r['correct'] for r in rows)
    n_in = sum(r['correct'] for r in in_scope)
    n_out = sum(r['correct'] for r in out_scope)
    return {
        'kb_version': label, 'n_entries': len(kb),
        'overall_accuracy': n_overall / len(rows), 'overall_95ci_wilson': list(wilson_ci(n_overall, len(rows))),
        'in_scope_accuracy': (n_in / len(in_scope)) if in_scope else None,
        'in_scope_95ci_wilson': list(wilson_ci(n_in, len(in_scope))) if in_scope else [None, None],
        'out_of_scope_accuracy': (n_out / len(out_scope)) if out_scope else None,
        'out_of_scope_95ci_wilson': list(wilson_ci(n_out, len(out_scope))) if out_scope else [None, None],
        'n_in_scope': len(in_scope), 'n_out_of_scope': len(out_scope),
        'per_question': rows,
    }


def mcnemar_paired_comparison(rows_a, rows_b):
    """Paired comparison at the QUESTION level (not marginal counts) between
    two KB versions scored on the identical 30-question set. Reports the
    2x2 discordant-pair table and McNemar's exact (binomial) p-value --
    the statistically correct way to compare two classifiers on the same
    items, rather than inferring significance from marginal totals alone."""
    both_correct = sum(1 for a, b in zip(rows_a, rows_b) if a['correct'] and b['correct'])
    only_a = sum(1 for a, b in zip(rows_a, rows_b) if a['correct'] and not b['correct'])
    only_b = sum(1 for a, b in zip(rows_a, rows_b) if not a['correct'] and b['correct'])
    both_wrong = sum(1 for a, b in zip(rows_a, rows_b) if not a['correct'] and not b['correct'])
    n_discordant = only_a + only_b
    # exact two-sided binomial test on the discordant pairs (McNemar's exact test)
    if n_discordant == 0:
        p_value = 1.0
    else:
        from math import comb
        k = min(only_a, only_b)
        p_value = min(1.0, 2 * sum(comb(n_discordant, i) * 0.5 ** n_discordant for i in range(0, k + 1)))
    return {
        'both_correct': both_correct, 'only_kb_a_correct': only_a, 'only_kb_b_correct': only_b, 'both_wrong': both_wrong,
        'n_discordant_pairs': n_discordant, 'mcnemar_exact_p_value': p_value,
        'interpretation': 'p >= 0.05 means no statistically significant difference between the two KB versions on '
                           'this 30-question set was detected -- consistent with "overall retrieval accuracy did '
                           'not improve" rather than inferring this from marginal 20/30 vs 20/30 counts alone.',
    }


def regulatory_factual_accuracy_review():
    """Checked ONLY where this engagement independently read the cited
    source document in full. All other entries explicitly marked
    not-independently-verified -- never assumed correct by omission."""
    return {
        1: {'citation_check': 'ERROR', 'detail': 'The 20 mSv/yr (5-yr avg)/50 mSv single-year limit VALUE is '
            'correctly stated and matches NRRC-R-01 Art. 22 (independently verified in full this engagement). '
            'However the entry attributes this to "NRRC-R-01-SR02" -- SR02 was independently confirmed (Phase '
            '3A/3B) to NOT set dose-limit values; it supplies compliance-VERIFICATION methodology only. The '
            'correct citation for the limit value is R-01 Art. 22, not SR02. This is a real citation error, '
            'not a retrieval problem -- the right TOPIC is retrieved, but the KB entry itself cites the wrong document for the number.'},
        2: {'citation_check': 'NOT_INDEPENDENTLY_VERIFIED', 'detail': 'Generic NRRC legal-framework claim; not specific enough to be '
            'independently checked against a single article, and the specific source page was not read in full this engagement.'},
        3: {'citation_check': 'NOT_INDEPENDENTLY_VERIFIED', 'detail': 'IAEA SSG-46 p.14 was not read in full during this engagement; '
            'the claim (anomaly detection vs. normal fluctuation) is a reasonable paraphrase of the KIND of content such a document '
            'would contain, but the specific page/claim pairing is unverified.'},
        4: {'citation_check': 'NOT_INDEPENDENTLY_VERIFIED', 'detail': 'SDAIA/NDMO Standards p.8 was not read in full during this '
            'engagement (note: the paper\'s own reference list removed an NDMO citation earlier in this engagement for lack of a '
            'confirmable public link at that time -- this KB entry\'s URL was not re-checked against that finding).'},
        5: {'citation_check': 'NOT_INDEPENDENTLY_VERIFIED', 'detail': 'NCA OTCC-1:2022 p.3 was not read in full during this engagement.'},
        6: {'citation_check': 'CONFIRMED_ACCURATE', 'detail': 'NRRC-R-01-SR03 was independently read IN FULL this engagement '
            '(Phase 3B). Its Section 4 ("General Requirements") does require the authorized person to establish and implement a QC '
            'program ensuring reliable equipment performance -- this entry\'s claim and citation are confirmed accurate.'},
        7: {'citation_check': 'NOT_INDEPENDENTLY_VERIFIED', 'detail': 'ICRP Publication 103 p.5 was not read in full during this engagement.'},
    }


def main():
    out = {
        'protocol': 'Experiment 6 -- frozen 30-question set per Phase2_Frozen_Experimental_Protocol.md, no author of '
                     'the question set scored it without disclosure (same person who authored it is also running this '
                     'automated scorer, which is disclosed here explicitly, per the frozen protocol\'s own rule)',
        'disclosure_no_independent_expert_review': 'No radiologist, Radiation Safety Officer, or regulatory lawyer has '
                                                     'reviewed any KB answer for clinical or legal correctness. All '
                                                     'regulatory-factual-accuracy findings below are bounded strictly '
                                                     'by what THIS engagement has independently read in full elsewhere '
                                                     '(NRRC-R-01, SR02, SR03, SR13) -- nothing more is claimed.',
        'retrieval_accuracy': {
            'original_6_entry_kb': score_kb_version(LIVE_KB_6_ORIGINAL, 'original (Phase 1, 6-of-7 entries)'),
            'corrected_7_entry_kb': score_kb_version(LIVE_KB_7, 'corrected (all 7 entries)'),
        },
        'regulatory_factual_accuracy_review': regulatory_factual_accuracy_review(),
        'note_on_six_entry_kb_label': 'The "original (6-of-7 entries)" label means this engagement\'s Phase 1 '
                                       'examination only recorded 6 of the live KB\'s 7 entries -- it is an '
                                       'INCOMPLETE HISTORICAL EVALUATION, not necessarily evidence that an earlier '
                                       'deployed version of the application itself had only 6 entries.',
        'csv_knowledge_base_note': 'The larger ALARAD_Knowledge_Base.csv (2818 rows) was NOT independently '
                                    're-evaluated in this round; this experiment\'s findings apply only to the 7 '
                                    'hard-coded entries in mockRepository.js\'s getKnowledgeBase(), and are not '
                                    'extrapolated to the CSV.',
    }
    out['paired_mcnemar_comparison_6_vs_7_entry'] = mcnemar_paired_comparison(
        out['retrieval_accuracy']['original_6_entry_kb']['per_question'],
        out['retrieval_accuracy']['corrected_7_entry_kb']['per_question'])
    with open(os.path.join(os.path.dirname(__file__), '..', 'results', 'raw', 'experiment6_results.json'), 'w') as fh:
        json.dump(out, fh, indent=2)
    ra = out['retrieval_accuracy']
    print(json.dumps({
        'original_6': {k: v for k, v in ra['original_6_entry_kb'].items() if k != 'per_question'},
        'corrected_7': {k: v for k, v in ra['corrected_7_entry_kb'].items() if k != 'per_question'},
    }, indent=2))
    print(json.dumps(out['regulatory_factual_accuracy_review'], indent=2))


if __name__ == '__main__':
    main()
