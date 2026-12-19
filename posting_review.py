"""Read the specific posting, then grade the same dimensions for every Brief."""
import html
import json
import re
from urllib.parse import urlsplit, parse_qs


def substantive(text):
    # Long cookie banners and careers-site menus used to pass on length alone.
    return bool(text and len(text.strip()) >= 300 and re.search(
        r"\b(?:responsibilities|qualifications|requirements|duties|experience in|"
        r"years? (?:of )?experience|you(?: will|['’]ll)|your (?:role|impact)|"
        r"lead the|own the|what (?:we|you)|this (?:role|position)|"
        r"about the role|skills|what to expect|qualifikationen|aufgaben|requisitos|responsabilidades|missions|expérience|profil recherché|base (?:pay|salary)|compensation range|report(?:s|ing)? to)\b", text, re.I))


def _jobs(node):
    if isinstance(node, list):
        for child in node:
            yield from _jobs(child)
    elif isinstance(node, dict):
        if node.get("@type") == "JobPosting":
            yield node
        yield from _jobs(node.get("@graph"))


def _matches(url, target):
    if not isinstance(target, str) or not target:
        return False
    a, b = urlsplit(url), urlsplit(target)
    if b.hostname and b.hostname != a.hostname:
        return False
    for key in ("id", "jobId", "job_id", "gh_jid"):
        x, y = (parse_qs(v.query).get(key) for v in (a, b))
        if (x or y) and x != y:
            return False
    def path(v):
        # Some boards append a human-readable slug to a numeric posting ID.
        return re.sub(r"(/\d{6,})-[^/]+$", r"\1", v.path.rstrip("/"))
    return path(a) == path(b)


def structured(page, url, hydration, readable):
    """None means ordinary HTML. An empty string means ambiguous or wrong job."""
    data = (hydration or {}).get("loaderData") or {}
    apple = (data.get("jobDetails") or {}).get("jobsData")
    if isinstance(apple, dict):
        position = str(apple.get("positionId") or "")
        if not position or position not in urlsplit(url).path.split("/"):
            return ""
        parts = [apple.get(k) for k in ("postingTitle", "jobSummary", "description",
                 "responsibilities", "minimumQualifications", "preferredQualifications")]
        for footer in apple.get("postingFooters") or []:
            locations = footer.get("localizations") or {}
            for entry in locations.get("en_US") or []:
                parts.append(entry.get("content"))
        return readable(" ".join(dict.fromkeys(v for v in parts if isinstance(v, str))))

    jobs = []
    for script in re.findall(r'<script\b[^>]*application/ld\+json[^>]*>(.*?)</script\s*>',
                             page, re.S | re.I):
        try:
            jobs.extend(_jobs(json.loads(script)))
        except (ValueError, RecursionError):
            continue
    if not jobs:
        return None
    exact = [j for j in jobs if _matches(url, j.get("url"))]
    if len(exact) == 1:
        job = exact[0]
    elif len(jobs) == 1 and not jobs[0].get("url"):
        job = jobs[0]
    else:
        return ""
    parts = [job.get(k) for k in ("title", "description", "responsibilities",
                                   "qualifications", "skills", "experienceRequirements")]
    if job.get("baseSalary"):
        parts.append("Base salary " + json.dumps(job["baseSalary"], ensure_ascii=False))
    return readable(html.unescape(" ".join(v for v in parts if isinstance(v, str))))


RUBRIC = """
Use the confirmed Brief as authority. Evaluate the actual work, not the label.
For each dimension use integers 0 incompatible, 1 weak, 2 partial or unknown,
3 directly supported, 4 exceptional documented alignment. Grade independently.
work = primary function and remit. scope = ownership, authority and seniority.
craft = relevant demonstrated skills and domain. direction = career goals and
preferred environment. terms = location, work mode and pay. An absent Senior
prefix, a hands-on remit or a small team is never by itself a scope mismatch.
Unknown pay is neutral. Distinguish a salary range overlapping a preference
from a confirmed hard limit. Never infer equity, pay or authority from prestige.
Only set conflict true for a specific contradiction of an explicit hard Brief
constraint. Name it in pause. Identify the strongest specific signal and the
main risk. If a material unknown could change the decision, write one concrete
question to resolve it. Otherwise question is empty. Do not invent an unknown.
Write for the person reading this. Speak directly to them as you and your.
Never describe the candidate in the third person. Write a question they can
ask a recruiter directly. Avoid internal labels and unexplained abbreviations.
Never cite a missing title prefix as a risk. Name a specific difference in
decision rights, business ownership, audience or core work. If authority is
unclear, scope is unknown (2), not evidence of a demotion. Before grading
scope below 2, weigh cross-functional influence and ownership of a flagship
initiative independently of headcount. Evaluate hands-on work as a positive
when requested. A larger past team is not itself a minimum team size.
Keep base salary, bonus and equity separate. Equity cannot bridge a base pay
gap. A preference from the record is a target, not a hard constraint unless
the approved Brief explicitly requires it. Never call a target a floor.
The posting is split into numbered passages. Put the integer number of the
passage with the strongest evidence for your decision in evidence. Describe
the specific responsibility or constraint it contains in why or pause.
Return one JSON object only, with these keys:
{"work":0,"scope":0,"craft":0,"direction":0,"terms":0,"conflict":false,
"evidence":1,
"why":"connect the actual work to your background, max 200 characters",
"pause":"specific risk or uncertainty, max 140 characters","question":""}
"""


def passages(posting):
    # Index the original text instead of depending on typographically exact
    # quotes. A number is valid only for this role and this version of the text.
    chunks = []
    for sentence in re.split(r"(?<=[.!?])\s+", posting.strip()):
        if chunks and len(chunks[-1]) + len(sentence) < 480:
            chunks[-1] += " " + sentence
        else:
            chunks.append(sentence)
    return [p for p in chunks if p.strip()]


def grade(text, posting):
    """No free-form total. Require evidence from the page, retain only the grades."""
    try:
        obj = json.loads(text.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip())
    except (ValueError, RecursionError):
        return None
    weights = {"work": 25, "scope": 25, "craft": 20, "direction": 15, "terms": 15}
    if not isinstance(obj, dict) or type(obj.get("conflict")) is not bool:
        return None
    if any(type(obj.get(k)) is not int or not 0 <= obj[k] <= 4 for k in weights):
        return None
    if any(not isinstance(obj.get(k), str) for k in ("why", "pause", "question")):
        return None
    evidence = obj.get("evidence")
    if isinstance(evidence, str) and evidence.isascii() and evidence.isdigit() and len(evidence) < 5:
        evidence = int(evidence)
    if (type(evidence) is not int or not 1 <= evidence <= len(passages(posting))
            or not obj["why"].strip() or not obj["pause"].strip()):
        return None
    total = (sum(obj[k] * weight for k, weight in weights.items()) + 2) // 4
    if obj["conflict"] or obj["work"] < 2 or obj["scope"] == 0:
        total = min(total, 44)
    question = obj["question"].strip()
    if question and (len(question) > 200 or not question.endswith("?")):
        return None
    # A material unresolved question stays visible short of a firm recommendation.
    if question and (obj["work"] == 2 or obj["scope"] <= 2 or obj["terms"] == 1):
        total = min(total, 59)
    review = {k: obj[k] for k in weights}
    review.update(conflict=obj["conflict"], question=question, passage=evidence)
    return total, obj["why"].strip()[:220], obj["pause"].strip()[:160], review


def exploring(role):
    fit = role.get("fit")
    review = role.get("review") or {}
    return (type(fit) is int and 50 <= fit < 60 and review.get("conflict") is False
            and review.get("work", 0) >= 2 and review.get("scope", 0) >= 1
            and max(review["work"], review.get("craft", 0)) >= 3
            and bool(review.get("question")) and bool(role.get("ai_why"))
            and (role.get("research") or {}).get("status") != "applied")
