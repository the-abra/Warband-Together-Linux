# GitHub Branch Protection & Ruleset Guide

Apply these strict rules to `main` in **Settings → Rules → Rulesets** (or via `gh api`) to enforce the CI and commit policies server-side:

## Recommended `main` Ruleset

- **Restrict deletions:** Enabled
- **Block force pushes:** Enabled
- **Require a pull request before merging:**
  - Required approvals: `1` (recommended for team repos)
  - Dismiss stale pull request approvals when new commits are pushed: Enabled
  - Require conversation resolution before merging: Enabled
- **Require linear history:** Enabled (Squash or Rebase merge only)
- **Require status checks to pass before merging:**
  - `commit-lint`
  - `hygiene-and-security`
  - `ci-go-and-python`
  - `module-build`
  - Strict (require branches to be up to date before merging): Enabled
- **Require signed commits:** Recommended

## CLI Snippet (`gh api`)

```bash
REPO="OmerF-CS/Warband-Together"
gh api --method PUT "repos/${REPO}/branches/main/protection" \
  -H "Accept: application/vnd.github+json" \
  --input - <<'JSON'
{
  "required_status_checks": {
    "strict": true,
    "contexts": [
      "commit-lint",
      "hygiene-and-security",
      "ci-go-and-python",
      "module-build"
    ]
  },
  "enforce_admins": true,
  "required_pull_request_reviews": {
    "dismiss_stale_reviews": true,
    "required_approving_review_count": 1
  },
  "restrictions": null,
  "required_linear_history": true,
  "allow_force_pushes": false,
  "allow_deletions": false,
  "required_conversation_resolution": true
}
JSON
```

## Tag Protection (`v*`)

Protect release tags (`v*`) against deletion and force-push in **Settings → Rules → Rulesets → Tag ruleset**.
