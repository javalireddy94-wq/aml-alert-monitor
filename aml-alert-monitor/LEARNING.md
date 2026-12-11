# Learning guide

Work through this one part per sitting. Each part says what to read, what to try, and how to talk about it in an interview.

---

## Part 1: Git and GitHub basics (30 minutes)

**Ideas**
- **Repository (repo):** a project folder whose history Git tracks.
- **Commit:** a saved snapshot with a message saying what changed.
- **Push:** send your commits to GitHub so others can see them.
- **.gitignore:** files Git should never track (generated data, secrets).

**Do it (one time setup)**
1. Create a free account at github.com.
2. Install Git (git-scm.com) or GitHub Desktop if you prefer clicking.
3. Tell Git who you are:
   ```bash
   git config --global user.name "Javali Enugala"
   git config --global user.email "you@example.com"
   ```

**Put this project on GitHub**
1. On GitHub: New repository, name it `aml-alert-monitor`, Public, no README (you have one).
2. In the project folder:
   ```bash
   git init
   git add .
   git commit -m "Initial commit: synthetic AML alert monitor"
   git branch -M main
   git remote add origin https://github.com/YOUR-USERNAME/aml-alert-monitor.git
   git push -u origin main
   ```
3. Every time you change something: `git add .` then `git commit -m "what changed"` then `git push`.

**Rule:** run `git status` before each commit and make sure no `.env` file or `.duckdb` file is listed.

---

## Part 2: Synthetic data (open `data/generate_data.py`)

**Ideas**
- Synthetic data is fake but realistic. It lets you show real skills with no confidential data.
- A **seed** (`SEED = 42`) makes the random data identical every run, so results are repeatable.
- We **plant incidents** on purpose (duplicate load, failed feed) so we know the right answer and can check the monitor and the agent.

**Try it:** change the day of the `failed` incident, rerun `./run_all.sh`, and watch the drop move.

---

## Part 3: SQL window functions and the 3-standard-deviation band

Open `transform/models/marts/fct_alert_anomalies.sql`.

**Ideas**
- A **window function** calculates over nearby rows without grouping them away.
- `rows between 28 preceding and 1 preceding` means "the 28 days before today", so today's spike can't hide itself by raising its own average.
- **Band:** average ± 3 standard deviations. Under a normal pattern, values outside it are very rare, so they are worth a look.
- **z-score:** how many standard deviations today is from the average.
- `warming_up`: the first 14 days have too little history to judge.

**Try it:** change `3 *` to `2 *` in the band. More days get flagged. That trade-off (catching more vs. more noise) is the same one behind alert threshold tuning.

---

## Part 4: dbt

**Ideas**
- dbt turns SQL `select` statements into tables and views, in the right order.
- `ref('model_name')` links models, so dbt builds a dependency graph (lineage).
- **Staging** models clean raw data; **marts** hold business-ready results.
- **Tests** in `schema.yml` (`unique`, `not_null`, `accepted_values`) check data quality on every build.

**Commands** (inside `transform/`):
```bash
dbt build --profiles-dir .          # run models and tests
dbt docs generate --profiles-dir .  # build lineage docs
dbt docs serve --profiles-dir .     # view the lineage graph in a browser
```

**Try it:** add a test that `alert_count` is never null in `fct_daily_alerts`.

---

## Part 5: Reconciliation

Open `transform/models/marts/recon_customers.sql`. It compares source and target customers and labels each as `match`, `missing_in_target`, `duplicate_in_target` or `risk_rating_mismatch`. This is the same check you'd run after a data migration.

---

## Part 6: Agentic AI

**Ideas**
- A plain chatbot only answers from what it's told. An **agent** can act: it decides which **tools** (functions) to call, reads the results, and decides what to do next, in a loop, until it has an answer.
- **Tool use loop** (see `investigate_with_claude` in `agent/investigator.py`):
  1. Send the question and the list of tools to Claude.
  2. If Claude asks for a tool, your code runs it and sends back the result.
  3. Repeat until Claude gives a final answer.
- **Guardrails** used here:
  - Tools are read-only SQL; the agent can't change data.
  - `MAX_STEPS` stops endless loops.
  - The system prompt says to use only tool facts and say "unknown" otherwise.
  - Output is a draft ticket marked `pending_review`: a **human in the loop** decides.
- **Offline fallback:** `investigate_offline` runs the same tools in a fixed order with simple rules. It's free, and it's a useful baseline to compare the AI against.

**Try it**
1. Run `python agent/investigator.py` (offline) and read `outputs/investigations.md`.
2. With an API key, run `--mode claude` and compare. Note which tools Claude chose and in what order.
3. Add a tool, for example `get_recon_summary()`, by writing the function, adding it to `TOOL_SPECS` and `TOOL_FUNCTIONS`.

**API key safety:** keep the key in your terminal or a `.env` file, never in code. `.env` is in `.gitignore`.

---

## Part 7: Talking about it

**30-second version**
"I built a monitor that flags unusual AML alert volumes with a rolling average and a 3-standard-deviation band in dbt, reconciles customer data, and uses an AI agent that investigates each spike with read-only SQL tools and drafts a root cause for an analyst to approve. It's all synthetic data, and it's on my GitHub."

**Likely questions**
- *Why 3 standard deviations?* It's simple and explainable to compliance and audit, and rarely triggers on normal days. I'd tune it against known incidents.
- *Why exclude today from the baseline?* So a spike can't raise its own average and hide.
- *How do you stop the AI from making things up?* It only sees tool results, must cite evidence, can say "unknown", and a human reviews every draft.
- *What would you improve?* Calendar-aware baselines, scheduled runs, and measuring the agent's accuracy against known causes.
