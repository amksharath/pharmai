"""The navigation menu: Master / Transaction / Query / Report / Utility / Others.

Categories are the six program groups. Each module adds its programs with
register_program() when it is built; until then every group is empty, so the dashboard
is blank. A program: code (5 chars: category + panel + number), name, url.
"""

CATEGORIES = [
    {'cat': 0, 'key': 'master', 'title': 'Master'},
    {'cat': 1, 'key': 'transaction', 'title': 'Transaction'},
    {'cat': 2, 'key': 'query', 'title': 'Query'},
    {'cat': 3, 'key': 'report', 'title': 'Report'},
    {'cat': 4, 'key': 'utility', 'title': 'Utility'},
    {'cat': 5, 'key': 'others', 'title': 'Others'},
]

_PROGRAMS = []


def register_program(cat, code, name, url):
    _PROGRAMS.append({'cat': cat, 'code': code, 'name': name, 'url': url})


def build_menu(user):
    """Categories with the programs this user may open. (Rights come with the first module.)"""
    out = []
    for c in CATEGORIES:
        items = [p for p in _PROGRAMS if p['cat'] == c['cat']]
        out.append({'key': c['key'], 'title': c['title'], 'items': items})
    return out
