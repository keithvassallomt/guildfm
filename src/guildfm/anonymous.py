"""Someone with Announce my requests turned off is anonymous. The DJ doesn't say their name, and
the queue, the songs played today and the queue's activity show "Anonymous" in its place. The
admins still see who, as "Priya (Anonymous)", and so do they, beside their own requests."""

from guildfm.models import Role, User

ANONYMOUS = "Anonymous"


def sees_who(viewer: User, requester_id: int) -> bool:
    """Whether `viewer` sees who an anonymous requester is: the admins do, and so do they."""
    return viewer.role == Role.ADMIN or viewer.id == requester_id


def named(requester: User) -> str:
    """An anonymous requester's name, for those who see who: "Priya (Anonymous)"."""
    return f"{requester.display_name} ({ANONYMOUS})"
