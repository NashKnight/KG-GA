"""Parse GitHub issue and PR references in search topics and tool arguments."""
import re

_PREFIX = r'(?<![a-z0-9_])(?:issues?|pulls?|pr|工单|编号|合并请求)[/:\s：]*'
_MARKER = rf'(?:{_PREFIX}[#＃]?|[#＃])\s*'
_ID = r'[0-9]+\b(?!\.[0-9]|年|月|日|轮)'
_MORE = rf'(?:\s*[,，、]\s*(?:{_MARKER})?{_ID})*'
_LIST = re.compile(rf'(?:{_MARKER})?{_ID}{_MORE}', re.I | re.ASCII)
_REFERENCE = re.compile(rf'{_MARKER}{_ID}{_MORE}', re.I | re.ASCII)


def numbers(topic):
    """Allow bare IDs only when the whole topic is a number or list."""
    text = str(topic).strip()
    groups = [text] if _LIST.fullmatch(text) else _REFERENCE.findall(text)
    return re.findall(r'[0-9]+', ' '.join(groups))


def issue_ids(values):
    if isinstance(values, (str, int)):
        values = [values]
    ids = set()
    for value in values:
        found = numbers(value)
        if not found:
            raise ValueError('Expected an issue or PR number')
        ids.update(found)
    return ids
