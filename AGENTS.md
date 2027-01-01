# AGENTS.md

aioidokep: async client for the JSON API of Időkép's Android app, used by [ha-idokep-hu](https://github.com/FabianGabor/ha-idokep-hu) (Home Assistant). Findings about the API are in `.github/project-memory.md` of that repository.

- `client.py` downloads, `weather.py` (with `alerts.py` and `conditions.py`) and `station.py` hold the pure parsers of the API's responses, `values.py` reads single values, `locations.py` knows the names of places, `unknown.py` reports values missing from the tables, `website.py` the addresses and the parser of the website's files (map observations, radar), `models.py` the `TypedDict`s, `exceptions.py` the errors. `__init__.py` lists the public names; changing or removing one is a breaking change.
- No Home Assistant imports. Never create an `aiohttp.ClientSession`, and never block or parse in the event loop.
- Never parse HTML and never guess: a missing or implausible value is `None`, missing required data an `IdokepParseError`. `SKY_TITLES` only holds codes that Időkép itself lists.
- Checks before committing: the commands under „Development” in `README.md`. Tests never use the network; `FROZEN_TIME` is when the fixtures were captured. Every change needs tests with edge cases.
- Code, comments, documentation and commit messages are English; PR titles and descriptions and workflow step names are Hungarian.
- **Conventional Commits are mandatory** for commit subjects, PR titles and squash titles (PR title plus ` (#<number>)`). Run `git config core.hooksPath .githooks` once per clone.
- Branches: `dev` collects the work, `beta` holds the betas, `main` only stable releases. Start descriptively named branches from `dev` and open every PR into `dev`, urgent fixes too; bring the branch up to date with `dev` (rebase your own), then squash-merge. GitHub deletes the merged branch.
- `beta` takes PRs only from `dev` and `main` only from `beta`, only as a merge commit (never squash: the histories would diverge). The title is a Conventional Commits subject too, e.g. `chore(release): <Hungarian summary> (#<number>)`.
- Versions follow [Semantic Versioning](https://semver.org/) (maintainer decision, 2026-12-29). The public API is what `__init__.py` exports, with the fields and meaning of the results: a breaking change (`feat!`, `fix!`) raises the major version, `feat` the minor, `fix` the patch. Before 1.0.0 a breaking change raises the minor version. `build`, `perf`, `refactor` and `revert` count as a patch; the other types (`ci`, `docs`, `chore`, `test`, `style`) release nothing, so choose the type of the PR title with care.
- Merging into `dev` publishes nothing. **Merging `dev` into `beta` publishes a beta of everything collected, merging `beta` into `main` a stable release**, on PyPI and GitHub, automatically after the checks. A version on PyPI can't be replaced, so do the first only when the maintainer wants a beta, and the second only with their explicit approval of that stable release.
- `scripts/next_version.py` derives the version from the tags and commit subjects. Tags have the SemVer form (`v0.2.0-beta.1`), the package the same version as PEP 440 (`0.2.0b1`). The release commit is reachable only through its tag. A `Release-Intro: <Hungarian sentence>` line in the body of the merge commit goes above the generated release notes, e.g. a greeting. The `version` in `pyproject.toml` is just a lower limit: raise it only for a deliberate jump such as 1.0.0, in a `feat` PR.
- If a release fails halfway, re-run its failed jobs instead of starting a new run. If a later merge failed too, because it got the same version, start a new run for that one afterwards.
- Don't merge into `beta` until a running stable release is finished: the beta would get a version below it.
- PyPI trusts `release.yml` and the environment `pypi` (only `beta` and `main` may use it): renaming either needs a change on PyPI too, and the upload can't move into a reusable workflow. The rulesets of `dev`, `beta` and `main` require the CI checks by their job names; when you rename a job, update them too.
- Pin GitHub Actions to a full commit SHA with a version comment, and pass `${{ }}` values to scripts through `env:`.

## Parsers

- Pure functions, called outside of the event loop. Input is the text of a JSON response, output a `TypedDict` of `models.py`.
- Numbers arrive as strings or numbers: read them with `read_int_between` and a plausible range, texts with `read_text`, Unix times with `read_time` (always `BUDAPEST_TZ`, regardless of the HA timezone).
- Missing optional values → `None`; an item without a believable time (0 or before 2020) is left out. Missing required data (current temperature, the city, both the hours and the days) → `IdokepParseError`. An unknown place → `IdokepLocationNotFoundError`.
- `SKY_TITLES` only holds codes that Időkép itself lists (source in the comment). An unknown code logs one warning and maps to `None`; don't derive it from similar codes.
- Unknown condition text logs one warning and maps to `None`. Add new texts to `CONDITION_MAP` lowercase and single-spaced.
- The type of a phenomenon comes from the name of its icon (`warn_icon`), never from words in its text. `PHENOMENON_TYPES` only holds icons that were seen; another one logs one warning and is `general`. The icons in `forecast_budapest.json` were added later; the one of the fog is known only from the website.
- An unreadable alert level is `None`, never "none".
- Budapest districts exist only under `Budapest XI. ker`, which `canonical_location` produces from other spellings; the API names their city "Budapest" (`resolved_location`).
