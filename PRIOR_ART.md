# Prior art and attribution

ConstraintLens builds on established dependency-resolution work and openly credits its dependencies.

- **uv** is an independent Python package/project manager and resolver maintained by Astral. ConstraintLens invokes `uv pip compile`; it does not implement or claim ownership of the PubGrub dependency-resolution algorithm. See https://github.com/astral-sh/uv and https://docs.astral.sh/uv/.
- **PubGrub** is a dependency-solving algorithm with prior published implementations and documentation. ConstraintLens treats the resolver as an external engine.
- **Delta debugging (`ddmin`)** is an established test-case minimization technique. ConstraintLens implements a requirements-line minimization workflow and reports 1-minimality rather than claiming a globally minimum set.
- **Isora** was discussed during project planning as related prior work in dependency conflict explanation/repair. ConstraintLens should be described by its own interface, visual conflict inspection, minimization evidence, and resolver-verified repair workflow. Do not claim that dependency explanation or repair is a wholly new concept.

All third-party trademarks and project names belong to their respective owners. This document is an attribution note, not a claim of affiliation or endorsement.
