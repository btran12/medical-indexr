import re

DEFAULT_STOP_WORDS = {
    'a', 'an', 'and', 'are', 'as', 'at', 'be', 'by', 'for', 'from', 'in', 'into',
    'is', 'of', 'on', 'or', 'the', 'to', 'via', 'with', 'without', 'w', 'wo',
    'due', 'other', 'specified', 'unspecified', 'not', 'elsewhere', 'classified',
    'nec', 'nos', 'use', 'using', 'than', 'through', 'between', 'multiple'
}

MEDICAL_SYNONYMS = {
    'abd': 'abdomen',
    'abdom': 'abdomen',
    'autol': 'autologous',
    'cereb': 'cerebral',
    'com': 'common',
    'defib': 'defibrillator',
    'dev': 'device',
    'endo': 'endoscopic',
    'hep': 'hepatic',
    'intracard': 'intracardiac',
    'l': 'left',
    'oth': 'other',
    'pacer': 'pacemaker',
    'perc': 'percutaneous',
    'r': 'right',
    'sub': 'substitute',
    'vent': 'ventricle',
    'vess': 'vessel'
}

TOKEN_RE = re.compile(r"[a-zA-Z0-9]+(?:'[a-zA-Z0-9]+)?")


def singularize(token):
    if len(token) <= 4:
        return token
    if token.endswith('ies'):
        return f"{token[:-3]}y"
    if token.endswith('sses'):
        return token[:-2]
    if (
        token.endswith('s')
        and not token.endswith('ss')
        and not token.endswith('us')
        and not token.endswith('is')
        and not token.endswith('ous')
    ):
        return token[:-1]
    return token


def normalize_token(raw_token):
    lowered = raw_token.lower().strip("'")
    return singularize(MEDICAL_SYNONYMS.get(lowered, lowered))


def tokenize_description(description, min_token_length=2):
    tokens = set()
    for match in TOKEN_RE.finditer(description or ''):
        token = normalize_token(match.group(0))
        if len(token) < min_token_length:
            continue
        if token in DEFAULT_STOP_WORDS:
            continue
        tokens.add(token)
    return sorted(tokens)
