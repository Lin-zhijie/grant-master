# Grant-Master

Turn Chinese grant proposal writing into an auditable, recoverable, and iterative research-to-draft workflow.

English | [中文](README.md)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Codex Plugin](https://img.shields.io/badge/Codex-Plugin-111827.svg)](.codex-plugin/plugin.json)
[![Claude Code Plugin](https://img.shields.io/badge/Claude%20Code-Plugin-5B5FC7.svg)](.claude-plugin/plugin.json)

## Why

The [research workbench](workbench/README.md) provides a five-stage UI backed by real project files. GPT works in its existing conversation, publishes reports, and blocks on structured questions answered in the browser. The webpage does not start a model.

In Codex, invoke `/grant-master:auto`: it explains that the conversation drives the workflow, starts or verifies the workbench, and opens the built-in browser. The webpage shows a Codex dependency notice once per tab session. You can also run `python workbench/server.py --workspace /absolute/workspace --port 8767` (Python 3.10+, Pandoc for Word export) and invoke `/grant-master:workbench`. The Demo index and five-stage files in `.grant-master/` ship with the repository and plugin. Runtime state, credentials, caches and other user projects remain excluded. Existing worktree directories can be registered as independent projects. The file-based `workflow/` commands below remain available for existing projects.

A grant proposal is not something a single prompt can solve reliably.

It needs topic framing, literature planning, academic search, paper digestion, evidence synthesis, scheme convergence, outline planning, section writing, global review, and Word output. Asking a model to "write a proposal" often produces a fluent draft with weak evidence, drifting structure, and citations that are hard to audit.

Grant-Master constrains the whole chain. Every stage has explicit inputs, outputs, quality gates, and disk state. If context is lost, the workflow can resume. If direction is wrong, it can be corrected from intermediate artifacts. Before writing the final draft, you can inspect the evidence ledger, scheme blueprint, and writing units.

Best for:

- Chinese grant proposal drafts, including NSFC, university funds, and research plans;
- entering a new research area through structured literature search and synthesis;
- proposal architecture, including volume budgets, writing units, figure/table plans, and citation plans.

Not for:

- submitting generated text without human review;
- fabricating applicant background, team conditions, budgets, or policy commitments;
- bypassing paywalls to obtain papers.

## See It

The webpage reads the actual example files in [.grant-master/projects/demo](.grant-master/projects/demo/README.md). [demo.json](.grant-master/demo.json) stores relative paths and display metadata, without duplicating report bodies.

- [Topic report](.grant-master/projects/demo/preparation/preparation.md)
- [Literature perspective](.grant-master/projects/demo/literature/perspective.md)
- [Scheme](.grant-master/projects/demo/scheme/scheme.md)
- [Outline](.grant-master/projects/demo/outline/outline.md)
- [Manuscript](.grant-master/projects/demo/writing/manuscript.md)
- [Review](.grant-master/projects/demo/writing/review.md)

A fresh checkout registers these files in place; a separate workspace receives a copy on first startup. Existing workspaces retain their state and edits. The example demonstrates the interface and workflow, without certifying research quality.

## Usage

### Install

#### Codex

Let Codex install the plugin for you. Start a new Codex conversation and send this request:

```text
Please install the Grant-Master Codex plugin from https://github.com/Lin-zhijie/grant-master. Clone the repository, run scripts/install-codex.sh, or scripts/install-codex.ps1 on Windows, and tell me whether installation succeeded.
```

If you have already cloned the repository, run this from the repository root:

```bash
bash scripts/install-codex.sh
```

Windows PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File scripts/install-codex.ps1
```

For detailed installation behavior and troubleshooting, see the Chinese [Codex Desktop install guide](docs/install-codex.md).

After installation, test it in any proposal workspace:

```text
/grant-master:auto 状态
```

#### Claude Code CLI

Download or clone the project:

```bash
git clone <repo-url> grant-master
```

Make sure the project path is `~/.claude/skills/grant-master` or `C:/Users/<user>/.claude/skills/grant-master`.

Then run:

```bash
claude plugin init grant-master
```

#### Dependencies

```bash
sudo apt install pandoc curl
```

Optional dependencies:

```bash
pip install weasyprint python-docx
```

Browser-based academic search, such as Google Scholar or CNKI, requires Node.js 22+, Chrome remote debugging, and the local CDP proxy:

```bash
bash scripts/academic-search/check-deps.sh
```

### File-mode start

Create a `topic.md` file in your proposal workspace:

```markdown
# Research on Intelligent Network Resource Scheduling for High-Performance Distributed Training

Please generate a Chinese grant proposal around:

- Project type: youth project / general project / university fund
- Research object: high-performance networking, RDMA, distributed training
- Problem: network performance isolation and resource scheduling in multi-tenant training
- Expected output: algorithms, system prototype, experimental validation
```

Optional context:

```text
requirements.md          # call requirements, section rules, page/word limits
applicant_profile.md     # applicant background, papers, projects, platforms
references/Template.docx # official template or target Word style
```

Start collaborative mode:

```text
/grant-master:auto 使用纯文件流程
```

Start automatic mode:

```text
/grant-master:auto --auto 使用纯文件流程
```

Use collaborative mode for the first run. It pauses at key points so you can confirm whether to continue research, converge the scheme, start writing, or export DOCX.

## File-mode workflow

```text
01_topic
  ↓
02_literature_plan → 03_academic_search → 04_paper_digest → 05_synthesis
  ↑                                                              │
  └──────── research loop ───────────────────────────────────────┘
                                                                  ↓
06_helm
  ↓
07_outline
  ↓
08_section_write  ←──── 10_review routes P0 issues back here
  ↓
09_assemble
  ↓
10_review
  ↓
11_output
```

Common commands:

```text
/grant-master:auto              # continue from current state
/grant-master:auto --auto       # run until completed or blocked
/grant-master:auto 状态         # show progress
/grant-master:auto 继续         # resume
/grant-master:auto 继续调研     # force another research round
/grant-master:auto 进入方案     # move from synthesis to scheme planning
/grant-master:auto 审阅         # assemble and review
/grant-master:auto 输出         # export DOCX after review passes
```

Manual stage commands:

```text
/grant-master:01-topic
/grant-master:02-literature-plan
/grant-master:03-academic-search
/grant-master:04-paper-digest
/grant-master:05-synthesis
/grant-master:06-helm
/grant-master:07-outline
/grant-master:08-section-write
/grant-master:09-assemble
/grant-master:10-review
/grant-master:11-output
```

## Output

File mode writes outputs to `workflow/` in the workspace where you run it. The web workbench uses five-stage project directories and backend-managed state, as described in the [workbench guide](workbench/README.md):

```text
workflow/
├── proposal_state.yaml
├── 03_academic_search/     # search reports, candidates, download state
├── 04_paper_digest/        # paper digests, paper index
├── 05_synthesis/           # current view, evidence ledger
├── 06_helm/                # scheme blueprint, decision log
├── 07_outline/             # outline, volume budget, writing units
├── 08_section_write/       # unit drafts
├── 09_assemble/            # proposal_draft.md / pdf
├── 10_review/              # P0/P1/P2 review output
└── 11_output/              # proposal.docx
```

`auto` updates state only after required stage outputs exist and are non-empty. See [docs/workflow-contract.md](docs/workflow-contract.md).

## Safety

Grant-Master only downloads legally accessible open full text, including arXiv, PubMed Central, Semantic Scholar `openAccessPdf`, OpenAlex, Unpaywall, publisher-marked open PDFs, and local PDFs manually placed in `papers/inbox/`.

For papers that require institutional access or have no confirmed open full text, the workflow records DOI, source URL, open-access status, and legal access suggestions. It does not download them, search for paywall bypasses, or use Sci-Hub, LibGen, or similar sources.

Browser-based search uses a local CDP proxy to control Chrome and may inherit browser login state. Do not expose the `127.0.0.1` proxy port, do not run browser automation in untrusted environments, and do not commit cookies, sessions, screenshots, logs, unauthorized PDFs, or sensitive files.

See [docs/compliance.md](docs/compliance.md) and [references/academic-search/search-protocol.md](references/academic-search/search-protocol.md).

## Asset status

Both plugin manifests declare version `0.1.1`. The current UI is in `workbench/site`, with its server, CLI and integration checks in [workbench](workbench/README.md). Skills, worker contracts, scripts, references, tests, icons, installation docs and plugin manifests remain maintained source assets. See the [root asset index](README.md#development) for each directory. Historical designs in `runs/` and local `AGENTS.md` are excluded from Git and plugin installation. Only the Demo index and assets inside `.grant-master/` are published; its runtime state, credentials and other projects are excluded.

The conversation drives research; saving in the browser does not start or wake a stopped model. Data handling is described in [SECURITY.md](SECURITY.md); pinned frontend dependencies and licenses are indexed in [third-party notices](docs/third-party-notices.md).

## Development

Lightweight checks:

```bash
git diff --check
bash -n scripts/academic-search/check-deps.sh
bash -n scripts/academic-search/self-test.sh
node --check scripts/academic-search/cdp-proxy.mjs
node --check scripts/academic-search/oa-pdf-download.mjs
node --test tests/academic-search/*.test.mjs tests/codex/*.test.mjs
python3 -m unittest discover -s workbench -v
node workbench/test_release.cjs
```

The academic search module adapts ideas from [ustc-ai4science/academic-search](https://github.com/ustc-ai4science/academic-search). See [docs/third-party-notices.md](docs/third-party-notices.md).

## License

MIT License. See [LICENSE](LICENSE).
