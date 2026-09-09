# Grant Master

A five-stage Chinese grant-writing workbench with one public `auto` skill: preparation, literature research, scheme, outline, and manuscript. Codex performs research in the conversation; the website displays and edits project files and collects decisions.

Double-click `start-workbench.cmd` on Windows (including a WSL checkout), or run `python3 workbench/launch.py`. Python 3.10+ is required; DOCX export also requires Pandoc. No frontend build is needed.

Projects default to `~/.grant-master/<random-id>/`, independently of the current working directory. Choose another parent or relocate projects from the shelf. Uploaded references are copied into the project. Manuscripts, papers, user-uploaded project templates, history, and backend-owned project state travel with the project. General stage guidance and the default template belong to the installation; the fixed search method lives in references/academic-search and its tools in scripts/academic-search. Projects retain source/version references. The application registry and private connection credentials live in `~/.grant-master/workbench/`.

Stages are navigation, without progress bars. A top-right Return to GPT button provides the common latest-changes prompt; each save automatically copies an action-specific prompt and creates a project-local history entry. All page notifications share one bottom-right panel that fades after three seconds; clipboard failures retain a retry option. SessionStart/UserPromptSubmit hooks check a small unread index, and AI write APIs require reading pending changes. Codex requires plugin hooks to be reviewed and trusted before running them. The AI inbox accepts options, free text and rejection. Replies survive a stopped CLI; receipt and processing acknowledgement are separate. Markdown controls remain accessible while scrolling and successful save/discard returns to preview.

Grant Master uses its restored academic-search workflow: query planning, multi-source screening, OA retrieval and deduplication. It is adapted from ustc-ai4science/academic-search (MIT, Copyright (c) 2026 Chengmingyue); provenance and the full license are retained in references/academic-search. There is no method selector. AI literature publication requires a receipt for the fixed entry and core protocol; no dedicated worker registration is required.

The published teaching Demo includes a project-local Harmonic PDF and generated DOCX. Papers without original PDFs are explicitly labelled as example reading records. Editing a result invalidates dependent completion checks.

See [the Chinese guide](README.md) for the asset index and directory layout, [workbench documentation](workbench/README.md) for APIs, and [third-party notices](docs/third-party-notices.md) for bundle provenance.

Run `python3 -m unittest discover -s workbench -v` and `node workbench/test_release.cjs` to validate the backend and release boundary.

The Windows `start-workbench.cmd` launcher requires Node.js. Use `--check` to validate the local service URL without opening a browser.

Project creation specifies a total word target and major outline sections with allocation ratios. These editable settings govern reports and writing units; unallocated words are allowed temporarily, over-allocation is rejected, and AI reconciles all three views from the latest user edit, including edits made in the outline report or unit plan. PDFs scroll continuously.

Outline planning includes ordered writing units with word budgets, argument goals, evidence, paragraph plans and boundaries. The backend tracks revisions and progress; writing resumes per unit and assembles the complete manuscript. Manual full-text edits are preserved through candidate merging and explicit version confirmation.

Install or update with scripts/install-codex.ps1 on Windows or bash scripts/install-codex.sh on Linux/macOS/WSL. Both accept --check, --help and --allow-partial. The installer checks the host environment, stages a complete copy, adds a cache version suffix, verifies activated files and restores the prior installation on failure. Node.js 18+, Python 3.10+ and a plugin-capable Codex CLI are required; Pandoc is optional until DOCX export. Windows Desktop and WSL use separate installation homes. See docs/install-codex.md for details.
