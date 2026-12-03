"""Where GuildFM plays, as every prompt describes it to the AI.

The Guild is a co-working space: the people in it work for lots of different companies, so
nothing the AI writes should treat them as one company's staff, with teams, bosses or news of
their own."""

PLACE = (
    "the Guild, a co-working space in the UK where people from lots of different companies work "
    "side by side. They don't share an employer, so never talk as if they did: no teams, "
    "departments, bosses or company news"
)


def placed(template: str) -> str:
    """`template` with `{place}` filled in, its other fields left for `format` later."""
    return template.replace("{place}", PLACE)
