"""
check_ai_provider.py

Run this before ingesting knowledge or demoing (blueprint decision 0.10). It makes
a few small, cheap calls with your real key:

  1. embeddings: the endpoint works and returns vectors of the size migration 0003
     created (1536). If not, fix OPENROUTER_EMBED_MODEL / EMBED_BASE_URL before
     running ingest_knowledge, because changing the size later means re-embedding.
  2. blend output: the model accepts the exact JSON schema the generator sends and
     returns something that passes the generator's own validation.
  3. chat output: the same for the AI Lab chat schema.

    python -m scripts.check_ai_provider
    python -m scripts.check_ai_provider --demo    # also run the demo "Learn" step (needs DB + seeds)

--demo generates a milk blend for the seeded demo owner (scripts.seed and
scripts.seed_feedback) and checks that the feedback constraint was applied. It logs
one ai_generations row, like any generation.

Exit code is 1 if any check fails. The API key is never printed.
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv

load_dotenv()

DEMO_OWNER_SUB = "seed_owner_demo_01"
_results: list[bool] = []


def report(name: str, ok: bool, detail: str = "") -> None:
    _results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"\n      {detail}" if detail else ""))


def masked(key: str) -> str:
    return f"…{key[-4:]}" if len(key) >= 8 else "(too short to be a real key)"


def check_embeddings(ai_service) -> None:
    model = os.environ.get("OPENROUTER_EMBED_MODEL", "openai/text-embedding-3-small")
    base = os.environ.get("EMBED_BASE_URL") or os.environ.get("OPENROUTER_BASE_URL") or "OpenRouter"
    try:
        start = time.monotonic()
        vectors = ai_service.embed(["Washed Ethiopian coffee with bright citrus acidity."])
        ms = int((time.monotonic() - start) * 1000)
    except ValueError as exc:
        report("embeddings endpoint", False, f"{model} via {base}: {exc}")
        return
    dim = len(vectors[0]) if vectors else 0
    report(
        "embeddings endpoint",
        dim == ai_service.EMBEDDING_DIM,
        f"{model} via {base}: {dim} dimensions in {ms} ms"
        + ("" if dim == ai_service.EMBEDDING_DIM else
           f" (the database column is vector({ai_service.EMBEDDING_DIM}); pick a model with that size "
           "or change migration 0003 before ingesting anything)"),
    )


def check_blend_schema(ai_service) -> None:
    from pydantic import ValidationError

    from app.schemas.ai import LLMBlendOutput
    from app.services.blend_generation_service import _BLEND_SCHEMA

    beans = {
        "11111111-1111-4111-8111-111111111111": "Brazil Santos, acidity 3, body 8, sweetness 7, chocolate",
        "22222222-2222-4222-8222-222222222222": "Sumatra Mandheling, acidity 3.5, body 9, sweetness 5, earthy",
        "33333333-3333-4333-8333-333333333333": "Ethiopia Yirgacheffe, acidity 9, body 4.5, sweetness 7.5, floral",
    }
    catalog = "\n".join(f"- id={i} | {d}" for i, d in beans.items())
    messages = [
        {"role": "system", "content": "You design coffee blends and reply with JSON matching the schema."},
        {"role": "user", "content": (
            "Design a chocolatey, low-acidity espresso blend from 2 or 3 of these beans. "
            "Use only these exact ids. Percentages are integers summing to 100, each 5-85. "
            "blend_name 3-60 characters, description 10-300 characters, applied_feedback an empty list.\n"
            + catalog
        )},
    ]
    model = os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")
    try:
        raw, latency = ai_service.complete_json(messages, _BLEND_SCHEMA, temperature=0.2)
    except ValueError as exc:
        report("blend JSON schema", False, f"{model}: {exc}")
        return

    problems = []
    try:
        parsed = LLMBlendOutput.model_validate(raw)
        unknown = [r.coffee_bean_id for r in parsed.recipe if r.coffee_bean_id not in beans]
        if unknown:
            problems.append(f"invented bean ids {unknown}")
    except ValidationError as exc:
        problems.append(str(exc).splitlines()[0])
    report(
        "blend JSON schema",
        not problems,
        f"{model}: answered in {latency} ms"
        + (f"; {'; '.join(problems)} (the generator retries once, but this model may not be a good fit)"
           if problems else f"; recipe {[(beans[r['coffee_bean_id']].split(',')[0], r['percentage']) for r in raw['recipe']]}"),
    )


def check_chat_schema(ai_service) -> None:
    from app.services.ai_lab_service import _CHAT_SCHEMA

    model = os.environ.get("OPENROUTER_MODEL", "openai/gpt-4o-mini")
    try:
        raw, latency = ai_service.complete_json(
            [{"role": "user", "content": "In one sentence, what does a natural process do to coffee flavor?"}],
            _CHAT_SCHEMA, temperature=0.2,
        )
        reply = str(raw.get("reply", "")).strip()
        report("chat JSON schema", bool(reply), f"{model}: {latency} ms, {reply[:120]!r}")
    except ValueError as exc:
        report("chat JSON schema", False, f"{model}: {exc}")


def check_demo() -> None:
    """The demo's 'Learn' step: a milk generation for the demo owner applies their feedback."""
    from app import create_app
    from app.models import CoffeeBean, OwnerProfile, User
    from app.schemas.ai import GenerateBlendRequest
    from app.services import blend_generation_service

    app = create_app(os.getenv("FLASK_ENV", "development"))
    with app.app_context():
        owner = User.query.filter_by(google_sub=DEMO_OWNER_SUB).first()
        if owner is None:
            report("demo: Learn step", False, "demo owner not found; run scripts.seed and scripts.seed_feedback")
            return
        profile = OwnerProfile.query.filter_by(user_id=owner.id).first()
        cap = ((profile.taste_adjustments or {}).get("milk") or {}).get("acidity_max") if profile else None
        if cap is None:
            report("demo: Learn step", False, "the demo owner has no milk acidity constraint; run scripts.seed_feedback")
            return

        try:
            result = blend_generation_service.generate_blend(
                GenerateBlendRequest(prompt="Smooth, chocolatey base for lattes and flat whites", style="milk"),
                owner.id,
            )
        except Exception as exc:  # noqa: BLE001 - report whatever went wrong
            report("demo: Learn step", False, f"generation failed: {type(exc).__name__}: {exc}")
            return

        draft = result["draft"]
        acidity = {
            str(b.id): float(b.acidity)
            for b in CoffeeBean.query.filter(CoffeeBean.id.in_([r["coffee_bean_id"] for r in draft["recipe"]]))
        }
        over = [r["name"] for r in draft["recipe"] if acidity[r["coffee_bean_id"]] > float(cap)]
        recipe = ", ".join(f"{r['name']} {r['percentage']}% (acidity {acidity[r['coffee_bean_id']]:g})" for r in draft["recipe"])
        report("demo: every bean respects the milk acidity cap", not over,
               f"cap {cap}; {recipe}" + (f"; over the cap: {over}" if over else ""))
        report("demo: the response says what feedback it applied", bool(draft["applied_feedback"]),
               "; ".join(draft["applied_feedback"]) or "applied_feedback is empty")
        print(f"      computed blend acidity {draft['profile']['computed']['acidity']}, generation {result['generation_id']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the AI provider with your real key.")
    parser.add_argument("--demo", action="store_true", help="also run the demo Learn step against the database")
    args = parser.parse_args()

    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        print("FAIL  OPENROUTER_API_KEY is not set (backend/.env or the environment)")
        return 1
    print(f"Using key {masked(key)}\n")

    if not args.demo:
        # Importing the app reads its config; these are not used by the provider checks
        for name, value in (("SECRET_KEY", "check"), ("JWT_SECRET", "check-only-not-used-check-only"),
                            ("GOOGLE_CLIENT_ID", "check"), ("DATABASE_URL", "postgresql://localhost/unused")):
            os.environ.setdefault(name, value)

    from app.services import ai_service

    check_embeddings(ai_service)
    check_blend_schema(ai_service)
    check_chat_schema(ai_service)
    if args.demo:
        check_demo()

    failed = _results.count(False)
    print(f"\n{len(_results) - failed}/{len(_results)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
