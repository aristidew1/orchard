# AGENTS.md

Guidance for AI agents working **on orchard** (the toolchain itself). To use orchard to build your own iOS app, see
the MCP section of the README.

## Rules

- Read [CONTRIBUTING.md](CONTRIBUTING.md) first: measure before and after, never hide an incompatibility, keep corpus
  apps valid for Apple's SDK, respect the legal boundary.
- Never call a compatibility "validated" without a reference comparison. Use the vocabulary in COMPATIBILITY.md.
- Never touch the user's own isim device data (`~/.local/share/isim`) or their personal isim checkouts. The benchmark
  uses scratch device data and scratch copies of the corpus.
- One topic per commit; the message gives the evidence (probe key and values, compiler error, screenshot pair).
- Specialised roles, when several agents work at once. Give each one its own files to avoid conflicts:

  | Role | Owns |
  |---|---|
  | Compiler | build backends, compile probes |
  | Swift runtime / Darwin compatibility | isim runtime patches |
  | Framework compatibility | isim framework patches, probe apps |
  | Graphics | rendering patches, screens apps |
  | Performance | timing and RSS work |
  | Testing | harness, compare, dashboard |
  | Developer experience | CLI and MCP |
  | Security / licensing | LICENSES, provenance, CI artifacts |

## Commands

```bash
. scripts/env.sh                                    # in WSL/Linux
python -m pytest -q tests                           # harness unit tests (+ MCP e2e when isim is present)
ios doctor
ios bench run --backend isim --apps probekit        # one app
ios bench compare bench/results/<run> [--reference bench/results/<ref>]
ios bench dashboard bench/results/<run>/comparison.json
scripts/build-isim.sh /root/work/isim orchard/fixes # rebuild the patched backend (~10-15 min full, seconds incremental)
```

## Gotchas found the hard way

- `isim run App.app [isim options] [app arguments]`: options must follow the app path. Arguments before
  `--headless` go to the app. The backends set `ISIM_*` environment variables instead.
- `pkill -f PATTERN` kills your own shell when PATTERN appears in your command line. Use `pgrep` plus a loop in a
  script file.
- From Git Bash, call WSL as `MSYS_NO_PATHCONV=1 wsl.exe -d <distro> --exec bash -lc '…'`. Without `--exec` the login
  shell re-parses the arguments and `$vars` vanish.
- Run long jobs with `scripts/bg.sh LOG cmd…` so they survive the calling shell.
- isim screenshots default to 2x (`ISIM_SHOT_SCALE`); the backends set the device's native scale.
- Building in `/mnt/c` is slow; the runner copies apps to `$ORCHARD_SCRATCH`.
