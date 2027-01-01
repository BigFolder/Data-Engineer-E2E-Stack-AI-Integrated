# Instructions for Claude Code

A personal showcase of an end-to-end data stack. `README.md` explains what it does. This repo is public, and
only has a dev environment.

## Every change goes through a branch and a pull request

1. **Branch before changing any file.** Check `git status` first. If there are uncommitted changes, ask what to
   do with them. Otherwise run `git switch main`, `git pull` and `git switch -c <short-name>`. To continue work
   on an open pull request, stay on its branch.
2. **Do the work,** yourself or with an agent from the table below.
3. **Review it.** Read the whole diff, including what an agent wrote, and run the checks below.
4. **Commit and push the branch.** Stage files by name, and look at what is staged: nothing private may be in
   it, and screenshots count too.
5. **Open the pull request** with `create_pull_request` from the `github` MCP server: owner `BigFolder`, repo
   `ai-data-stack`, base `main`. Write the title and the description, with the proof described below, and give the
   user the link. If you push more commits later, update the description too. If the server is not connected, give
   them `https://github.com/BigFolder/ai-data-stack/pull/new/<branch>` with the title and description to copy.
6. **Stop there.** Only the user merges.

Never merge a pull request in any way, or turn on auto-merge, even if you are asked to: the user does it on GitHub.
The token for the MCP server cannot merge. Never use the login that git pushes with for anything but git, and never
work around a blocked command.

Never commit to `main`, push to it or force-push. Before adding to a branch, run
`git fetch` and check that it is not merged yet. If it is, start a new one.

## Agents

Always give these jobs to the agent for it, however small they look. Adding one dbt test counts.

| Job | Agent |
|---|---|
| Add, change or debug a dbt model or dbt test | `dbt-engineer` |
| Add or change a Prefect deployment or schedule, or debug a deployed run | `prefect-deploy` |
| Add, upgrade or remove a Python library | `poetry-deps` |

- **Do these yourself:** questions, documentation, spelling, and finishing touches on an agent's work, such as a
  line that is too long. Anything that is not in the table is also yours.
- **Say which agent you used.** If you did a job from the table without one, say so and why.
- **Create the branch first.** Agents work in the open branch, and never switch, commit or push.
- **Tell the agent everything it needs.** It cannot see the conversation. Include the goal, decisions already
  made, and what it must not do.
- **One at a time,** because they share the same files.
- **An agent's report is not proof.** Check the diff and run the checks before you commit. If it returns a
  question, ask the user.

## Checks

GitHub runs these on every pull request. Run the ones for the folders you changed:

| Folder | Run from it |
|---|---|
| `Flows/` | `python -m poetry run ruff check .`, `python -m poetry run ruff format --check .`, `python -m poetry run pytest`, `python -m poetry check --lock` |
| `DBT/` | `python -m poetry -P ../Flows run sqlfluff lint models tests` |
| `AWS/`, `Snowflake/` | `terraform fmt -check`, `terraform validate`, `terraform test` |

These need no accounts. The dbt data tests need Snowflake. Run them from `Flows/` for the models you changed:
`python -m poetry run python -m flows.tools.run_dbt build --select <model>+`.

## Proof

Show in the pull request description that the change works, with what really happened in this version of it:

- **Command output,** such as a dbt build or a flow run: the end of the real output, with the result of every
  model and test. Cut lines if needed and say so, but never retype or reword them. Put it in a section that
  opens on a click: `<details><summary>dbt build in dev: 10 of 10 passed</summary>`, a blank line, a code block,
  and `</details>`.
- **Something visible,** such as the chatbot page or the Prefect UI: a real screenshot, if you have a browser
  tool. Save it outside the repo and give the user its full path, so they can drag it into the pull request,
  because the MCP server cannot upload images.
  Ask them for screenshots of Snowflake and AWS, which need their login.
- **Warnings:** include the line of each one, and say what causes it, whether this change did, and whether
  anything needs fixing. Check that in the data instead of guessing.
- **Numbers:** say how they were checked, such as a separate query on the source table.
- **What was not run:** say so, and why. Never present an older or expected result as a new one.

Look for private details in all of it first. The pull request is public.

## Ask the user first

- **Anything that costs money:** Claude API calls beyond a few small tests, and any paid plan or cloud service.
  Show an estimate. Never upgrade the Snowflake trial or turn on anything that it bills for.
- **Cloud infrastructure:** write it in Terraform, and let the user apply it. Never create it by hand.
- **Deleting data,** or starting a flow that changes it, unless the request includes that.

## Keep private

- Never read, print or copy `.env`, `*.tfvars`, Terraform state or `~/.snowflake`. Never ask for a key or
  passphrase.
- No account names or IDs, role ARNs, email addresses or paths of this computer in any file or commit.

## Conventions

- Flows go in `Flows/src/flows/pipelines/`, shared code in `classes/`, and command-line tools in `tools/`. Add a
  new flow to `Flows/prefect.yaml`.
- Start each main Python file with numbered steps that explain it, and comment on why. People read this repo to
  learn how it works.
- Write documentation in plain English. Report measured results, including what did not work, and say how they
  were measured.
- Update the README of the folder, and the main one, in the same pull request.
- A dbt model that reads a table made by another flow must be excluded in `build_dbt_models` in
  `pipelines/clothing_reviews.py`, or that flow fails for anyone who has not run the other one.
- The chatbot learns the tables from the dbt descriptions. After changing a mart, a description or the chatbot,
  offer to run `flows.tools.evaluate_chatbot`, which costs about 2 cents.
