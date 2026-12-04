from fastapi.testclient import TestClient

from tests.fakes import FakeOpenAI
from tests.helpers import ADMIN, sign_in

DELLA = {"name": "Della", "personality": "Warm northern host.", "voice": "marin"}


def make_station(client: TestClient, **dj) -> dict:
    body = {"name": "Lunchtime Grooves", "description": "Upbeat soul.", "djs": [DELLA | dj]}
    response = client.post("/api/stations", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def save(client: TestClient, station: dict, **dj) -> None:
    """Save the station with its DJ changed."""
    body = {"name": station["name"], "description": station["description"]}
    djs = [DELLA | {"id": station["djs"][0]["id"]} | dj]
    client.put(f"/api/stations/{station['id']}", json=body | {"djs": djs}).raise_for_status()


def settle(client: TestClient) -> None:
    client.portal.call(client.app.state.avatars.settle)
    client.portal.call(client.app.state.covers.settle)


def dj_of(client: TestClient, station: dict) -> dict:
    return client.get(f"/api/stations/{station['id']}").json()["djs"][0]


def avatars(openai: FakeOpenAI) -> list[str]:
    """The prompts for DJs' avatars OpenAI was asked to paint, leaving out covers."""
    return [
        image["prompt"] for image in openai.images if image["prompt"].startswith("Square avatar")
    ]


def test_a_new_dj_gets_an_avatar(client: TestClient, openai: FakeOpenAI) -> None:
    sign_in(client, *ADMIN)
    made = make_station(client, look="Silver quiff, round glasses.")
    assert made["djs"][0]["art_url"] is None  # painted in the background
    settle(client)

    dj = dj_of(client, made)
    assert dj["look"] == "Silver quiff, round glasses."
    url = dj["art_url"]
    assert url.startswith("/media/dj-avatars/") and url.endswith(".webp")
    (asked,) = avatars(openai)
    number = next(n for n, image in enumerate(openai.images, 1) if image["prompt"] == asked)
    assert client.get(url).content == openai.painted(number)
    assert asked.startswith("Square avatar of Della, a radio DJ. Who they are: Warm northern")
    assert "How they look: Silver quiff, round glasses." in asked
    assert "head and shoulders" in asked and "cropped to a circle" in asked
    assert "No text, letters or logos" in asked
    assert "Not a likeness of any real person" in asked
    assert "gouache" in asked  # style B, Painted, for every DJ
    # In the list of DJs too.
    (listed,) = client.get("/api/djs").json()
    assert (listed["look"], listed["art_url"]) == ("Silver quiff, round glasses.", url)


def test_without_a_look_its_painted_from_the_name_and_personality(client, openai) -> None:
    sign_in(client, *ADMIN)
    make_station(client)
    settle(client)
    (asked,) = avatars(openai)
    assert "Warm northern host." in asked
    assert "How they look" not in asked


def test_a_new_look_paints_a_new_avatar_but_a_new_personality_doesnt(client, openai) -> None:
    sign_in(client, *ADMIN)
    made = make_station(client)
    settle(client)
    first = dj_of(client, made)["art_url"]

    save(client, made, personality="Brisk and breezy.")
    settle(client)
    assert len(avatars(openai)) == 1  # Della keeps her face
    assert dj_of(client, made)["art_url"] == first

    save(client, made, personality="Brisk and breezy.", look="Red bob, big earrings.")
    settle(client)
    assert len(avatars(openai)) == 2
    assert "How they look: Red bob, big earrings." in avatars(openai)[1]
    second = dj_of(client, made)["art_url"]
    assert second != first
    assert client.get(first).status_code == 404  # the old one's gone


def test_the_one_dj_form_leaves_the_look_alone(client, openai) -> None:
    sign_in(client, *ADMIN)
    made = make_station(client, look="Red bob.")
    settle(client)
    body = {"name": made["name"], "description": made["description"], "dj": True}
    one_dj = body | {"dj_id": made["djs"][0]["id"], "dj_name": "Della", "personality": "Warm."}
    client.put(f"/api/stations/{made['id']}", json=one_dj).raise_for_status()
    settle(client)
    assert dj_of(client, made)["look"] == "Red bob."
    assert len(avatars(openai)) == 1


def test_another_avatar_from_the_unsaved_look(client: TestClient, openai: FakeOpenAI) -> None:
    sign_in(client, *ADMIN)
    made = make_station(client)
    settle(client)
    first = dj_of(client, made)["art_url"]
    dj_id = made["djs"][0]["id"]

    response = client.post(f"/api/djs/{dj_id}/avatar", json={"look": " Ginger beard. "})
    assert response.status_code == 200, response.text
    url = response.json()["art_url"]
    assert url != first and client.get(first).status_code == 404
    assert "How they look: Ginger beard." in avatars(openai)[1]
    # Kept straight away, like another cover, but the look isn't saved until the station is.
    assert dj_of(client, made)["art_url"] == url
    assert dj_of(client, made)["look"] == ""

    # Saving the look it was painted from doesn't paint another; another look does.
    save(client, made, look="Ginger beard.")
    settle(client)
    assert len(avatars(openai)) == 2
    save(client, made, look="Ginger beard and a flat cap.")
    settle(client)
    assert len(avatars(openai)) == 3


def test_another_avatar_from_the_saved_look(client: TestClient, openai: FakeOpenAI) -> None:
    sign_in(client, *ADMIN)
    made = make_station(client, look="Red bob.")
    settle(client)
    client.post(f"/api/djs/{made['djs'][0]['id']}/avatar").raise_for_status()
    assert "How they look: Red bob." in avatars(openai)[1]


def test_when_openai_cant_paint_the_dj_carries_on(client, openai: FakeOpenAI) -> None:
    sign_in(client, *ADMIN)
    openai.images_down = True
    made = make_station(client)
    settle(client)
    assert dj_of(client, made)["art_url"] is None
    response = client.post(f"/api/djs/{made['djs'][0]['id']}/avatar", json={"look": ""})
    assert response.status_code == 502
    assert "No new avatar this time" in response.json()["detail"]


def test_djs_without_avatars_get_them_at_startup(client, openai: FakeOpenAI) -> None:
    sign_in(client, *ADMIN)
    openai.images_down = True
    made = make_station(client)
    settle(client)
    openai.images_down = False
    client.portal.call(client.app.state.avatars.fill_in)
    assert dj_of(client, made)["art_url"] is not None


def test_painting_another_needs_create_stations(client: TestClient, people, openai) -> None:
    sign_in(client, *ADMIN)
    made = make_station(client)
    settle(client)
    sign_in(client, *people["user"])
    response = client.post(f"/api/djs/{made['djs'][0]['id']}/avatar", json={"look": "Hat."})
    assert response.status_code == 403
    sign_in(client, *ADMIN)
    assert client.post("/api/djs/999/avatar", json={"look": "Hat."}).status_code == 404
