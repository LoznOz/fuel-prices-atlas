# FPA Security and Secret Handling v0.1

Established 9 October 2026 under v0.43. Mandatory development controls before
real provider credentials, API-tool collections or live NSW testing are used. This is a development hygiene baseline;
it adds no provider implementation, production secret store or new architecture decision.

## Repository and source control

- Never commit real API keys, OAuth/access/refresh tokens, bearer tokens, passwords or other credentials, including
  in Git history. Provider credentials are not architecture artifacts.
- Never commit local `.env`/credential files, secret API-tool environments or provider authentication/token caches.
  Use the explicit local paths covered by [.gitignore](.gitignore); add an ignore rule before using a new local filename.
- Example/template files contain obvious placeholders only. Their ignore exceptions are permission to version
  placeholders, never permission to store a real secret.
- Check `git status`, `git diff --cached` and `git check-ignore -v <local-path>` before committing. Ignore rules do
  not protect an already tracked file or prevent forced addition. Inspect staged content and run a secret scan.

## Bruno, Postman and other API tools

Committed/shared requests and collections use variables/placeholders only, such as `{{api_key}}` and
`{{bearer_token}}`. Real values belong in local environments or approved secret stores. Each contributor supplies
their own credentials where practical; do not depend on another developer's personal token. Use least privilege
and test credentials where the provider supports them.

Standard future layout (illustrative only; no live collection is added in v0.43):

```text
bruno/
  NSW/
    prices.bru
    prices_new.bru
  environments/
    example.bru    # tracked, placeholders only
    local.bru      # ignored, never committed or shared
```

Example environment values are `api_key = YOUR_API_KEY_HERE` and
`bearer_token = YOUR_BEARER_TOKEN_HERE`; these illustrate placeholder values, not a runnable collection.
Bruno environment directories ignore all files except reviewed `example.bru` and `template.bru`; local Postman
environments must use `*.local.postman_environment.json` or an ignored local-secrets directory.

Inspect every shared/exported collection or ZIP before sending, including environments, auth settings, headers,
request bodies, scripts, saved responses and generated files. Export tools may embed resolved credentials even
when requests use variables. Do not email real credentials or upload credential-bearing collections to GitHub.
Keep local credentials and token caches out of shared bundles even when Git ignores them.

Process lesson: a shared Bruno export was observed to contain real Bearer/API credentials in plain text.
This confirmed the need for environment variables/placeholders and pre-share inspection. The credential-bearing
ZIP was not imported into this repository. No values, secret hashes or private credential material are recorded here.

## GitHub Actions

Use GitHub Secrets only if controlled live CI tests genuinely require them in a separately authorized task.
No real provider credentials are added now. Never echo secrets, enable credential-bearing debug output or expose
secrets to untrusted PR code/contexts. Current CI runs synthetic tests with read-only repository permissions;
it has no provider-secret inputs. Inspect workflow changes and logs before sharing them.

## Accidental exposure

If a credential appears in a ZIP export, email, screenshot, chat, Git commit, diagnostic payload or support bundle,
assume exposure and rotate/revoke it where practical. Stop further sharing/pushing, notify its owner without
repeating the value, and use the provider's credential controls. Removing it from the latest file is insufficient
if it entered history or was shared. Review affected history, exports, logs and copies; coordinate any history
cleanup with repository owners after containment. Do not record secret values or secret hashes as incident evidence.

## Diagnostics and privacy

Use only an explicit safe allowlist, as required by the frozen
observability specification.
Never export tokens, API keys, Authorization/request headers, raw provider payloads, incremental cursors or their
hashes, precise personal coordinates, personal location labels/nicknames, Favourite aliases or arbitrary exception
internals. Safe summaries must not acquire a generic raw-data escape hatch. Inspect sanitized output before sharing.

## the maintainer and AI prompts

Never paste real provider credentials into the maintainer/the development assistant prompts. Use obvious placeholders and redact
screenshots/logs before submitting them. If an unredacted value was already shared, follow the exposure procedure
above; do not copy it into another prompt to explain the incident.
