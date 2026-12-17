"""What Mags is told, and the help as Mags reads it (mags/brief.py, mags/manual.py)."""

from datetime import datetime
from zoneinfo import ZoneInfo

from guildfm.mags.brief import areas_for, instructions, own_tools, permissions
from guildfm.mags.manual import read, topics
from guildfm.models import Role, User
from guildfm.permissions import Permission

NOW = datetime(2026, 12, 17, 9, 5, tzinfo=ZoneInfo("Europe/London"))


def person(role: Role, name: str = "Sam Okafor") -> User:
    return User(username="sam", display_name=name, role=role)


def readable(user: User):
    return [topic for topic in topics() if topic.readable(permissions(user))]


def test_mags_knows_who_is_asking_and_what_they_can_do() -> None:
    curator = person(Role.CURATOR)
    told = instructions(curator, NOW, readable(curator))
    assert "Sam Okafor, a curator, who looks after the music" in told
    assert "Thursday 17 December 2026, 09:05" in told
    assert "plan line-ups" in told and "delete accounts" not in told
    assert "\n  - stations:" in told and "\n  - users:" not in told
    assert "\u2014" not in told  # no em dashes, as the house style has it


def test_curators_arent_offered_admins_areas() -> None:
    assert areas_for(person(Role.CURATOR)) == [
        "playback",
        "queue",
        "playlists",
        "stations",
        "lineups",
        "jingles",
        "me",
    ]
    assert "users" in areas_for(person(Role.ADMIN))
    opening = own_tools(areas_for(person(Role.CURATOR)), [])[0]
    assert "users" not in opening["parameters"]["properties"]["area"]["enum"]


def test_the_help_lists_only_what_they_can_read() -> None:
    curator = person(Role.CURATOR)
    told = instructions(curator, NOW, readable(curator))
    assert "- making-a-station: Making a station" in told
    assert "[/radio/new, /radio/:id]" in told
    assert "- settings:" not in told
    assert "- settings:" in instructions(person(Role.ADMIN), NOW, readable(person(Role.ADMIN)))


def test_a_topic_reads_as_the_person_would_see_it_on_a_computer() -> None:
    (users,) = [topic for topic in topics() if topic.id == "users"]
    text = read(users, frozenset(Permission))
    assert text.startswith("# People and roles\n\n")
    assert "shot:" not in text and ":::" not in text
    assert "Choose **User**, **Curator**, **Admin** or **Kiosk** beside them." in text
    assert "Tap the arrow beside them." not in text  # the phone's way
    assert "What GuildFM is (help topic welcome)" in text


def test_parts_for_other_roles_are_left_out() -> None:
    needs = [t for t in topics() if ":::" in t.text and "needs change_settings" in t.text]
    assert needs
    topic = needs[0]
    curator = permissions(person(Role.CURATOR))
    admin = frozenset(Permission)
    assert len(read(topic, curator)) < len(read(topic, admin))
