# pasteplain

[![CI](https://github.com/k8gms4p5gd-gif/pasteplain/actions/workflows/ci.yml/badge.svg)](https://github.com/k8gms4p5gd-gif/pasteplain/actions/workflows/ci.yml)

**Clean text pasted from AI chats, docs and websites before it reaches your code, config or terminal.**

```console
$ pasteplain --report < examples/ai_reply.txt
Sure! Here's a quick fix -- run these commands in your terminal:

    npm install --save-dev eslint...
    echo "done"  # don't forget the "-" flag

Two details: the config uses a non-breaking hyphen and a non-breaking space before kg (10 kg). Also drop the odd zero-width space after this word: invisible.

And remember it is -5 degrees outside.
pasteplain: 15 fixes (quotes 6, dashes 6, spaces 1, invisible 1, ellipsis 1)
```

Chat UIs, docs and rich text editors swap ASCII for typographic lookalikes: a curly quote instead of a straight one, a long dash instead of `--`, non-breaking spaces, ellipses, zero-width spaces and bidirectional controls. They look fine in a chat window and break code, shell commands, YAML and JSON the moment you paste them. Some of them, like bidi overrides, can even hide code in plain sight ([Trojan Source](https://trojansource.codes/)).

`pasteplain` turns all of that back into plain ASCII. One command, zero dependencies, Python 3.9 or newer, no network access.

The input lives in [examples/ai_reply.txt](examples/ai_reply.txt) and the cleaned output in [examples/ai_reply.clean.txt](examples/ai_reply.clean.txt).

## Who this is for

- **Repository creators and maintainers.** Keep your repository free of invisible characters and typographic lookalikes without reviewing every line by hand. Add the [pre-commit hook or a CI step](#in-pre-commit-and-ci) once, and every contribution is checked for you. Your readers get code, commands and config files they can copy and run.
- **Contributors and reviewers.** Run `pasteplain --check` on the files you changed before you open a pull request. If you copied a fix from an AI assistant or a web page, pipe it through `pasteplain` first. It takes a second and prevents "works in the chat, fails in CI".
- **Anyone who copies text.** Filter your clipboard before pasting: `pbpaste | pasteplain | pbcopy` on macOS, `Get-Clipboard -Raw | pasteplain | Set-Clipboard` on Windows, `wl-paste | pasteplain | wl-copy` on Wayland.
- **Problem solvers.** Found a character that breaks code and is not in the list below? Open an issue with the character or its code point. Small, focused pull requests with a test are welcome.

## What it fixes

| Kind | Characters (code points) | Becomes |
| --- | --- | --- |
| Smart quotes | `U+2018` `U+2019` `U+201A` `U+201B` `U+2032` | `'` |
| Smart quotes | `U+201C` `U+201D` `U+201E` `U+201F` `U+2033` | `"` |
| Dashes | `U+2014` `U+2015` | `--` (what `npm install --save-dev` needs) |
| Dashes | `U+2010` `U+2011` `U+2012` `U+2013` `U+2043` `U+2212` | `-` |
| Unicode spaces | non-breaking, thin, hair, figure, ideographic and 11 more space separators (`U+00A0`, `U+2009`, `U+3000`, ...) | a normal space |
| Invisible | soft hyphen `U+00AD`, zero-width space `U+200B`, word joiner `U+2060`, BOM `U+FEFF`, Mongolian vowel separator `U+180E` | removed |
| Joiners | ZWNJ `U+200C` and ZWJ `U+200D` | removed, kept with `--keep-joiners` |
| Bidi and control | directional marks `U+061C` `U+200E` `U+200F`, embeddings, overrides and isolates `U+202A`-`U+202E` and `U+2066`-`U+2069`, C0 controls, DEL `U+007F` | removed, with a warning |
| Ellipsis | `U+2026` | `...` |

Everything not listed above is left untouched: tabs, newlines, CRLF, accented letters, CJK text and plain ASCII punctuation stay as they are.

## Install

```console
pip install git+https://github.com/k8gms4p5gd-gif/pasteplain
```

Or install it in an isolated environment with pipx:

```console
pipx install git+https://github.com/k8gms4p5gd-gif/pasteplain
```

Python 3.9 or newer is the only requirement.

## Use it

As a filter on your clipboard:

```console
# macOS
pbpaste | pasteplain | pbcopy

# Windows PowerShell
Get-Clipboard -Raw | pasteplain | Set-Clipboard

# Linux, Wayland
wl-paste | pasteplain | wl-copy

# Linux, X11
xclip -selection clipboard -o | pasteplain | xclip -selection clipboard
```

On files:

```console
pasteplain reply.txt > clean.txt        # print the cleaned text
pasteplain --report reply.txt           # also print a summary on stderr
pasteplain --check notes.md README.md   # report only; exit 1 if something would change
pasteplain --in-place notes.md          # rewrite files that need it
```

Options:

| Option | What it does |
| --- | --- |
| `--check` | Print one line per input (`clean` or `N fixes (...)`), no cleaned text. Exit 1 if any input would change. |
| `--report` | Print the summary to stderr. |
| `--json` | Print a JSON object instead of text: `changed`, `total`, `counts`, `dangerous`, `text`. With `--check`: `changed` and one entry per file. |
| `-i`, `--in-place` | Rewrite only the files that change. |
| `--keep-joiners` | Keep ZWNJ and ZWJ, which some writing systems and emoji sequences need. |
| `--em-dash single` | Turn em dash and horizontal bar into `-` instead of `--`. |

Pass a directory to `pasteplain --check docs/` or `pasteplain --in-place docs/`
to process regular files recursively in sorted path order. Scans skip hidden
directories, `node_modules`, `__pycache__`, symlinks inside the tree, and files
with NUL bytes or invalid UTF-8. An explicit non-UTF-8 file still exits with
code 2. In-place mode writes only changed files. Check first to preview edits.

Exit codes: `0` when the input is clean or was cleaned, `1` when `--check` finds changes, `2` for usage or input errors.

## In pre-commit and CI

For repository creators, the pre-commit hook is the shortest path. Add this to `.pre-commit-config.yaml`:

```yaml
repos:
  - repo: https://github.com/k8gms4p5gd-gif/pasteplain
    rev: v1.0.0
    hooks:
      - id: pasteplain
```

The hook rewrites the files that need cleaning and fails the run so you can review the diff.

In a CI workflow, fail the build when a pasted character sneaks in:

```yaml
      - name: Reject invisible characters
        run: pasteplain --check $(git ls-files '*.md' '*.yml' '*.json')
```

The command above needs a POSIX shell, which is the default on Linux and macOS runners. This repository runs `python -m pasteplain --check README.md` in CI, so the page you are reading is clean.

## As a library

```python
from pasteplain import clean_text

result = clean_text("It\u2019s \u201cfine\u201d \u2014 ok\u2026")
result.text          # It's "fine" -- ok...
dict(result.counts)  # {'quotes': 3, 'dashes': 1, 'ellipsis': 1}
result.total         # 5
result.dangerous     # False
result.summary()     # '5 fixes (quotes 3, dashes 1, ellipsis 1)'

clean_text("a\u2014b", em_dash="single").text  # 'a-b'
clean_text("a\u200db", keep_joiners=True).changed  # False
```

## Where to get help

Open an [issue](https://github.com/k8gms4p5gd-gif/pasteplain/issues) and include the character or its code point, what you expected and what you got. Never paste secrets, tokens or private text: a single character or a short made-up example is enough.

## Contributing

Contributions of every size are welcome: a missing character, a clearer error message, a test on your platform or a fix in the docs.

1. Open an issue to describe the problem, or comment on an existing one.
2. Fork the repository and create a branch.
3. Add or update a test in `tests/` and make sure `python -m unittest discover -s tests -v` passes.
4. Run `python -m pasteplain --check README.md` if you edited the README.
5. Open a pull request that explains what changed and why.

Please follow the [GitHub Community Guidelines](https://docs.github.com/en/site-policy/github-terms/github-community-code-of-conduct): be respectful and assume good intent. Small, focused pull requests are reviewed faster.

## Notes and limits

- Text only: input must be UTF-8. Non-UTF-8 input is rejected with exit code 2 instead of being guessed. Stdout is written as raw UTF-8, so CRLF and other bytes are not translated.
- Em dash becomes `--` by default because auto-correct most often produces it from `--`. Use `--em-dash single` if you prefer `-`.
- ZWJ and ZWNJ are removed by default because they break code invisibly. Use `--keep-joiners` for emoji and languages that need them.
- Cleaning is idempotent: run it twice and nothing changes.
- It is not a prose editor. It does not touch ASCII punctuation, spelling or Markdown formatting.
- `--in-place` keeps the file mode and only writes files whose text actually changed. A UTF-8 BOM at the start of a file is removed, because it is one of the invisible characters.

## Development

```console
python -m unittest discover -s tests -v
```

## License

MIT. See [LICENSE](LICENSE). `pasteplain` is maintained by [k8gms4p5gd-gif](https://github.com/k8gms4p5gd-gif) and contributors. If it saves you a broken build, star the repository or share it with your team.
