"""Shared tree choice lists and condition labels; standard library only."""


def choices(value):
    return value if isinstance(value, list) else [value]


def condition(rule):
    if "condition" in rule:
        return rule["condition"]
    parts = []
    for key, joiner in (("when", " and "), ("all", " and "), ("any", " or ")):
        if rule.get(key):
            parts.append(
                joiner.join(
                    f"{q} = {' / '.join(choices(c))}" for q, c in rule[key].items()
                )
            )
    return " and ".join(parts) or "otherwise"
