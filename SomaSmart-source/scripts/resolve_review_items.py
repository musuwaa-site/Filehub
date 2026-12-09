"""Publish independently clarified practice alongside immutable source questions."""
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ('questionIds','reviewOnlyItems','maximumMarks','completeScoredPaper','scoringTotal',
          'sourceInstructions','allTranscribedQuestionIds','draftQuestionIds','excludedQuestions')


def reset(data):
    data['questions'] = [q for q in data['questions'] if not q.get('reviewResolution')]
    for paper in data['papers']:
        base = paper.pop('reviewResolutionBase', None)
        if base:
            for field in FIELDS:
                if field in base:
                    paper[field] = base[field]
                else:
                    paper.pop(field, None)


def apply(data):
    proposals = {}
    for name in ('kiswahili','physics','geography','sciences','languages','mathbusiness'):
        rows = json.loads((ROOT / f'content/resolutions/{name}.json').read_text())
        if proposals.keys() & rows.keys():
            raise ValueError('Duplicate resolution IDs')
        proposals.update(rows)
    pending = {q['id'] for p in data['papers'] for q in p.get('reviewOnlyItems',[])}
    if pending != proposals.keys():
        raise ValueError(f'Resolution inventory mismatch: {pending ^ proposals.keys()}')
    for paper in data['papers']:
        items = paper.get('reviewOnlyItems',[])
        if not items:
            continue
        paper['reviewResolutionBase'] = {field:copy.deepcopy(paper[field]) for field in FIELDS if field in paper}
        for original in items:
            patch = proposals[original['id']]
            if patch['type'] not in ('mcq','matching','short','calculation','essay'):
                raise ValueError('Unsupported resolution format')
            for required in ('answerKey','markingGuide','feedbackExplanation','practiceClarification'):
                if not patch.get(required):
                    raise ValueError(f"Resolution lacks {required}: {original['id']}")
            q = copy.deepcopy(original)
            source_record = next((item for item in data['questions']
                                  if item['id'] == original['id'].removeprefix('practice-')), None)
            if source_record:
                q['topicIds'] = source_record['topicIds']
            q.pop('reviewOnly',None)
            q.pop('reviewKeyAvailable',None)
            q.pop('acceptedAnswerKeys',None)
            q.pop('acceptedMatchingAnswers',None)
            q.update(patch)
            q.update(groupId='clarified-'+q['id'], parentQuestionId=None)
            q.update(verificationStatus='verified', verificationScope='Original page checked; independent practice clarification and answer', originalSourceTextSha256=original.get('sourceTextSha256'), originalSourceItemId=original['id'], reviewResolution=True, maximumMarks=len(q.get('pairs',[])) if q['type']=='matching' else 1,
                     markIncrement=0.5 if q['type'] in ('short','calculation','essay') else 1,
                     sourceIssueResolution='Independent SomaSmart clarification displayed before answering',
                     marksProvenance='Independent SomaSmart practice points',
                     solutionProvenance='Independent SomaSmart practice solution')
            # Printed wording and all media remain bound to their original digest.
            from source_integrity import text_hash
            q['sourceTextSha256'] = text_hash(q)
            data['questions'].append(q)
            paper['questionIds'].append(q['id'])
        lookup = {q['id']:q for q in data['questions']}
        paper['questionIds'] = [identifier for identifier in paper['practiceOrder'] if identifier in paper['questionIds']]
        paper.update(reviewOnlyItems=[], maximumMarks=sum(lookup[i]['maximumMarks'] for i in paper['questionIds']),
                     completeScoredPaper=True, draftQuestionIds=[], excludedQuestions=[],
                     allTranscribedQuestionIds=list(paper['questionIds']))
        paper['scoringTotal'] = paper['maximumMarks']
        paper['sourceInstructions'] = [*paper.get('sourceInstructions',[]),
            'SomaSmart adds independently clarified practice for defective source items. Each clarified response is worth one practice point, or one point per matching pair. The displayed total includes these practice points.']
