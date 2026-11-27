"""
Pre-deploy hardening and the spec gaps from EXTRAS.md:

* supplier profile (blueprint C, D, H): suppliers edit their own, owners read the public fields
* the feedback acidity cap is enforced on the server, not only asked for in the prompt
* generation still works when embeddings are down, without leaking provider errors
* the provider request only routes to endpoints that honour the JSON schema
* embeddings can be pointed at a different API (blueprint F fallback)
* behind a proxy, rate limits key on the visitor, not the proxy
* the AI provider check script
"""
import json
import uuid

import pytest

pytestmark = pytest.mark.usefixtures("app")


# Supplier profile --------------------------------------------------------------------

PROFILE = {
    "company_name": "Highlands Green",
    "description": "Washed lots from Huila.",
    "location": "Pitalito",
    "region": "Huila",
    "country": "Colombia",
    "story": "Three generations of growers.",
    "photo_url": "https://images.example.com/farm.jpg",
    "contact_email": "hello@highlands.example",
    "website": "https://highlands.example",
}


def test_supplier_reads_and_updates_their_own_profile(client, make):
    supplier = make.user("SUPPLIER", "Old Name")
    h = supplier["headers"]

    assert client.get("/api/supplier/profile", headers=h).get_json()["company_name"] == "Old Name"
    resp = client.patch("/api/supplier/profile", json=PROFILE, headers=h)
    assert resp.status_code == 200, resp.get_json()
    saved = client.get("/api/supplier/profile", headers=h).get_json()
    assert {k: saved[k] for k in PROFILE} == PROFILE
    assert saved["id"] == supplier["supplier_id"]


def test_partial_update_leaves_other_fields_alone_and_blank_clears(client, make):
    supplier = make.user("SUPPLIER", "Roaster")
    h = supplier["headers"]
    client.patch("/api/supplier/profile", json=PROFILE, headers=h)

    client.patch("/api/supplier/profile", json={"story": "New story."}, headers=h)
    after = client.get("/api/supplier/profile", headers=h).get_json()
    assert after["story"] == "New story." and after["region"] == "Huila"

    client.patch("/api/supplier/profile", json={"photo_url": "", "website": None}, headers=h)
    cleared = client.get("/api/supplier/profile", headers=h).get_json()
    assert cleared["photo_url"] is None and cleared["website"] is None and cleared["country"] == "Colombia"


@pytest.mark.parametrize("body,field", [
    ({"photo_url": "http://insecure.example.com/x.jpg"}, "photo_url"),
    ({"photo_url": "javascript:alert(1)"}, "photo_url"),
    ({"photo_url": "https://x.example/" + "a" * 500}, "photo_url"),
    ({"website": "ftp://files.example"}, "website"),
    ({"contact_email": "not-an-email"}, "contact_email"),
    ({"company_name": ""}, "company_name"),
    ({"company_name": "   "}, "company_name"),
    ({"story": "x" * 4001}, "story"),
])
def test_invalid_profile_values_are_rejected(client, make, body, field):
    supplier = make.user("SUPPLIER", "Roaster")
    resp = client.patch("/api/supplier/profile", json=body, headers=supplier["headers"])
    assert resp.status_code == 422
    assert field in resp.get_json()["fields"]
    assert client.get("/api/supplier/profile", headers=supplier["headers"]).get_json()["company_name"] == "Roaster"


def test_the_supplier_comes_from_the_token_not_the_body(client, make):
    a = make.user("SUPPLIER", "A")
    b = make.user("SUPPLIER", "B")
    client.patch("/api/supplier/profile", json={"company_name": "Renamed", "id": b["supplier_id"],
                                                "user_id": b["id"]}, headers=a["headers"])
    assert client.get("/api/supplier/profile", headers=a["headers"]).get_json()["company_name"] == "Renamed"
    assert client.get("/api/supplier/profile", headers=b["headers"]).get_json()["company_name"] == "B"


def test_owners_cannot_use_the_supplier_profile_routes(client, make):
    owner = make.user("OWNER", "Cafe")
    assert client.get("/api/supplier/profile", headers=owner["headers"]).status_code == 403
    assert client.patch("/api/supplier/profile", json={"story": "x"}, headers=owner["headers"]).status_code == 403
    assert client.get("/api/supplier/profile").status_code == 401


def test_owners_see_public_fields_only(client, make):
    supplier = make.user("SUPPLIER", "Roaster")
    client.patch("/api/supplier/profile", json=PROFILE, headers=supplier["headers"])
    owner = make.user("OWNER", "Cafe")

    public = client.get(f"/api/suppliers/{supplier['supplier_id']}", headers=owner["headers"]).get_json()
    assert public["business_name"] == "Highlands Green"
    assert public["story"] == "Three generations of growers."
    assert public["country"] == "Colombia" and public["photo_url"].startswith("https://")
    for private in ("contact_email", "website", "user_id", "company_name"):
        assert private not in public, private
    listed = client.get("/api/suppliers", headers=owner["headers"]).get_json()["items"]
    assert all("contact_email" not in s for s in listed)


def test_the_database_refuses_a_non_https_photo_even_without_the_api(app, make):
    from sqlalchemy import text
    from sqlalchemy.exc import IntegrityError
    from app.extensions import db

    supplier = make.user("SUPPLIER", "Roaster")
    with app.app_context():
        with pytest.raises(IntegrityError):
            db.session.execute(text("UPDATE suppliers SET photo_url = 'http://x' WHERE id = :id"),
                               {"id": supplier["supplier_id"]})
            db.session.commit()
        db.session.rollback()


# Acidity cap enforced on the server ------------------------------------------------------

@pytest.fixture
def milk_owner(make):
    """An owner whose milk feedback produced acidity_max 4.0, plus beans on both sides of it."""
    from app.extensions import db
    from app.models import OwnerProfile

    owner = make.user("OWNER", "Latte Bar")
    with make.app.app_context():
        profile = OwnerProfile.query.filter_by(user_id=uuid.UUID(owner["id"])).one()
        profile.taste_adjustments = {"milk": {"acidity_max": 4.0}}
        db.session.commit()

    supplier = make.user("SUPPLIER", "Roaster")
    sid = supplier["supplier_id"]
    return {
        "owner": owner,
        "low_a": make.bean(sid, "Brazil Santos", acidity=3, body=8, sweetness=7),
        "low_b": make.bean(sid, "Sumatra", acidity=3.5, body=9, sweetness=5),
        "edge": make.bean(sid, "Exactly Four", acidity=4, body=6, sweetness=6),
        "high": make.bean(sid, "Kenya AA", acidity=9, body=6, sweetness=7),
        "supplier": supplier,
    }


def draft(*pairs, applied=None):
    return {
        "blend_name": "Latte Base",
        "description": "A smooth, low-acidity base for milk drinks.",
        "recipe": [{"coffee_bean_id": b, "percentage": p} for b, p in pairs],
        "reasoning": "Chocolatey and heavy.",
        "applied_feedback": applied or [],
    }


def test_beans_over_the_acidity_cap_are_never_offered_to_the_model(client, ai, milk_owner):
    m = milk_owner
    ai.queue(draft((m["low_a"], 60), (m["low_b"], 40)))
    resp = client.post("/api/ai/generate-blend", json={"prompt": "latte base", "style": "milk"},
                       headers=m["owner"]["headers"])
    assert resp.status_code == 200, resp.get_json()

    prompt = json.dumps(ai.calls[0])
    assert m["high"] not in prompt, "a bean above the cap was offered"
    assert m["low_a"] in prompt and m["edge"] in prompt, "beans at or under the cap must still be offered"

    applied = resp.get_json()["draft"]["applied_feedback"]
    assert applied[0].startswith("Used only beans with acidity of 4 or less")
    assert "milk" in applied[0]


def test_a_model_that_picks_a_capped_bean_is_rejected(client, ai, milk_owner):
    m = milk_owner
    ai.queue(draft((m["high"], 50), (m["low_a"], 50)))
    resp = client.post("/api/ai/generate-blend", json={"prompt": "latte", "style": "milk"},
                       headers=m["owner"]["headers"])
    assert resp.status_code == 422
    assert len(ai.calls) == 2, "one retry, then give up"


def test_the_cap_only_applies_to_its_brew_style(client, ai, milk_owner):
    m = milk_owner
    ai.queue(draft((m["high"], 50), (m["low_a"], 50)))
    resp = client.post("/api/ai/generate-blend", json={"prompt": "bright espresso", "style": "espresso"},
                       headers=m["owner"]["headers"])
    assert resp.status_code == 200
    assert m["high"] in json.dumps(ai.calls[0])
    assert not any("acidity" in line.lower() for line in resp.get_json()["draft"]["applied_feedback"])


def test_the_models_own_restatement_of_the_rule_is_not_duplicated(client, ai, milk_owner):
    m = milk_owner
    ai.queue(draft((m["low_a"], 60), (m["low_b"], 40),
                   applied=["Kept acidity low for milk drinks", "Leaned on chocolate notes"]))
    applied = client.post("/api/ai/generate-blend", json={"prompt": "latte", "style": "milk"},
                          headers=m["owner"]["headers"]).get_json()["draft"]["applied_feedback"]
    assert len(applied) == 2
    assert applied[0].startswith("Used only beans with acidity")
    assert applied[1] == "Leaned on chocolate notes"


def test_with_too_few_beans_under_the_cap_it_falls_back_to_the_prompt(client, ai, make):
    from app.extensions import db
    from app.models import OwnerProfile

    owner = make.user("OWNER", "Latte Bar")
    with make.app.app_context():
        OwnerProfile.query.filter_by(user_id=uuid.UUID(owner["id"])).one().taste_adjustments = {
            "milk": {"acidity_max": 4.0}}
        db.session.commit()
    sid = make.user("SUPPLIER", "Roaster")["supplier_id"]
    only_low = make.bean(sid, "Only Low", acidity=3)
    high = make.bean(sid, "High", acidity=8)

    ai.queue(draft((only_low, 70), (high, 30), applied=["Reduced acidity as far as the catalog allows"]))
    resp = client.post("/api/ai/generate-blend", json={"prompt": "latte", "style": "milk"},
                       headers=owner["headers"])
    assert resp.status_code == 200
    prompt = json.dumps(ai.calls[0])
    assert high in prompt and "HARD CONSTRAINT" in prompt
    assert resp.get_json()["draft"]["applied_feedback"] == ["Reduced acidity as far as the catalog allows"]


# Embeddings outage -------------------------------------------------------------------

def test_generation_still_works_when_embeddings_are_down(client, ai, milk_owner, monkeypatch):
    from app.services import ai_service

    def broken(texts):
        raise ValueError("Embeddings endpoint returned 401: sk-or-secret-detail")

    monkeypatch.setattr(ai_service, "embed", broken)
    m = milk_owner
    ai.queue(draft((m["low_a"], 60), (m["low_b"], 40)))
    resp = client.post("/api/ai/generate-blend", json={"prompt": "latte", "style": "milk"},
                       headers=m["owner"]["headers"])
    assert resp.status_code == 200, resp.get_json()
    assert "sk-or-secret-detail" not in json.dumps(resp.get_json())

    gen = client.get(f"/api/ai/generations/{resp.get_json()['generation_id']}",
                     headers=m["owner"]["headers"]).get_json()
    assert gen["status"] == "OK"


# Provider request shape ---------------------------------------------------------------

class _Reply:
    def __init__(self, payload):
        self.status_code = 200
        self._payload = payload
        self.text = json.dumps(payload)

    def json(self):
        return self._payload


@pytest.fixture
def captured(monkeypatch):
    """Record every outgoing provider request (base URL, path, auth header, body)."""
    import httpx

    calls = []

    def post(self, path, json=None, **kwargs):
        calls.append({"base": str(self.base_url), "path": path,
                      "auth": self.headers.get("Authorization"), "body": json})
        if path == "/embeddings":
            return _Reply({"data": [{"index": i, "embedding": [0.0] * 1536} for i, _ in enumerate(json["input"])]})
        return _Reply({"choices": [{"message": {"content": '{"reply": "ok"}'}}]})

    monkeypatch.setattr(httpx.Client, "post", post)
    return calls


def test_chat_requests_require_providers_that_honour_the_schema(captured, monkeypatch):
    from app.services import ai_service

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test-key")
    ai_service.complete_json([{"role": "user", "content": "hi"}], {"type": "object"})
    body = captured[0]["body"]
    assert body["provider"] == {"require_parameters": True}
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True


def test_embeddings_use_openrouter_by_default(captured, monkeypatch):
    from app.services import ai_service

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-main")
    monkeypatch.delenv("EMBED_BASE_URL", raising=False)
    monkeypatch.delenv("EMBED_API_KEY", raising=False)
    ai_service.embed(["x"])
    assert captured[0]["base"].startswith("https://openrouter.ai/api/v1")
    assert captured[0]["auth"] == "Bearer sk-or-main"


def test_embeddings_can_go_to_a_separate_api_while_chat_stays_on_openrouter(captured, monkeypatch):
    from app.services import ai_service

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-main")
    monkeypatch.setenv("EMBED_BASE_URL", "https://api.openai.com/v1")
    monkeypatch.setenv("EMBED_API_KEY", "sk-embed-only")

    ai_service.embed(["x"])
    ai_service.complete_json([{"role": "user", "content": "hi"}], {"type": "object"})
    embed_call, chat_call = captured
    assert embed_call["base"].startswith("https://api.openai.com/v1") and embed_call["auth"] == "Bearer sk-embed-only"
    assert chat_call["base"].startswith("https://openrouter.ai/api/v1") and chat_call["auth"] == "Bearer sk-or-main"


# Behind a proxy -------------------------------------------------------------------------

@pytest.fixture
def proxied_client(app, monkeypatch):
    """The app as it would run on Railway/Render: one trusted proxy hop."""
    from werkzeug.middleware.proxy_fix import ProxyFix

    monkeypatch.setattr(app, "wsgi_app", ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1))
    return app.test_client()


def test_with_one_trusted_hop_each_visitor_gets_their_own_rate_limit(proxied_client):
    proxy_ip = {"REMOTE_ADDR": "10.0.0.1"}

    def signin(visitor):
        return proxied_client.post("/api/auth/guest", headers={"X-Forwarded-For": visitor},
                                   environ_overrides=proxy_ip).status_code

    assert [signin("198.51.100.1") for _ in range(6)] == [200] * 5 + [429]
    assert signin("198.51.100.2") == 200, "a second visitor behind the same proxy is not affected"


def test_a_client_cannot_spoof_its_way_past_the_trusted_hop(proxied_client):
    proxy_ip = {"REMOTE_ADDR": "10.0.0.1"}
    codes = [
        proxied_client.post("/api/auth/guest",
                            headers={"X-Forwarded-For": f"203.0.113.{i}, 198.51.100.9"},
                            environ_overrides=proxy_ip).status_code
        for i in range(6)
    ]
    # The proxy appends the real address last; the forged entries in front are ignored
    assert codes == [200] * 5 + [429]


def test_create_app_installs_proxy_fix_only_when_hops_are_configured(app, monkeypatch):
    from werkzeug.middleware.proxy_fix import ProxyFix

    from app import create_app
    from app.config import Development

    assert not isinstance(app.wsgi_app, ProxyFix), "the default test app trusts no proxy"
    monkeypatch.setattr(Development, "TRUSTED_PROXY_HOPS", 1)
    proxied = create_app("testing")
    assert isinstance(proxied.wsgi_app, ProxyFix)
    assert proxied.wsgi_app.x_for == 1 and proxied.wsgi_app.x_proto == 1


def test_proxy_hops_are_off_unless_configured(monkeypatch):
    import importlib

    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    from app import config
    importlib.reload(config)
    try:
        assert config.Base.TRUSTED_PROXY_HOPS == 0
    finally:
        importlib.reload(config)


# The provider check script ----------------------------------------------------------------

def _run_check(monkeypatch, capsys, *, dim=1536, blend=None, fail_embed=False):
    from app.services import ai_service
    from scripts import check_ai_provider

    def embed(texts):
        if fail_embed:
            raise ValueError("Embeddings endpoint returned 401: bad key")
        return [[0.0] * dim for _ in texts]

    def complete(messages, schema, model=None, temperature=0.3):
        if "reply" in schema.get("properties", {}):
            return {"reply": "It adds fruit and body."}, 10
        return blend, 20

    monkeypatch.setattr(ai_service, "embed", embed)
    monkeypatch.setattr(ai_service, "complete_json", complete)
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-v1-abcdefgh1234")
    monkeypatch.setattr("sys.argv", ["check_ai_provider"])
    check_ai_provider._results.clear()
    code = check_ai_provider.main()
    return code, capsys.readouterr().out


GOOD_BLEND = {
    "blend_name": "Night Shift",
    "description": "Chocolate-forward espresso with low acidity.",
    "recipe": [{"coffee_bean_id": "11111111-1111-4111-8111-111111111111", "percentage": 70},
               {"coffee_bean_id": "22222222-2222-4222-8222-222222222222", "percentage": 30}],
    "reasoning": "Brazil base, Sumatra body.",
    "applied_feedback": [],
}


def test_check_script_passes_with_a_working_provider(monkeypatch, capsys):
    code, out = _run_check(monkeypatch, capsys, blend=GOOD_BLEND)
    assert code == 0, out
    assert "3/3 checks passed" in out
    assert "sk-or-v1-abcdefgh1234" not in out and "…1234" in out


def test_check_script_fails_on_the_wrong_vector_size(monkeypatch, capsys):
    code, out = _run_check(monkeypatch, capsys, dim=3072, blend=GOOD_BLEND)
    assert code == 1
    assert "3072 dimensions" in out and "vector(1536)" in out


def test_check_script_fails_when_the_model_invents_bean_ids(monkeypatch, capsys):
    bad = {**GOOD_BLEND, "recipe": [{"coffee_bean_id": "99999999-9999-4999-8999-999999999999", "percentage": 60},
                                    {"coffee_bean_id": "11111111-1111-4111-8111-111111111111", "percentage": 40}]}
    code, out = _run_check(monkeypatch, capsys, blend=bad)
    assert code == 1 and "invented bean ids" in out


def test_check_script_fails_when_percentages_do_not_sum_to_100(monkeypatch, capsys):
    bad = {**GOOD_BLEND, "recipe": [{"coffee_bean_id": "11111111-1111-4111-8111-111111111111", "percentage": 60},
                                    {"coffee_bean_id": "22222222-2222-4222-8222-222222222222", "percentage": 30}]}
    code, out = _run_check(monkeypatch, capsys, blend=bad)
    assert code == 1 and "FAIL  blend JSON schema" in out


def test_check_script_reports_an_embeddings_failure(monkeypatch, capsys):
    code, out = _run_check(monkeypatch, capsys, blend=GOOD_BLEND, fail_embed=True)
    assert code == 1 and "FAIL  embeddings endpoint" in out and "401" in out


def test_check_script_demo_step_against_the_seeded_owner(app, ai, make, monkeypatch, capsys):
    """--demo: the real generation pipeline, the seeded demo owner, a fake model."""
    from app.extensions import db
    from app.models import OwnerProfile
    from scripts import check_ai_provider

    owner = make.user("OWNER", "Demo Owner", google_sub="seed_owner_demo_01")
    with app.app_context():
        OwnerProfile.query.filter_by(user_id=uuid.UUID(owner["id"])).one().taste_adjustments = {
            "milk": {"acidity_max": 4.0}}
        db.session.commit()
    sid = make.user("SUPPLIER", "Roaster")["supplier_id"]
    a = make.bean(sid, "Low A", acidity=3)
    b = make.bean(sid, "Low B", acidity=3.5)
    make.bean(sid, "High", acidity=9)
    ai.queue(draft((a, 60), (b, 40)))

    monkeypatch.setattr(check_ai_provider, "_results", [])
    check_ai_provider.check_demo()
    out = capsys.readouterr().out
    assert "PASS  demo: every bean respects the milk acidity cap" in out, out
    assert "PASS  demo: the response says what feedback it applied" in out, out
    assert check_ai_provider._results == [True, True]
