The blueprint's roadmap (section K) is nearly finished. All six Must items, all four Should items, and Nice items 11 to 13 are built. Only item 14 remains: token refresh, supplier photo upload and email notifications. The best next step is therefore not a new feature. It's the things the blueprint says to do before relying on them, which still haven't happened.

1. **Deploy (sections J and K).** The blueprint treats deploying early as Phase 1 work, calling it "the biggest end-of-hackathon risk", and it still hasn't happened. Fix the three blockers from my last message first: the missing `gunicorn`, the committed `venv`, and the leaking embedding error.

2. **Check the AI provider with a real key (decision 0.10).** The blueprint says to verify that OpenRouter's embeddings endpoint and your chosen model's JSON-schema output work before depending on them. So far the whole AI pipeline has only run against a fake in tests.
   - If embeddings don't work, section F's fallback is to call an embeddings API directly.
   - You must decide this before running `ingest_knowledge`. The vector size (1536) is fixed in migration `0003`, and changing it later means re-embedding everything.

3. **Run the demo script on production (section K, "Demo script alignment").** The path is Discover, Create, Save, Test, Learn, Reorder. "Learn" is the demo's main payoff: a second generation that visibly applies the feedback. It has never run against a real model. The seed data is set up for it, with milk feedback that triggers `acidity_max: 4.0`.

4. **Close the gaps between the build and the spec.**
   - **Design (decision 7, section H):** the blueprint specifies the dark Marrow tokens (`--bg #14100E`, `--accent #E8833A` and the rest) with Fraunces and Inter fonts. The app uses a light brown palette with Geist fonts, as the screenshots show. This is the most visible difference in a demo.
   - **Supplier profile:** section C lets suppliers update their own profile, and section H lists `/supplier/profile`. That page is still a placeholder from Phase 2, and the supplier columns don't match section D (`region`, `country`, `story`, `photo_url`).

5. **Item 14, only if there's time.** Of the three, token refresh matters most. Guest tokens last 4 hours and Google tokens 24 hours, after which users are sent back to sign in.

I'd start with 1 and 2 together, since knowledge ingestion happens during the deploy anyway. I can fix the deploy blockers now and write a short script that checks your OpenRouter key against both endpoints before you ingest anything. Should I start?