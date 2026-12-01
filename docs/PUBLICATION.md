# Phase PUB · Public source preparation

Phase PUB prepares the existing AfterClass GitHub repository for public source visibility. It leaves the application on loopback and adds no product features. Phase 2M.4 and later work remain on the roadmap.

## History and privacy

- The original 19-commit history has a private Git bundle backup. Verification restored all 19 commits in a separate bare repository and checked the restored objects.
- The sanitized history preserves commit messages, dates and author names. It replaces personal author and committer email with the GitHub account’s noreply address and replaces one historical test email with a reserved example address.
- The approved rewrite removes 47 historical screenshots, the TypeScript build cache and the two previous landing portrait files. The historical screenshots received a visual review. The current portraits are procedural renders. The original local media, including the older test files, stays in private local storage.
- Fresh fictional seeds use a reserved example domain. The development sign-in still works with older local demo accounts without rewriting their email addresses.
- Gitleaks and a separate local object inventory check the current source and reachable history. The repository contains example environment files and empty storage placeholders. Runtime databases, uploaded media, logs, test reports and backups remain ignored.

## Documentation and assets

The README includes 11 optimized screenshots from an isolated demo instance, development and testing commands, security controls and the roadmap. The architecture guide has five locally rendered Mermaid diagrams. The owner confirmed publication rights for the project source and original brand artwork. [Third-party notices and asset provenance](../THIRD_PARTY_NOTICES.md)

The repository has a [responsible disclosure policy](../SECURITY.md). Public-source setup includes checking GitHub Pages is disabled and reviewing private vulnerability reporting, secret scanning and push protection at the free public-repository tier.

## Verification

| Check | Result |
| --- | --- |
| Backend | 59 Pytest tests passed from the fresh clone. The targeted production security and legacy demo sign-in run passed all 12 tests. |
| Frontend | Two Vitest tests, TypeScript and the Vite production build passed. Upgrading Vitest to 5.1.2 cleared the npm audit findings for the locked dependency tree. |
| Browser | All 56 Playwright tests passed with one and two workers. The microphone tests use browser simulation. |
| Fresh clone | PowerShell setup, clean Alembic upgrade, SQLite integrity checks, 34 fictional profiles, loopback startup and demo sign-in passed. |
| Existing local data | All 16,526 upload hashes and 28 database tables matched the original inventory. The smoke test advanced the last-active timestamp of one fictional account. |
| Documentation | All five Mermaid diagrams rendered locally. The curated WebP screenshots were inspected visually. |
| Docker | Compose schema validation passed with placeholder configuration. The local Docker engine was stopped, so the containers were not rebuilt or run in this phase. |

## Publication gate

Keep the repository private while the sanitized branch and its file tree are being verified. Check old commit and blob URLs as well as branch and tag reachability. If GitHub still serves replaced objects, request removal before changing visibility. Preserve the private bundle separately from the sanitized checkout. [GitHub’s history-cleanup guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/removing-sensitive-data-from-a-repository)

Before future pushes, run the relevant tests, inspect staged paths and scan for credentials and private data. Keep historical screenshots and other generated outputs in their ignored folders. Run the [read-only storage audit](PHASE_2M_PROGRESS.md#upload-storage-audit) to investigate local uploads. Use a separate isolated app instance for any new documentation screenshots.
