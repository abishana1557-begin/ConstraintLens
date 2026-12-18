# ConstraintLens

**Understand and resolve Python dependency conflicts.**

ConstraintLens is a local web application for inspecting Python requirements. It asks `uv` to resolve a manifest, uses delta debugging (`ddmin`) to isolate a 1-minimal conflict-inducing subset, proposes conservative exact-pin relaxations, and validates each proposed manifest by running the resolver again.

This rebuild uses the UI direction agreed for the project: Roboto typography, a white/light-grey interface, indigo actions, a requirements editor, and a large results dashboard with overview, dependency graph, minimal conflict set, repair comparison, and methodology.

## What is implemented

- Paste requirements or upload a UTF-8 `.txt` / `.in` file.
- Parse ordinary package requirements with source line numbers.
- Run `uv pip compile` in an isolated temporary directory. ConstraintLens does **not** install packages into the application's Python environment.
- Distinguish successful resolution, resolver-classified conflicts, and other resolver errors.
- Run classic chunk-based `ddmin` only when a dependency conflict is classified. The result is described accurately as **1-minimal relative to the supplied requirement lines and resolver observations**, not globally minimum.
- Generate a deliberately conservative repair family: relax a non-wildcard exact `==` pin on a requirement in the minimized set to `>=` that version.
- Re-run `uv` on the entire modified manifest. Only successful candidates receive the label **Resolution Verified**. This does not prove application/API/runtime compatibility.
- Show resolver diagnostics, graph data, reduction checks, repair evidence, and export a JSON report.

## Requirements

- Python 3.10+
- Node.js 20+ and npm
- `uv` installed and available on `PATH` (required for live dependency resolution)
- Internet access to the configured Python package index for normal online resolution. The current API does not expose an offline toggle.

Install `uv` using the official instructions: https://docs.astral.sh/uv/getting-started/installation/

## Run locally

### 1. Backend

From the project root:

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

API health: http://127.0.0.1:8000/api/health  
Interactive API docs: http://127.0.0.1:8000/docs

### 2. Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the Vite URL printed in the terminal (normally http://localhost:5173).

For a production frontend build:

```bash
cd frontend
npm run build
```

The frontend reads `VITE_API_URL`; by default it calls `http://localhost:8000`. Set this environment variable to the deployed API URL when building for deployment. Configure `CONSTRAINTLENS_CORS_ORIGINS` on the API with the exact frontend origin(s). Example files are provided.

## Example input

The landing page's example input deliberately includes an incompatible pair of direct NumPy constraints so that the conflict workflow can be demonstrated when `uv` is installed and can access the package index:

```text
numpy==1.24.4
numpy>=1.26.0
pandas==2.1.0
```

This is a demonstration input, not a hard-coded result. All displayed analysis data comes from the API response. The graph shows direct requirements and transitive dependencies emitted by uv. Edges are added only when uv provides `# via` provenance; the application does not invent missing dependency edges.

## Project structure

```text
ConstraintLens/
├── backend/
│   └── main.py                 # FastAPI endpoints and orchestration
├── constraintlens/
│   ├── models.py               # Typed engine result models
│   ├── requirements_parser.py  # Conservative requirements parser
│   ├── resolver.py             # Isolated uv pip compile wrapper
│   ├── minimizer.py            # ddmin and 1-minimality checks
│   ├── repair.py               # Candidate generation + resolver verification
│   ├── graph.py                # Graph model helpers
│   └── reports.py              # Report helpers
├── frontend/
│   ├── src/App.tsx             # Landing page and complete results dashboard
│   ├── src/styles.css          # Responsive visual system
│   └── package.json
├── tests/
├── samples/
├── requirements.txt
├── .env.example
└── README.md
```

## Safety and interpretation

- Requirements parsing intentionally rejects recursive include files, editable installs, local paths, VCS URLs and index directives. Do not paste untrusted installation directives into the application.
- The resolver is invoked with `uv pip compile`, not `pip install`; however, dependency resolution can access the configured package index and may disclose package names/versions to that index.
- Do not expose the API publicly without adding authentication, rate limiting, request-size limits at the reverse proxy, and stricter process isolation.
- A resolver failure is not automatically a dependency conflict. Resolver-classified conflicts enter minimization; when the resolver is unavailable, a separate local fallback is used only for directly provable version-specifier contradictions and is labelled accordingly.
- `ddmin` returns a 1-minimal subset under its tested predicate, not necessarily the globally smallest subset.
- Repair suggestions are hypotheses. **Resolution Verified** means only that `uv` resolved the complete modified manifest in the validation run. It is not a claim that the application will run correctly or remain API-compatible.
- The dependency graph shows supplied requirements and transitive packages from resolver output. Edges are included only when uv emits `# via` provenance, plus explicit junctions for same-package constraints in the minimized conflict set. It is not a formal complete dependency provenance graph.

## Tests

```bash
python -m pip install pytest
python -m pytest -q
```

Unit tests cover parsing and minimization using a deterministic fake resolver. Live package-index resolution must be tested separately in an environment with `uv` and network access.

## Prior art and attribution

See [PRIOR_ART.md](PRIOR_ART.md). ConstraintLens uses the `uv` resolver as an underlying tool and builds its own conflict-minimization, repair-validation workflow, API and interface around it. It does not claim to have invented PubGrub or the underlying dependency solver.

## License

MIT. See [LICENSE](LICENSE).
