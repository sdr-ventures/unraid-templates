# unraid-templates

Public Unraid Docker templates + icons for the self-hosted stack
(**market-data service**, **fund tracker**, **finance platform**, **re-consent bot**). Public so Unraid can fetch icons
anonymously via `raw.githubusercontent.com`; the application source stays in its own
private repos.

## Icons
`icons/` holds 256×256 transparent PNGs. Reference them in a container's **Icon URL**:

```
https://raw.githubusercontent.com/sdr-ventures/unraid-templates/main/icons/<name>.png
```

Each PNG is a render of its `icons/src/<name>.svg`. `python scripts/render_icons.py` rebuilds them all from the sources; it needs `resvg-py` (see the script for the pinned version and venv).

| Container | Icon | Template |
|---|---|---|
| market-data service (dev+prod) | `icons/tape.png` | `templates/tape.xml` |
| market-data database (dev+prod) | `icons/tape-db.png` | `templates/tape-db.xml` |
| fund tracker (prod) | `icons/cef-tracker.png` | `templates/cef-tracker.xml` |
| re-consent bot | `icons/reauth-bot.png` | `templates/reauth-bot.xml` |
| kw-core | `icons/kw-core.png` | `templates/kw-core.xml` |
| kw-core-db | `icons/kw-core-db.png` | `templates/kw-core-db.xml` |
| kw-web (dev+prod) | `icons/kw-web.png` | `templates/kw-web.xml` |
| trading-research bot (prod) | `icons/gambit.png` | `templates/gambit.xml` |
| paper-trading loop (same image, paper-lab loop) | `icons/gambit.png` | `templates/gambit-loop.xml` |
| iron-tide | `icons/iron-tide.png` | `templates/iron-tide.xml` |
| kb-postgres (start 1st, `kb` network only) | `icons/kb-postgres.png` | `templates/kb-postgres.xml` |
| kb-redis (start 2nd, after kb-postgres, `kb` network only) | `icons/kb-redis.png` | `templates/kb-redis.xml` |
| kb-litellm (start 3rd, after kb-redis; needs a `litellm` database and a `config.yaml`) | `icons/kb-litellm.png` | `templates/kb-litellm.xml` |
| kb-embed (after kb-litellm, before kb-service; `kb` network only, no port) | `icons/kb-embed.png` | `templates/kb-embed.xml` |
| kb-service (start 4th, after kb-litellm) | `icons/kb-service.png` | `templates/kb-service.xml` |
| kb-ingest (after kb-service; `kb` network only, no port, CPU capped; needs an `ingest-worker` token in kb-service) | `icons/kb-ingest.png` | `templates/kb-ingest.xml` |
| kb-embedder (finance platform embedding engine; kb-service in embedder mode; internal network only, no port, no data volume, read-only root) | `icons/kb-embedder.png` | `templates/kb-embedder.xml` |
| kb-runner (the kb scheduler's script runner; kb-service in runner mode; no port, no data volume, read-only root) | `icons/kb-runner.png` | `templates/kb-runner.xml` |
| kb-hostexec (the kb host change executor; kb-service in hostexec mode; runs approved host change scripts on one host over ssh; no port, no data volume, read-only root) | `icons/kb-hostexec.png` | `templates/kb-hostexec.xml` |
| kb-learn (the kb's nightly learning pass; kb-service image with PostArgs `python -m kb_service.learn`, same icon; after kb-service, `kb` network only, no port, no data volume, host facts folder read-only at `/facts`) | `icons/kb-service.png` | `templates/kb-learn.xml` |
| kb-browser (the kb scheduler's browser runner: Playwright image running kb-service's `runner.py` from its read-only Collector folder with PostArgs `python /app/runner.py`, claims only `browser` runs, page loads through kb-egress; no port, after kb-service and kb-egress, last in the kb start order, read-only root) | `icons/kb-browser.png` | `templates/kb-browser.xml` |
| kb-extractor (finance platform statement reader; kb-service in extractor mode; internal network only, no port, no data volume, read-only root) | `icons/kb-extractor.png` | `templates/kb-extractor.xml` |
| kw-fincast (finance platform planning engine; internal network only, no port, no data volume, no egress, read-only root) | `icons/kw-fincast.png` | `templates/kw-fincast.xml` |
| kw-vault (finance platform file sandbox; internal network only, no port, no data volume, no egress, read-only root) | `icons/kw-vault.png` | `templates/kw-vault.xml` |
| kb-egress (the kb stack's VPN egress: gluetun, PIA over OpenVPN, HTTP proxy for kb-browser at `kb-egress:8888`, kill switch on; before kb-browser, `kb` network only, no port; host ExtraParams `--cap-add=NET_ADMIN`, the TUN device is its Device field; server-list updater on, `/gluetun` appdata keeps `servers.json`, seed it once with `gluetun update -enduser` per the Overview) | `icons/kb-egress.png` | `templates/kb-egress.xml` |
| kb-webui (start 5th, after kb-service) | `icons/kb-webui.png` | `templates/kb-webui.xml` |
| kw-ops-proxy (start 1st for kw-ops; the only Docker socket holder, private network) | `icons/kw-ops-proxy.png` | `templates/kw-ops-proxy.xml` |
| kw-ops (start 2nd, after kw-ops-proxy; no port, kw-internal and private network) | `icons/kw-ops.png` | `templates/kw-ops.xml` |
| kw-ingress (KW edge, dev side; publishes no port, own LAN address as a second network) | `icons/kw-ingress.png` | `templates/kw-ingress.xml` |
| kw-proxy (KW edge, dev side; publishes no port, `internal` network; host ExtraParams `--entrypoint bash`) | `icons/kw-proxy.png` | `templates/kw-proxy.xml` |
| clamav-updater (one per host; writes the signature folder, runs no scanner; bridge network, direct internet) | `icons/clamav-updater.png` | `templates/clamav-updater.xml` |
| clamav-scanner (one per stack; daemon only, reads the signature folder read-only, scratch in RAM; no port published; **required** host ExtraParams `--env TZ=UTC --user 1000:1000 --entrypoint /init-unprivileged --tmpfs /tmp:rw,uid=1000,gid=1000,mode=0750 --memory=2g`: the first two because the default entrypoint fails on the read-only signature mount, the tmpfs so scratch is RAM and recreated owned by the runtime user on every start, the memory flag caps the daemon at 2 GB) | `icons/clamav-scanner.png` | `templates/clamav-scanner.xml` |
| watchstate (watched-state sync between media servers and users; one host port, one config folder; bridge network; host ExtraParams `--user 99:100`) | `icons/watchstate.png` | `templates/watchstate.xml` |

Every template + icon in this repo must have a row here — keep this table in sync when adding either (the re-consent bot icon was added 2026-07-25 but not listed until 2026-07-27). Scripts have their own manifest under [Scripts](#scripts); the same rule applies there.

## Templates
`templates/` holds the Unraid container templates (`<Icon>` pre-set). Secrets are blank
by design — fill them in Unraid on import.

**`sync-templates.py` is the only thing that carries a template change toward a container that already exists — and it carries it as far as that container's *saved template*, not into the container itself.** Stock Unraid never merges a template change into an existing container, and that is deliberate rather than a bug: in `emhttp/plugins/dynamix.docker.manager/include/DockerClient.php`, `updateUserTemplate()` opens with `// Don't update templates, but leave code in place for future reference` and returns — on every release from 6.12 to current. Its sibling `downloadTemplates()` became a no-op only in **7.3.0**; on 6.12.x—7.2.x it is live, so registering this repo in `/boot/config/plugins/dockerMan/template-repos` there really does mirror it into `templates-usb` and refresh the *Default templates* list — but that path only populates the Add Container list (and deletes templates it no longer finds); it never touches an existing `my-*.xml`. Templates from this repo appear under **Docker → Add Container** in the *User templates* group because `sync-templates.py` seeds a `my-<name>.xml` for each; `<TemplateURL>` earns its keep by letting that script map an instance back to its template. **So: edit a template here, run `sync-templates.py`, then open the container's Edit page and press Apply.** The script rewrites `my-<name>.xml`; the container is rebuilt from that file by Apply, and equally by any container **Update** or *force update* — but never on its own. "Check for update" compares the image only.

## Fleet posture exceptions

Three rules in `tests/test_template_invariants.py` are fleet policy, not properties of a valid
template: no `Path` ships a host value, no `Device` is passed through, and `Network` is `bridge`.
A template that needs one of them is listed with its reason, and the list is the review:

| List | Key | Value |
|---|---|---|
| `HOST_PATH_BY_DESIGN` | `(template, Target)` | `(Default, reason)`: the one host value that Config may ship |
| `DEVICE_BY_DESIGN` | `(template, Target)` | `reason` |
| `NETWORK_BY_DESIGN` | `template` | `(Network, reason)` |

`DEVICE_BY_DESIGN` holds one entry: kb-egress passes `/dev/net/tun`, which OpenVPN needs for its
tunnel. The other two lists are empty. An entry must name a template and a Config of that template, and state
a non-blank reason, or the test refuses it. A template not listed is checked as before. A
`docker.sock` mount is refused whatever the lists say.

## Scripts

`scripts/` holds the repo's operational + CI tooling. Every script here must have a row:

| Script | What it is | Where it runs |
|---|---|---|
| `scripts/sync-templates.py` | Reconciles the Unraid host's `my-*.xml` container templates against this repo | Unraid host, via **User Scripts** |

> **The leak guard is the pinned kw-common `v1.15.0` guard** — nothing is vendored here. CI runs it as the
> `leak-guard` job (the reusable `leak-guard.yml`); the local hooks are written into the git directory by
> `kw-leak-guard --install-hooks` from a venv outside the tracked tree (`.venv-guard/`, ignored); allowances,
> if ever needed, live in `.leakguard.json`. It matches shapes only, so a bare hostname, codename or
> personal name still has no shape and **green CI is not clearance**: that is the project-side guard's job.
>
> `main` carries branch protection requiring `leak-guard / No internal info (leak guard)`,
> `Leak-guard tests` and `Templates are well-formed XML`, with `enforce_admins` on and `strict` set.
> **A job's `name:` is the status-check context**: renaming one does not fail its check, the required
> context simply never reports and every PR sits BLOCKED with green jobs.

### `sync-templates.py`

No parameters. Each run does **create / update / drop-deprecated** for the one
managed container template in `/boot/config/plugins/dockerMan/templates-user` that
its `TEMPLATE` setting names, **keeping each instance's applied values**:

- **CREATE** — seeds `my-<name>.xml` only when the host holds **no instance** of the template at all (no `my-<name>.xml` and no other `my-` file that maps to it, such as `my-<name>-dev.xml`), so it is ready to pick under *Add Container* on a fresh host. A host that already runs an instance gets no base stub, and the run says so (`seed SKIPPED`).
- **UPDATE** — for **every live instance** of a template (for `tape`: `my-tape.xml` *and* `my-tape-dev.xml`, …; `my-tape-db-dev.xml` is `tape-db`'s): keeps that instance's applied value for each variable, refreshes the variable's metadata (description, defaults, visibility) from the repo template, and adds variables the template has gained.
- **DROP** — a variable the instance has and the repo template lacks is **deprecated and is dropped, whatever value it holds**. Each drop is named in the run output (`DROPPED, not in repo template (deprecated): NAME (held a value)`). The pre-sync backup in `BACKUP_DIR` (secrets redacted) is the only record of it, for as long as the host's delete folder keeps it.

**The rule.** The repo template is the schema: variables, ports and paths by name, with neutral defaults. The live instance is the values. A sync copies each applied live value into the matching repo variable and adopts the repo's metadata. Not in the repo template means deprecated, and the sync drops it. To retire a variable, remove it from the repo template. To add one, add it to the repo template first, let the sync bring it to the instance, then set its value there. A variable added to a live instance only is dropped by the next sync.

Container-level settings you set per instance — image tag, network/IP, WebUI,
Extra Params, ports, the container Name — are **always preserved**. Two things are
reconciled from the repo: the `<Config>` elements, and the five identity fields
`Project`, `Repository`, `Registry`, `TemplateURL` and `Icon`. An identity field is
replaced only when the instance already holds a value for it; an empty or missing one
is not filled. `Repository` is replaced only when the live image is the same image
(same last path segment) under another owner, and the instance's tag or digest is kept.
A different image is left alone: the operator chose it. The dry run prints
`identity refreshed from repo: <field names>` for each instance it would change.

**A Path's Mode (Read/Write vs Read-only) is operator-owned, once an instance is
seeded** — a Mode you set on an existing instance survives every later sync even when
the template's own Mode changes; a template-side Mode change reaches a newly-seeded
`my-<name>.xml` only, never an instance that already exists. Every other attribute of
every Config, including a **Port's** tcp/udp Mode, keeps refreshing from the template
on every run.

Instances map to templates by their `<TemplateURL>` basename, falling back to the
longest dash-prefix of the filename — so `my-tape-db-dev.xml` maps to `tape-db`
and never to `tape`. Containers that came from anywhere else are never touched.

**One commit per run** (#103). A run first resolves `main` to its current commit and
reads the template listing and the template body at that commit, so a run right after
a merge cannot list the new templates and merge against a body a cache still serves
from before it. The first output line names the commit (`commit=<40-char sha>`).
GitHub caches the commit lookup itself for up to 60 s, so a run in the first minute
after a merge may still use the commit before it — consistently, listing and body
alike; check that line before relying on a just-merged change.
That costs two unauthenticated `api.github.com` requests per run (the commit and the
listing; the body comes from `raw.githubusercontent.com`, which is not counted), out
of GitHub's 60 per hour per IP. A run that hits the limit stops before writing
anything and says when to retry.

**Two constants at the top of the file are its only settings** — never a parameter:

| | |
|---|---|
| `TEMPLATE = None` | Not set: the run refuses before it reads or writes anything (exit non-zero, `Nothing changed.`). There is no run over every template (#102: it reconciled a `my-<name>.xml` against two templates). |
| `TEMPLATE = "tape"` | **Only** `templates/tape.xml` and its live instances. Nothing that maps to another template is created, updated, deleted, or has its backups taken — `tape-db` included, because instances are mapped against the *full* template list before the scope is applied. The output's `scope:` line names the template, so a dry run shows the scope before a live run acts on it. **Refused before anything is written** (exit non-zero, `Nothing changed.`): a name the repo does not have; a `my-tape.xml` that is really a *different* template's instance (by its `<TemplateURL>`) or a foreign container — case variants of the name such as `my-Tape.xml` included, since `/boot` is FAT32 — so fix that file's `<TemplateURL>` or rename the container; and a templates dir that cannot be listed. |
| `DRY_RUN = True` | Prints exactly what it *would* create/update/drop. Writes nothing. |
| `DRY_RUN = False` | Performs the changes. Every overwritten file is backed up first into `BACKUP_DIR`, the host's delete folder (never the flash drive). A live run refuses before any write while `BACKUP_DIR` is blank or sits on the flash drive. Writes are atomic, and a merged result is validated before it replaces the original. |

The committed copy is live but unset (`DRY_RUN = False`, `TEMPLATE = None`), so it
refuses until a copy names its template.
To validate a change first, flip `DRY_RUN` to `True`, run it, review the output, then
flip it back.

**One installed User Script per template.** Syncing one template must not ship every
*other* template's merged-but-not-yet-intended changes, so the host runs one copy per
repo template — each **identical to the repo copy except for its `TEMPLATE` line**.
A template added to the repo later gets its own copy then; no per-template copy seeds it.

**Where backups go.** `BACKUP_DIR` is the host's delete folder (a `_delete` folder on the Unraid
server, which a scheduled job purges after 2 days). It is set in each host copy, never in this repo, and
the repo copy leaves it blank. A backup is named `<instance-file>.sync-<stamp>`, or
`<instance-file>.<BACKUP_ROLE>-sync-<stamp>` when `BACKUP_ROLE` is set, so the delete rule
`<file>.<role>-<topic>` holds. The script never prunes a backup or rewrites one: the purge is the
retention. Backups written before this change stay in `templates-user/.template-sync-backups/` on
the flash drive. Move that folder out to the host's delete folder by hand; the script does not touch it.

> **Backups redact your `Mask="true"` values** (#27). `Mask="true"` is a *UI* setting —
> it makes the Unraid form render a password box, but the XML on the flash drive
> holds the value in **plaintext**. Backups used to be byte-for-byte copies, so
> every run left another cleartext copy of every token and PAT on the drive, and
> nothing pruned them.
>
> Now a backup is written with every masked value replaced by `***REDACTED***`,
> the backup goes to `BACKUP_DIR` and not to the flash drive. The script does not
> redact or prune the backups earlier versions left on the flash drive; move them out by hand.
>
> **What this costs a restore:** the structure and every non-secret value come
> back in full (except a mirror entry with no `<Config>`, redacted as unknown); a
> masked value must be re-entered. That is not much of a loss —
> `merge()` copies applied values across verbatim, so a merge cannot damage a
> secret; the backup is there in case a *merge* goes wrong.
>
> `DRY_RUN = True` covers all of this: it writes nothing, whatever `BACKUP_DIR` is.
>
> **What is redacted, stated exactly** — a `<Config>` that is `Mask="true"` in the
> instance file **or in the repo template** (#104: a live file can hold a secret with
> `Mask="false"`), and the `<Environment><Variable><Value>` mirror dockerMan writes for
> the same variable. A mirror
> entry with no `<Config>` of its name is redacted too, since nothing says it is safe;
> and a sync drops a mirror entry the repo template has no variable for, along with
> the `<Config>` it mirrored (`DROPPED legacy <Environment> mirror, not in repo template: NAME`).
> A secret passed some other way is **not** covered and never claimed to be: most
> importantly anything you typed into **`<Extra Parameters>`** (e.g.
> `-e TOKEN=...`), which is free text with no `Mask` flag to key on. Keep secrets
> in masked variables, not in Extra Parameters.

**Install as Unraid User Scripts, one per template:** for each file in `templates/`,
*Settings → User Utilities → User Scripts → Add New Script*, name it
`sync-templates-<name>` (e.g. `sync-templates-tape`), paste the file in as the script
body, and change **only** its `TEMPLATE` line to `TEMPLATE = "<name>"` (and `DRY_RUN`
while you rehearse — see above). Run it with *Run Script* (leave it unscheduled — it
is a deliberate, on-demand action, not a cron job). When the script changes, re-paste
every copy and re-set each one's `TEMPLATE` line. A copy left at `TEMPLATE = None`
refuses to run. An older single `sync-templates` copy whose `TEMPLATE = None` still runs every
template (#102): delete it. Requires python3 ≥ 3.9; stdlib
only, no dependencies to install.

## Icons
Every icon follows one style: a navy rounded tile with an outlined glyph, colored by stack (KW app gold `#D4AF37`, market-data teal `#3FB8AF`, kb violet `#A78BFA`, edge and security silver `#C9D1D9`). The 256 px PNGs in `icons/` are what templates use; their SVG sources are in `icons/src/`. A new container takes its stack's color and one role glyph.
