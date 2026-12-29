# AGENTS.md

aioidokep: async client for the JSON API of Időkép's Android app, used by [ha-idokep-hu](https://github.com/FabianGabor/ha-idokep-hu) (Home Assistant). Findings about the API are in `.github/project-memory.md` of that repository.

- `client.py` downloads, `parser.py` holds pure parsers of the response texts, `models.py` the `TypedDict`s, `exceptions.py` the errors. `__init__.py` lists the public names; changing or removing one is a breaking change.
- No Home Assistant imports. Never create an `aiohttp.ClientSession`, and never block or parse in the event loop.
- Never parse HTML and never guess: a missing or implausible value is `None`, missing required data an `IdokepParseError`. `SKY_TITLES` only holds codes that Időkép itself lists.
- Checks before committing: the commands under „Development” in `README.md`. Tests never use the network; `FROZEN_TIME` is when the fixtures were captured. Every change needs tests with edge cases.
- Code, comments, documentation and commit messages are English; PR titles and descriptions and workflow step names are Hungarian.
- **Conventional Commits are mandatory** for commit subjects, PR titles and squash titles (PR title plus ` (#<number>)`). Run `git config core.hooksPath .githooks` once per clone.
- Branches start from `main` and are squash-merged into it.
- Versions follow [Semantic Versioning](https://semver.org/) (maintainer decision, 2026-12-29). The public API is what `__init__.py` exports, with the fields and meaning of the results: a breaking change (`feat!`, `fix!`) raises the major version, `feat` the minor, `fix` the patch. Before 1.0.0 a breaking change raises the minor version.
- Releases: raise the version with `uv version`, merge it, then publish a GitHub release with the tag `v<version>`; `release.yml` uploads it to PyPI. **Only with the maintainer's explicit approval**: a version on PyPI can't be replaced.
- Pin GitHub Actions to a full commit SHA with a version comment, and pass `${{ }}` values to scripts through `env:`.

## Parser

- Pure functions, called outside of the event loop. Input is the text of a JSON response, output a `TypedDict` of `models.py`.
- Numbers arrive as strings or numbers: read them with `_int_between` and a plausible range, texts with `_text_value`, Unix times with `_api_time` (always `BUDAPEST_TZ`, regardless of the HA timezone).
- Missing optional values → `None`; an item without a time is left out. Missing required data (current temperature, the city, both the hours and the days) → `IdokepParseError`. An unknown place → `IdokepLocationNotFoundError`.
- `SKY_TITLES` only holds codes that Időkép itself lists (source in the comment). An unknown code logs one warning and maps to `None`; don't derive it from similar codes.
- Unknown condition text logs one warning and maps to `None`. Add new texts to `CONDITION_MAP` lowercase and single-spaced.
- An unreadable alert level is `None`, never "none".
- Budapest districts exist only under `Budapest XI. ker`, which `canonical_location` produces from other spellings; the API names their city "Budapest" (`resolved_location`).
