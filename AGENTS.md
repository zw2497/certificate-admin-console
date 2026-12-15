# Repository Guidelines

## Project Structure & Module Organization

The root contains the Ocean AI Labs technical assessment brief for the Certificate Admin Console. As you scaffold the app, use `backend/` for server code, database migrations, and demo data, and `frontend/` for the React or Vue 3 UI and its assets. Keep any automated tests with the component they exercise. Use Go, Python, or Node with a mainstream backend framework and SQLite, MySQL, or PostgreSQL for persistence.

## Build, Test, and Development Commands

Document one startup command in `README.md` that uses or installs declared dependencies, initializes demo data, and launches the full app. Document how to select each seeded admin by header or token. Provide a separate command to generate 100,000 certificates for one tenant while preserving the default quick-start dataset. Record any build, lint, or verification commands once they exist.

## Coding Style & Naming Conventions

Follow the selected stack’s formatter and standard naming conventions. Keep tenant scoping in server-side data access and derive the tenant from the actor context. Preserve retry-safe issuance, auditable state changes, tenant-local dates, and deterministic export ordering.

## Testing Guidelines

Document reproduction steps for A1–A7 in the README. Verify tenant isolation, concurrent retries, idempotency-key misuse, learner outcomes, local dates and daylight saving, filtered and sorted CSV exports, and revocation auditing. For A6, confirm that repeated 100,000-row exports preserve order, each finishes within 60 seconds, and list requests succeed during export. Automated tests are optional. If added, follow the chosen runner’s discovery conventions and document the test command.

## Commits & Assessment Evidence

Commit incrementally with short, descriptive subjects. Keep AI instruction files in Git. Save complete session exports in `ai/sessions/`, index them in `ai/session-index.csv`, and link material decisions to evidence and commits in `ai/decision-log.md`. Include tool activity evidence and a completeness declaration. Record known defects and unfinished work in the README, and submit the repository URL with the final commit SHA. The candidate completes `written-answers.md` independently, without AI assistance.
