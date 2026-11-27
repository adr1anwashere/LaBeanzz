I'll run the existing suite against the new migration first, to catch regressions before adding tests.All 13 deliberate breaks were caught. Next, the full suite, a round-trip for migration `0008`, and a check that gunicorn actually boots the app with the Procfile command.The write and the run raced again. Rerunning on its own:Now the supplier profile page. First the typed client.Now the owner's view of a supplier shows the new public fields.All 34 checks pass, including axe-core contrast on 14 rendered pages for both roles. I'll look at the screenshots, because a token swap can pass contrast checks and still look wrong.I've done the parts of EXTRAS.md that don't need your OpenRouter key or a live deployment: the three deploy blockers, the supplier profile and the Marrow design. Items 2 and 3 need your key and the deployed site, so they're ready for you to run. Nothing is committed.

## What I ran
- **Backend tests:** 222 pass on Postgres with pgvector, including 33 new ones. I broke 13 of the new behaviours one at a time, and a test caught each one.
- **Fresh database:** all 8 migrations apply. `0008` downgrades and re-applies cleanly, there is no model drift, and the seed scripts are safe to run twice.
- **Production server:** gunicorn starts from the Procfile command, serves `/health` and returns 401 for a request with no token.
- **Browser:** 34 checks in Chromium against a production build:
  - The Marrow colours and fonts actually render.
  - axe-core finds no contrast failures on 14 pages, covering owner, supplier and login.
  - The supplier profile works end to end: a supplier edits it and an owner sees the result.
  - The pages don't scroll sideways on mobile.

## Deploy blockers (item 1)
- **gunicorn:** `gunicorn==27.0.1` is in `requirements.txt`. I added `backend/Procfile` with a migrate-on-release step and one worker with 8 threads, which the in-memory rate limits need. `.python-version` pins 3.12.
- **Files in git:** the venv (4,574 files) and 73 `__pycache__` files are removed from git but kept on disk. A new root `.gitignore` keeps out the venv, `.env` files and `.pyc` files.
- **Embedding outage:** generation now carries on without retrieved knowledge instead of failing, and the provider's error text no longer reaches users.
- **Rate limits behind a proxy:** set `TRUSTED_PROXY_HOPS=1` on Railway or Render. Without it, every user shares the proxy's single rate-limit bucket.

## AI provider (item 2)
- **What to run:** `python -m scripts.check_ai_provider` makes three cheap calls with your real key, and the key is never printed.
  - **Embeddings:** checks they come back with exactly 1536 dimensions.
  - **Blend schema:** checks the model accepts the generator's exact schema and passes its validation.
  - **Chat schema:** the same check for the AI Lab chat.
- **The demo's Learn step:** run the script again with `--demo` against the seeded database.
- **When:** run it before `ingest_knowledge`, because changing the vector size later means re-embedding everything.
- **If embeddings fail:** set `EMBED_BASE_URL` and `EMBED_API_KEY` to call an embeddings API directly. This is the fallback in blueprint section F.
- **Model routing:** requests now send `provider.require_parameters`. Without it, OpenRouter can route to a provider that ignores the JSON schema, which OpenRouter's own docs warn about.

## Demo "Learn" step (item 3)
The milk acidity limit learned from feedback is now applied by the server. Beans above the limit are never offered to the model, so it can't ignore the rule. `applied_feedback` also states what the server applied. If fewer than two beans are under the limit, the rule falls back to being stated in the prompt only.

## Gaps against the spec (item 4)
- **Marrow design:** the blueprint's 10 colour values and the Fraunces and Inter fonts are in. The blueprint only defines 10 colours, so I added extra shades for secondary text, accent tints and success, warning and danger states. I checked each one against WCAG AA contrast. Button labels use the dark `--on-accent` colour, because white on the accent measured 2.7:1. No page needed its classes rewritten.
- **Supplier profile:** migration `0008` adds `region`, `country`, `story` and `photo_url`. The photo URL must use https, enforced by both the API and the database.
  - **Supplier view:** suppliers edit their profile at `/supplier/profile`.
  - **Owner view:** owners see the public fields, story and photo, but never the contact email or website.

## Not done
- **Item 5, token refresh:** not started.
- **Supplier photos:** the photo is a link to an image the supplier hosts, not an upload.
- **The AI provider checks and the demo walkthrough** still need your key and the live deployment.
- **Verification tools:** my scratch tools and the local Postgres are in `~/Library/Caches/labeans-verify`, outside the repo. Delete that folder when you're done.

## Next steps
1. Commit. The staged deletions look large, but they're only the venv and compiled files.
2. Deploy the backend: migrate, then run the three seed scripts.
3. Run `check_ai_provider`, then `ingest_knowledge`, then `check_ai_provider --demo`.
4. Deploy the frontend to Vercel with the root directory set to `frontend`.