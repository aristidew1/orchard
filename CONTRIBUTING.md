# Contributing

## Ground rules

1. **Measure before and after.** A change that claims a fidelity gain shows the benchmark before and after: the
   relevant scores, probes or screenshots. A demo that works is not evidence of parity.
2. **Never hide an incompatibility.**
   - Do not change a corpus app to avoid a backend gap. The gap is the result: record it, then fix the backend.
   - Do not add per-app special cases, skip lists that turn failures into passes, or tolerances widened to make a
     comparison pass.
3. **Corpus apps must be valid for Apple's SDK.** When the Linux backend rejects corpus code, first decide whose bug it
   is. Check Apple's documentation (isim ships a snapshot: `isim/data/apple-api/apple-api.json.gz`). Fix the app only
   when the app is wrong for Apple. If you cannot tell, move the case into its own compile probe and let the
   reference decide.
4. **Legal boundary.**
   - No Apple SDK, header, binary, font, runtime or Developer Disk Image in the repository, in CI artifacts, or
     fetched by scripts.
   - No disassembly of Apple binaries.
   - Clean-room work uses public documentation and black-box observation of our own apps on Apple hardware.
5. **Licences.** Do not copy GPL/AGPL code; run such tools as separate programs. Record new components in LICENSES.md.

## Workflow

- Branch, then open a pull request; CI (`ci.yml`) runs the unit tests. Keep commits atomic: one topic each, with
  the reason and the evidence in the message.
- Backend patches (isim) go on the `orchard/fixes` branch of a clean isim clone, one commit per topic. Each one
  carries a test in isim's own suites and the framework-page row update that isim's AGENTS.md asks for. They are
  listed in [docs/isim-patches.md](docs/isim-patches.md).
- After a backend change:
  1. `scripts/build-isim.sh`;
  2. `ORCHARD_ISIM=<built isim> ios bench run --backend isim --run-id <name>`;
  3. `ios bench compare` against the previous run and the reference.
- Unit tests: `python -m pytest -q tests` (the MCP end-to-end test needs isim and a built Screens app; it skips
  otherwise).

## Adding to the corpus

- A new app is an XcodeGen `project.yml` plus sources, with the generated `.xcodeproj` committed. Register it in
  `bench/corpus.toml` or `bench/corpus.d/*.toml`.
- Probe apps reuse `ProbeCore.swift`: prefix values that may legitimately differ between hosts with `info.`.
- Screens apps take `-OrchardScreen <id>` and `-OrchardNoAnimations YES`, show fixed content, and print
  `ORCHARD-EVENT appear <id>`.
- Real-world apps: pin a commit, check the licence, and use kind `build`.
