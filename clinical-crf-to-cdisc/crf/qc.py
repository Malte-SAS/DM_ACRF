from collections import Counter
import re


def report(r):
    issues = r.issues + [dict(code="ESTIMATED_PAGES", location=r.filename)]
    paths = {b["location"] for b in r.blocks}
    counts = Counter(o.DP_ID for o in r.occurrences)
    if not counts:
        issues.append(dict(code="NO_POINTS",location=r.filename))
    for o in r.occurrences:
        p = r.points[o.DP_ID]
        def flag(code):
            issues.append(dict(code=code,location=o.LOCATION,dp=p.DP_ID))
        if not p.FIELD.strip():
            flag("EMPTY_FIELD")
        if counts[p.DP_ID]>1:
            flag("DUPLICATE")
        if p.RESPONSE_TYPE == "UNKNOWN":
            flag("UNKNOWN_TYPE")
        if p.RESPONSE_TYPE in ("SINGLE","MULTIPLE") or re.search("单选|多选",o.SOURCE_PROMPT):
            if len(p.RESPONSE_OPTIONS)<2 or not all(x.strip() for x in p.RESPONSE_OPTIONS):
                flag("OPTIONS_INCOMPLETE")
        if not (o.SOURCE_FILE and o.SOURCE_FILE==r.filename and r.sha256 and o.LOCATION in paths):
            flag("TRACE_MISSING")
    return issues
