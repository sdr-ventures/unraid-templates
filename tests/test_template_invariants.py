"""Every template in this repo, held to the properties a PUBLIC Unraid template must have.

These rules began life in a tl;dw-specific test file (removed when tl;dw was retired), and
none of them was specific to it: a credential field that ships a working default, an image
reference that moves under an Update, a `Default=` attribute that disagrees with the element
text, an icon the README does not list — each is a defect in ANY template here, and each is
silently undone by an edit that looks like tidying. Issue #57 asked for them to be lifted so
they are enforced by CI over `templates/*.xml` rather than by review.

Nothing here is caught by the leak guard (these are not internal values) or by the XML job
(the file still parses either way), which is why it is caught here.

⚠️ ASSERT ON `Target`, NEVER ON `Name` ALONE. `Name` is the label Unraid draws beside the
field; `Target` is the string that becomes the environment variable. Keying on `Name` let a
mutation that re-pointed a server-side key at a browser-visible variable pass a whole suite.

⚠️ RULES BY SHAPE, NOT BY ROSTER. A hardcoded list of credential fields leaves the next one
unguarded on the day it is added. The credential rules are driven by the shape of the
variable name, with a small named exception set for the false positives.

⭐ A `<Config>` CARRIES ITS VALUE TWICE — the `Default="…"` attribute AND the element text.
An edit that updates one and not the other is half a change, and which half Unraid honours
is not something to discover in production. The agreement is asserted on every Config.

WHAT THIS FILE DOES NOT CLAIM, so that a guard implying coverage it lacks does not ship:
  * The icon rule proves an icon CAN carry transparency, not that any pixel is transparent.
  * Nothing here runs a container, reads an image or checks that an application actually
    READS a variable. Whether a field is inert is established against the application's
    source, by hand, when a template is written or audited.
  * The exceptions below (a privileged runner, a rolling database tag, a Redis command line)
    are DECISIONS recorded as data, each with the reason beside it. Adding to one of those
    sets is the cheap way to make this file pass; it is also how a decision gets made
    without being noticed, so every entry carries the why.
"""

import copy
import hashlib
import pathlib
import re
import xml.etree.ElementTree as ET

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]
TEMPLATES = REPO / "templates"
ICONS = REPO / "icons"
README = REPO / "README.md"
RAW_PREFIX = "https://raw.githubusercontent.com/sdr-ventures/unraid-templates/main/"

# Every template, discovered — a new file is covered the day it lands, with no roster to update.
NAMES = sorted(p.stem for p in TEMPLATES.glob("*.xml"))

# A variable whose name ends this way carries a credential. Wide on purpose: a confirming
# round walked eight real-world spellings past a narrower version (_APIKEY, _PASSWD, _KEYS,
# _CREDENTIALS, _PASSPHRASE, SECRET_KEY_BASE …), each shipping a working secret.
CREDENTIAL_SHAPE = re.compile(
    r"(?:[._]|^)(?:API_?KEYS?|AUTH_?KEYS?|KEYS?|KEY_BASE|SECRETS?|SALT|TOKEN|PAT|PASSWORD|PASSWD|"
    r"PASS|PASSPHRASE|CREDENTIALS?|BEARER|PRIVKEY|PW|PWD)$",
    re.IGNORECASE,   # `db_password` and `Smtp__Password` are the same secret as DB_PASSWORD;
)                    # the dot is for a Label such as `com.example.password`

# Names that LOOK credential-shaped and are not. Keep it SMALL: every entry is a hole.
#   SEL_PASS — the re-consent bot's CSS selector for the password FIELD on a login page; a selector,
#              not a secret, and the first false positive this rule met in a shipped template.
#   SORT_KEY, PARTITION_KEY, SECOND_PASS — no template carries these yet; they are the
#              ordinary non-secret spellings a wider version of this rule met, kept so the
#              first template that needs one adds a field rather than deleting the rule.
#   JWT_PUBLIC_KEY, AUTHORIZED_KEYS — the PUBLIC half of a keypair / an SSH authorized_keys
#              list: both are meant to be shared, not blanked-and-masked, and both end in
#              `KEY`/`KEYS`, which CREDENTIAL_SHAPE matches on shape alone (unraid-templates#63).
NOT_A_CREDENTIAL = frozenset(
    {"SORT_KEY", "PARTITION_KEY", "SECOND_PASS", "SEL_PASS", "JWT_PUBLIC_KEY", "AUTHORIZED_KEYS"}
)

# Values upstreams ship as placeholders. Checked against CREDENTIAL-SHAPED fields only —
# "default" and "secret" are ordinary values for an enum setting elsewhere.
PLACEHOLDER_CREDENTIALS = frozenset(
    {"change-me", "changeme", "change_me", "changed", "default", "test-key", "password", "secret"}
)

# Not credential-shaped, but carries a password INSIDE the value: a Postgres URL has the
# password in it. Masked wherever it appears, in any template.
URL_VARIABLES_THAT_CARRY_A_PASSWORD = frozenset({"DATABASE_URL"})

# A URL's userinfo component (`scheme://user:pass@host`) carries a WORKING credential the same
# way a dedicated credential field does — `redis://:hunter2@host.example:6380/0` is a live
# secret whether or not the variable's NAME is on the list above. Checked against every Config
# value and every <Environment> value, not just URL_VARIABLES_THAT_CARRY_A_PASSWORD, because the
# leak is in the VALUE's shape, not the field's name.
URL_USERINFO_PASSWORD = re.compile(r"://[^/@\s]*:[^/@\s]+@")

# An image reference is pinned when its tag CANNOT be re-pointed at different content: a
# full semver tag by convention, or a per-commit / digest reference by construction.
PINNED_TAG = re.compile(
    r"^(?:v?\d+\.\d+\.\d+(?:[.\-+][\w.\-]*)?|sha-[0-9a-f]{7,40}|[0-9a-f]{7,40})$")
# Matched as a whole dot/dash/plus-separated COMPONENT of the tag, never as a substring:
# `2.336.0-ubuntu-devel` and `1.2.3-mainline` are fixed variants, `0.0.0-nightly` is not.
CHANNEL_WORDS = ("latest", "main", "master", "dev", "nightly", "edge", "rolling", "stable",
                 "snapshot", "canary", "unstable", "testing", "preview")


def channel_word_in(tag):
    return next((w for w in CHANNEL_WORDS
                 if re.search(rf"(?:^|[.\-+_]){w}(?:[.\-+_]|$)", tag, re.IGNORECASE)), None)

# Images whose upstream numbers releases MAJOR.MINOR, so a two-component tag names exactly
# one release there (`postgres:16.14` is a release; `postgres:16` is the moving line). On a
# semver project the same two-component tag is a moving minor line, which is why this is an
# allowance per image basename and not a loosening of PINNED_TAG.
TWO_COMPONENT_RELEASE_IMAGES = frozenset({"postgres"})
TWO_COMPONENT_TAG = re.compile(r"^\d+\.\d+(?:[.\-+][\w.\-]*)?$")   # 16.14, 16.14-alpine

# The fleet's OWN images publish a moving release channel BY DESIGN — the deploy model is
# "the container pulls :stable (or :latest, for a repo with no version tags) and an Update
# takes the new release". So for an image under this prefix the template ships the channel
# tag, and a pinned tag there would be the defect: it would freeze a deployment on one
# release for ever. Third-party images get the opposite rule, because nobody here controls
# what a moving tag on Docker Hub will point at tomorrow.
# Both prefixes are the fleet's own images, during the org-move transition (ORG-REPUBLISH-1):
# GHCR packages don't move with a repo transfer, so iron-tide (not yet republished) still deploys
# from texasdaddy while everything already republished, the trading-research bot included, deploys from sdr-ventures.
FLEET_IMAGE_PREFIX = ("ghcr.io/texasdaddy/", "ghcr.io/sdr-ventures/")
FLEET_CHANNEL_TAGS = frozenset({"stable", "latest"})
# The one owner every fleet template must publish under, in Repository, Registry and Project.
# texasdaddy stays in FLEET_IMAGE_PREFIX while some fleet releases still publish there, so a
# template that names it fails the owner rule below until it is repointed.
FLEET_OWNER = "sdr-ventures"
# Fleet images that are version-pinned on purpose, each a visible decision: they ship a
# (v-prefixed) release tag, never a channel, and an Update is a deliberate bump of that pin.
# The kb stack publishes only vX.Y.Z release tags (PUBLISHED_TAG_RULE below), so each template
# names the release its live instance runs.
FLEET_PINNED_BY_DESIGN: frozenset[tuple[str, str]] = frozenset({
    ("kb-service", "ghcr.io/sdr-ventures/kb-service:v0.192.103"),
    ("kb-embedder", "ghcr.io/sdr-ventures/kb-service:v0.192.103"),
    ("kb-runner", "ghcr.io/sdr-ventures/kb-service:v0.192.103"),
    ("kb-hostexec", "ghcr.io/sdr-ventures/kb-service:v0.192.103"),
    ("kb-learn", "ghcr.io/sdr-ventures/kb-service:v0.192.103"),
    ("kb-extractor", "ghcr.io/sdr-ventures/kb-service:v0.192.103"),
    ("kb-ingest", "ghcr.io/sdr-ventures/kb-ingest:v0.192.103"),
    # kw-ops has no :stable yet (the first non-rc tag is the PM's to cut), so it runs the published
    # release candidate. Moves to a vX.Y.Z when a release is cut.
    ("kw-ops", "ghcr.io/sdr-ventures/kw-ops:v0.1.0-rc.4"),
    # The re-consent bot publishes vX.Y.Z from a version tag and moves :latest with it (D268); the
    # template names the release the live instance runs.
    ("reauth-bot", "ghcr.io/sdr-ventures/reauth-bot:v1.0.0"),
})
# The tag rule each publisher releases by, recorded here so the check runs offline. A tag outside
# the rule is one the registry does not publish, so a template that names it cannot pull.
#   kb-service: its release workflow publishes only vX.Y.Z and says there is no floating tag.
#   kb-ingest: the registry holds vX.Y.Z tags and no latest.
#   kw-ops: its release workflow publishes vX.Y.Z and vX.Y.Z-rc.N, with a moving :dev for rc tags.
PUBLISHED_TAG_RULE = {
    "ghcr.io/sdr-ventures/kb-service": re.compile(r"^v\d+\.\d+\.\d+$"),
    "ghcr.io/sdr-ventures/kb-ingest": re.compile(r"^v\d+\.\d+\.\d+$"),
    "ghcr.io/sdr-ventures/kw-ops": re.compile(r"^v\d+\.\d+\.\d+(-rc\.\d+)?$"),
}

# Third-party references that do NOT satisfy the pin rule, each a visible decision:
#   kb-redis    redis:7.4-alpine        — the 7.4 patch line: an Update takes security fixes and never
#                                         a new minor; the blast radius is a cache and a budget
#                                         counter, stated in the template.
ROLLING_TAG_EXCEPTIONS = frozenset({("kb-redis", "redis:7.4-alpine")})

# No template in this repo currently needs Privileged by design. When one does, name it here
# and carry the trust model in the README and the template's own field descriptions.
PRIVILEGED_BY_DESIGN = frozenset()

# Templates that mount the Docker socket by design. kw-ops-proxy is the socket's ONLY holder: it
# passes three GET requests and refuses the rest (docs in kw-ops, D222), and its mount is read-only.
# (Named kw-ops-proxy, not docker-proxy: the kw- prefix files it under the KW stack.)
# Anything else that names the socket still fails the check below.
DOCKER_SOCKET_BY_DESIGN = frozenset({"kw-ops-proxy"})

# PostArgs is appended after the image name: it is the container's COMMAND LINE, and a shell
# command there can export anything over the values asserted in this file. the paper-trading loop needs it
# because it runs the trading-research bot's image with the paper-lab loop as its command. kb-redis runs an sh wrapper so the
# password comes from its REDIS_PASSWORD Variable instead of a template field; kb-litellm
# points the proxy at its mounted config file (PostArgs replaces the image's CMD). kw-proxy's
# PostArgs is the squid arguments behind its sync entry script; the host's --entrypoint bash
# (ExtraParams, operator-owned) runs it, and the PostArgs holds no shell expansion. kb-browser runs kb's
# browser runner from its read-only Collector mount, so its PostArgs is `python /app/runner.py` (no expansion).
# kb-learn runs the kb-service image's learning pass, so its PostArgs is `python -m kb_service.learn` (no expansion).
POSTARGS_BY_DESIGN = frozenset({"gambit-loop", "kb-redis", "kb-litellm", "kb-browser", "kw-proxy", "kb-learn",
                                "kb-postgres"})

# The privilege-posture rules are fleet policy, so a template that needs one is listed here
# with the reason, and the entry is the review. An entry must name
# a real template (and, for a Path or Device, one of its Configs) and state a non-blank reason;
# test_every_posture_exception_states_a_reason refuses one that does not.
# A Path entry names the exact host Default the Config may ship; any other host path is refused.
HOST_PATH_BY_DESIGN: dict[tuple[str, str], tuple[str, str]] = {}   # (template, Target) -> (Default, reason)
DEVICE_BY_DESIGN: dict[tuple[str, str], str] = {                   # (template, Target) -> reason
    ("kb-egress", "/dev/net/tun"): (
        "OpenVPN (gluetun) builds the VPN tunnel on the kernel TUN device and cannot run without it; "
        "only /dev/net/tun is passed, a generic device node with no host-specific value. Its other "
        "need, --cap-add=NET_ADMIN, is documented in the template header as Extra Parameters."),
}
NETWORK_BY_DESIGN: dict[str, tuple[str, str]] = {}                 # template -> (Network, reason)

# The attribute set every Config must carry. `sync-templates.py` keys on Type/Target/Name and
# refreshes the rest from the repo copy; Unraid renders all nine. A Config missing one is
# rendered or merged differently from its neighbours, silently.
CONFIG_ATTRIBUTES = ("Name", "Target", "Default", "Mode", "Description", "Type", "Display",
                     "Required", "Mask")
CONFIG_TYPES = frozenset({"Variable", "Path", "Port", "Device", "Label"})
DISPLAY_VALUES = frozenset({"always", "advanced", "always-hide", "advanced-hide"})
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
WEBUI_PORT = re.compile(r"\[PORT:(\d+)\]")

_CACHE = {}


def template(name):
    if name not in _CACHE:
        path = TEMPLATES / (name + ".xml")
        assert path.is_file(), f"{path} is missing"
        _CACHE[name] = ET.parse(path).getroot()
    return _CACHE[name]


def configs(root):
    # iter(), not findall(): findall sees direct children only, so a Config wrapped in any
    # element at all would become invisible to every rule below.
    return list(root.iter("Config"))


def var_name(cfg):
    """The environment variable a Config actually sets: `Target`, else `Name` — the same
    fallback `sync-templates.py` uses, so a Config with no Target is the same variable here
    that it is there. Stripped, because that script strips too."""
    return (cfg.get("Target") or cfg.get("Name") or "").strip()


def is_variable(cfg):
    # A missing or oddly-cased Type must not be a way out of the variable rules.
    return (cfg.get("Type") or "Variable").strip().lower() == "variable"


def value_of(cfg):
    """The two places a value lives: the attribute and the element text — VERBATIM.

    Not stripped: Unraid's importer (`xmlToVar` in dynamix.docker.manager) hands the container
    exactly the bytes between the tags, with no trim, so `>info </Config>` beside
    `Default="info"` ships `LOG_LEVEL="info "` — the half-change the agreement rule exists for,
    and one a stripping comparison waved through.
    """
    return ((cfg.get("Default") or ""), (cfg.text or ""))


def is_label(cfg):
    return (cfg.get("Type") or "").strip().lower() == "label"


def secret_bearing(cfg):
    """Configs whose VALUE reaches the container or the public: variables and labels."""
    return is_variable(cfg) or is_label(cfg)


def is_credential_name(name):
    return name.upper() not in NOT_A_CREDENTIAL and bool(CREDENTIAL_SHAPE.search(name))


# The v1 template blocks Unraid's importer still reads beside <Config> — `<Data><Volume>` for
# mounts and `<Networking>` for the mode/ports. `sync-templates.py` reconciles <Config> only,
# so a mount declared this way is invisible to every rule here AND to the sync tool; a docker
# socket smuggled in a <Volume> block imported fine and passed the whole file. Forbidden
# outright: this repo declares everything as <Config>.
LEGACY_BLOCKS = ("Data", "Networking")


def environment_pairs(root):
    """The <Environment><Variable> block Unraid writes beside <Config>, as (name, value).
    Templates are commonly authored by exporting a configured container, so a secret can
    arrive through this block while every <Config> still reads correctly."""
    pairs = []
    for var in root.iter("Variable"):
        name = (var.findtext("Name") or "").strip()
        value = (var.findtext("Value") or "").strip()
        if name:
            pairs.append((name, value))
    return pairs


def icon_basename(root):
    icon = (root.findtext("Icon") or "").strip()
    return icon.rsplit("/", 1)[-1]


def test_there_are_templates_to_check():
    # The vacuity guard for every parametrised test below: a glob that finds nothing would
    # make the whole file pass by having nothing to look at.
    assert len(NAMES) >= 2, f"templates/ holds {NAMES!r}"


def test_every_template_is_at_the_top_level_where_the_rules_and_the_sync_tool_look():
    # NAMES is a non-recursive glob because that is what sync-templates.py lists; an XML file
    # in a subdirectory would be fetchable by URL and checked by nothing.
    everything = {p.relative_to(TEMPLATES).as_posix() for p in TEMPLATES.rglob("*") if p.is_file()}
    covered = {f"{n}.xml" for n in NAMES}
    assert everything == covered, (
        f"templates/ holds files the rules do not cover: {sorted(everything - covered)}"
    )


@pytest.mark.parametrize("name", NAMES)
def test_no_legacy_v1_block_declares_anything_beside_the_configs(name):
    root = template(name)
    for tag in LEGACY_BLOCKS:
        assert root.find(tag) is None, (
            f"{name}: carries a <{tag}> block — Unraid imports it, sync-templates.py ignores it, "
            f"and no rule here sees it; declare it as <Config> instead"
        )


@pytest.mark.parametrize("name", NAMES)
def test_the_template_names_itself_and_declares_something(name):
    root = template(name)
    assert root.tag == "Container", f"{name}: root is <{root.tag}>, not <Container>"
    assert (root.findtext("Name") or "").strip() == name, (
        f"{name}: <Name> is {root.findtext('Name')!r} — sync-templates.py seeds my-<Name>.xml "
        f"from it, so it must match the file"
    )
    assert configs(root), f"{name}: no Config elements at all"
    for tag in ("Repository", "Overview", "Description", "Category"):
        assert (root.findtext(tag) or "").strip(), f"{name}: <{tag}> is empty"


@pytest.mark.parametrize("name", NAMES)
def test_every_config_carries_the_full_attribute_set_with_known_values(name):
    for cfg in configs(template(name)):
        label = cfg.get("Name") or cfg.get("Target") or "<unnamed>"
        missing = [a for a in CONFIG_ATTRIBUTES if cfg.get(a) is None]
        assert not missing, f"{name}: Config {label!r} lacks {missing}"
        kind = cfg.get("Type").strip()
        assert kind in CONFIG_TYPES, f"{name}: Config {label!r} has Type={kind!r}"
        assert cfg.get("Display").strip() in DISPLAY_VALUES, (
            f"{name}: Config {label!r} has Display={cfg.get('Display')!r}"
        )
        for flag in ("Required", "Mask"):
            assert cfg.get(flag).strip() in ("true", "false"), (
                f"{name}: Config {label!r} has {flag}={cfg.get(flag)!r}, not true/false"
            )
        if kind == "Port":
            assert cfg.get("Mode").strip() in ("tcp", "udp"), f"{name}: port {label!r} Mode"
            assert cfg.get("Target").strip().isdigit(), f"{name}: port {label!r} Target"
        if kind == "Path":
            assert cfg.get("Mode").strip().startswith(("rw", "ro")), f"{name}: path {label!r} Mode"
            assert cfg.get("Target").strip().startswith("/"), f"{name}: path {label!r} Target"
        if kind == "Variable":
            assert ENV_NAME.match(var_name(cfg)), (
                f"{name}: variable {label!r} sets {var_name(cfg)!r}, not a valid env name"
            )


@pytest.mark.parametrize("name", NAMES)
def test_every_required_config_is_displayed_without_show_more(name):
    # UT-BACKUP-AUDIT / INFRASTRUCTURE.md §2.B.11: a Required field hidden behind "Show more
    # advanced settings" can be applied unset — Unraid does not block Apply on a hidden
    # Required Config the way it does on a visible one left blank. A 2026-09-20 manual sweep
    # found the fleet already clean; this is the automated guard so a future Config addition
    # cannot silently regress it.
    for cfg in configs(template(name)):
        label = cfg.get("Name") or cfg.get("Target") or "<unnamed>"
        if (cfg.get("Required") or "").strip() == "true":
            assert (cfg.get("Display") or "").strip() == "always", (
                f"{name}: Config {label!r} is Required=true but Display="
                f"{cfg.get('Display')!r}, not 'always' — a required field must never be "
                f"behind Show more advanced settings"
            )


@pytest.mark.parametrize("name", NAMES)
def test_the_default_attribute_and_the_element_text_agree(name):
    # The value lives twice. A change that updates one is half a change, and which half
    # Unraid honours is not something to discover in production.
    for cfg in configs(template(name)):
        default, text = value_of(cfg)
        assert default == text, (
            f"{name}: Config {cfg.get('Name')!r} has Default={default!r} but element text "
            f"{text!r} — update BOTH"
        )


@pytest.mark.parametrize("name", NAMES)
def test_no_two_configs_share_a_name_or_a_variable_target(name):
    # A second Config with the same Name shadows the first for any reader that looks up by
    # label; a second with the same Target hands the container two values for one variable,
    # and which one wins is an ordering accident. The same collision exists for a Path (two
    # Configs mounting the same container path) and for a Port (two Configs publishing the
    # same container port in the same Mode) — a tcp+udp pair on ONE port number is legitimate,
    # which is why Port is keyed on (Mode, Target) and not Target alone.
    root = template(name)
    cfgs = configs(root)
    names = [(c.get("Name") or "").strip() for c in cfgs]
    targets = [var_name(c) for c in cfgs if is_variable(c)]
    paths = [var_name(c) for c in cfgs if (c.get("Type") or "").strip().lower() == "path"]
    ports = [((c.get("Mode") or "").strip(), var_name(c))
             for c in cfgs if (c.get("Type") or "").strip().lower() == "port"]
    assert len(names) == len(set(names)), f"{name}: duplicate Config Name in {names}"
    assert len(targets) == len(set(targets)), f"{name}: duplicate variable Target in {targets}"
    assert len(paths) == len(set(paths)), f"{name}: duplicate Path Target (mount point) in {paths}"
    assert len(ports) == len(set(ports)), f"{name}: duplicate (Mode, Target) Port in {ports}"


@pytest.mark.parametrize("name", NAMES)
def test_every_credential_shaped_variable_ships_blank_and_masked(name):
    # Secrets are blank by design — the README says so — and masked so the Edit page renders
    # a password box. Neither is enforced by anything but this.
    root = template(name)
    for cfg in configs(root):
        target = var_name(cfg)
        if not secret_bearing(cfg) or not is_credential_name(target):
            continue
        default, text = value_of(cfg)
        assert default == "", f"{name}: {target} ships a default value"
        assert text == "", f"{name}: {target} ships a value as element text"
        assert cfg.get("Mask") == "true", f"{name}: {target} is not masked"
    for env_name, env_value in environment_pairs(root):
        if is_credential_name(env_name):
            assert not env_value, f"{name}: <Environment> ships a value for {env_name}"


def test_the_classifiers_themselves_bite_on_synthetic_values():
    # Every rule above is asserted only in the CLEAN direction against the shipped templates,
    # so a classifier gutted to never match — PINNED_TAG widened to `.*`, an emptied
    # PLACEHOLDER_CREDENTIALS — would leave this whole file green while guarding nothing.
    # This is the negative direction: synthetic bad values each classifier MUST catch, and
    # good ones it must not, so gutting one fails here on the same run.
    for bad in ("latest", "0.1", "master", "7-alpine", "16", "stable", "nightly", "v1", "g"):
        assert not PINNED_TAG.match(bad), f"PINNED_TAG accepts {bad!r}"
    for good in ("1.2.3", "v1.23.16", "0.1.38", "2.336.0-ubuntu-noble", "sha-abc1234",
                 "a1b2c3d", "1.0.0+build.7"):
        assert PINNED_TAG.match(good), f"PINNED_TAG rejects {good!r}"
    for moving in ("0.0.0-nightly", "2.336.0-SNAPSHOT", "1.2.3-canary", "3.0.0-dev.1", "1.2.3_dev"):
        assert channel_word_in(moving), f"channel word missed in {moving!r}"
    for fixed in ("2.337.0-ubuntu-devel", "1.2.3-mainline", "1.2.3-rc.1", "0.1.38"):
        assert not channel_word_in(fixed), f"channel word false-fires on {fixed!r}"
    assert TWO_COMPONENT_TAG.match("16.14") and TWO_COMPONENT_TAG.match("16.14-alpine")
    assert not TWO_COMPONENT_TAG.match("16")
    assert {"change-me", "changeme", "password"} <= PLACEHOLDER_CREDENTIALS
    for spelling in ("DB_PASSWORD", "db_password", "Smtp__Password", "X_API_KEY", "X_APIKEY",
                     "X_KEYS", "X_SECRET", "X_SALT", "X_TOKEN", "X_PASSWD", "X_PASS",
                     "X_PASSPHRASE", "X_CREDENTIALS", "SECRET_KEY_BASE", "X_PW", "X_PWD",
                     "PASSWORD", "TS_AUTHKEY", "GITHUB_PAT", "SSH_PRIVKEY", "com.example.password"):
        assert is_credential_name(spelling), f"CREDENTIAL_SHAPE misses {spelling}"
    for benign in ("LOG_LEVEL", "DB_HOST", "TOKEN_URL", "TOKEN_STORE_PATH", "LLM_MAX_TOKENS",
                   "ENABLE_AUTH", "B2_KEY_ID", "REAUTH_MAX_CONSENT_AGE_HOURS", "SEL_PASS",
                   "sort_key", "JWT_PUBLIC_KEY", "AUTHORIZED_KEYS"):
        assert not is_credential_name(benign), f"CREDENTIAL_SHAPE fires on {benign}"
    assert "DATABASE_URL" in URL_VARIABLES_THAT_CARRY_A_PASSWORD
    for bad_url in ("redis://:hunter2@host.example:6380/0", "postgresql://u:hunter2@host.example/db"):
        assert URL_USERINFO_PASSWORD.search(bad_url), f"URL_USERINFO_PASSWORD misses {bad_url!r}"
    for fine_url in ("redis://host.example:6380/0", "https://user@host.example/path"):
        assert not URL_USERINFO_PASSWORD.search(fine_url), f"URL_USERINFO_PASSWORD false-fires on {fine_url!r}"
    assert WEBUI_PORT.findall("http://[IP]:[PORT:8000]/v1/health") == ["8000"]
    assert not ENV_NAME.match("bad-name") and ENV_NAME.match("GOOD_NAME_1")


def test_the_credential_shape_rule_actually_matches_the_fleets_secret_fields():
    # The rule above is only as good as its ability to see the fields it is meant to cover:
    # a pattern edit that stopped matching `_PASSWORD` would leave every DB password
    # unguarded while the test above kept passing by finding nothing. Every template that
    # carries a secret must contribute at least one match, and the known spellings must hit.
    seen = set()
    for name in NAMES:
        for cfg in configs(template(name)):
            if secret_bearing(cfg) and is_credential_name(var_name(cfg)):
                seen.add(var_name(cfg))
    for spelling in ("DB_PASSWORD", "POSTGRES_PASSWORD", "TAPE_CLIENT_SECRET",
                     "SCHWAB_PASS", "TOKEN_ENCRYPTION_KEY", "TAPE_API_KEY", "ADMIN_ENROLMENT_SECRET"):
        assert spelling in seen, f"the credential-shape rule no longer matches {spelling}"


@pytest.mark.parametrize("name", NAMES)
def test_environment_mirror_agrees_with_config_for_every_shared_name(name):
    # A template exported from a configured container can carry BOTH a <Config> (what the Edit
    # page shows and lets the operator change) and an <Environment><Variable> mirror (what
    # Unraid actually launches with) for the same name. A mirror disagreeing on a shared name —
    # `LOG_LEVEL=debug` in <Environment> beside a Config default of "info" — passed unnoticed.
    # This checks it for every name that appears in both, repo-wide.
    root = template(name)
    config_values = {var_name(c): value_of(c)[0]
                      for c in configs(root) if is_variable(c) and var_name(c)}
    for env_name, env_value in environment_pairs(root):
        if env_name in config_values:
            assert env_value == config_values[env_name], (
                f"{name}: <Environment> {env_name}={env_value!r} disagrees with Config "
                f"Default={config_values[env_name]!r}"
            )


@pytest.mark.parametrize("name", NAMES)
def test_no_template_ships_a_placeholder_credential_as_a_value(name):
    root = template(name)
    candidates = [
        (var_name(c), v)
        for c in configs(root)
        if secret_bearing(c) and is_credential_name(var_name(c))
        for v in value_of(c)
    ] + [(n, v) for n, v in environment_pairs(root) if is_credential_name(n)]
    for target, value in candidates:
        assert value.lower() not in PLACEHOLDER_CREDENTIALS, (
            f"{name}: {target} ships the placeholder {value!r} as a working value"
        )


@pytest.mark.parametrize("name", NAMES)
def test_url_variables_that_can_carry_a_password_are_masked(name):
    for cfg in configs(template(name)):
        if is_variable(cfg) and var_name(cfg) in URL_VARIABLES_THAT_CARRY_A_PASSWORD:
            assert cfg.get("Mask") == "true", (
                f"{name}: {var_name(cfg)} can carry a password inside the URL and is not masked"
            )


@pytest.mark.parametrize("name", NAMES)
def test_no_value_ships_a_working_password_inside_a_url(name):
    # `test_url_variables_that_can_carry_a_password_are_masked` only checks the NAME-driven
    # allowlist (DATABASE_URL) and only checks Mask — a value shipping a real userinfo password
    # under any OTHER name (REDIS_URL, a custom *_DSN) passed that rule untouched. This checks
    # the VALUE'S SHAPE, repo-wide, regardless of the field's name or Mask flag.
    root = template(name)
    for cfg in configs(root):
        if not is_variable(cfg):
            continue
        for value in value_of(cfg):
            assert not URL_USERINFO_PASSWORD.search(value), (
                f"{name}: {var_name(cfg)!r} ships a URL with a userinfo password: {value!r}"
            )
    for env_name, env_value in environment_pairs(root):
        assert not URL_USERINFO_PASSWORD.search(env_value), (
            f"{name}: <Environment> {env_name!r} ships a URL with a userinfo password: {env_value!r}"
        )


@pytest.mark.parametrize("name", NAMES)
def test_the_image_reference_is_pinned_or_a_declared_fleet_channel(name):
    repository = (template(name).findtext("Repository") or "").strip()
    assert repository, f"{name}: no Repository"
    if (name, repository) in FLEET_PINNED_BY_DESIGN:
        assert PINNED_TAG.match(repository.rsplit(":", 1)[-1]), (
            f"{name}: {repository!r} is declared pinned by design but its tag is not a release"
        )
        return
    if repository.startswith(FLEET_IMAGE_PREFIX):
        # The fleet's own release channel, by design — see FLEET_CHANNEL_TAGS. Checked FIRST,
        # before the digest arm: a fleet image frozen on a digest is exactly the defect.
        assert "@sha256:" not in repository, (
            f"{name}: {repository!r} — a fleet image pinned by digest never takes a release"
        )
        last = repository.rsplit("/", 1)[-1]
        tag = last.rsplit(":", 1)[-1] if ":" in last else ""
        assert tag in FLEET_CHANNEL_TAGS, (
            f"{name}: {repository!r} — a fleet image ships one of {sorted(FLEET_CHANNEL_TAGS)}, "
            f"not {tag!r}; a pinned tag here would freeze the deployment on one release"
        )
        return
    if "@sha256:" in repository:
        return  # a digest reference cannot be re-pointed
    last = repository.rsplit("/", 1)[-1]
    assert ":" in last, f"{name}: {repository!r} has no tag at all, so it means :latest"
    tag = last.rsplit(":", 1)[-1]
    if (name, repository) in ROLLING_TAG_EXCEPTIONS:
        return  # returned, not skipped: a skip prints no reason in this repo's CI invocation
    image = repository.rsplit(":", 1)[0].rsplit("/", 1)[-1]
    pinned = PINNED_TAG.match(tag) or (
        image in TWO_COMPONENT_RELEASE_IMAGES and TWO_COMPONENT_TAG.match(tag))
    assert pinned, (
        f"{name}: {repository!r} uses {tag!r}, which is not a pinned shape — a third-party "
        f"reference is a (v-prefixed) semver tag, a sha-<commit> or bare-sha tag, or an "
        f"@sha256: digest, or it is listed in ROLLING_TAG_EXCEPTIONS with the reason"
    )
    word = channel_word_in(tag)
    assert word is None, f"{name}: {tag!r} carries the channel word {word!r}, so it moves"


@pytest.mark.parametrize("name", NAMES)
def test_a_publisher_with_a_release_rule_is_pulled_by_a_tag_it_publishes(name):
    repository = (template(name).findtext("Repository") or "").strip()
    ref = repository.partition("@")[0]
    image, _, tag = ref.rpartition(":") if ":" in ref.rsplit("/", 1)[-1] else (ref, "", "latest")
    rule = PUBLISHED_TAG_RULE.get(image)
    if rule is None:
        return
    assert rule.match(tag), (
        f"{name}: {repository!r} names {tag!r}, which the publisher does not release "
        f"(its tags match {rule.pattern})"
    )


@pytest.mark.parametrize("tag, published", [
    ("v0.9.2", True), ("latest", False), ("v0.9", False), ("0.9.2", False), ("v0.9.2-rc.1", False),
])
def test_the_publisher_tag_rule_names_only_the_releases_it_publishes(tag, published):
    assert bool(PUBLISHED_TAG_RULE["ghcr.io/sdr-ventures/kb-service"].match(tag)) is published


def test_the_rolling_tag_exceptions_are_all_live():
    # An exception that no longer matches a template is a stale decision, and the next
    # person to hit the rule will add a second entry rather than notice this one.
    live = {(n, (template(n).findtext("Repository") or "").strip()) for n in NAMES}
    stale = (ROLLING_TAG_EXCEPTIONS | FLEET_PINNED_BY_DESIGN) - live
    assert not stale, f"a tag exception names references no template carries: {stale}"
    assert PRIVILEGED_BY_DESIGN <= set(NAMES), "PRIVILEGED_BY_DESIGN names a missing template"
    assert POSTARGS_BY_DESIGN <= set(NAMES), "POSTARGS_BY_DESIGN names a missing template"



def github_owner(url):
    parts = url.split("/")
    return parts[3] if url.startswith("https://github.com/") and len(parts) > 4 else None


def fleet_owner_problems(name, root):
    """Why a fleet template does not name FLEET_OWNER in Repository, Registry or Project.
    A third-party image (outside FLEET_IMAGE_PREFIX) is out of scope here and returns []."""
    repository = (root.findtext("Repository") or "").strip()
    if not repository.startswith(FLEET_IMAGE_PREFIX):
        return []
    problems = []
    image_owner = repository.split("/")[1]
    if image_owner != FLEET_OWNER:
        problems.append(f"{name}: Repository {repository!r} is published under "
                        f"{image_owner!r}, not {FLEET_OWNER!r}")
    for field in ("Registry", "Project"):
        url = (root.findtext(field) or "").strip()
        if not url:
            continue  # optional in Unraid: an absent link names no owner, so it cannot drift
        owner = github_owner(url)
        if owner != FLEET_OWNER:
            problems.append(f"{name}: <{field}> {url!r} names owner {owner!r}, "
                            f"not {FLEET_OWNER!r}")
    return problems


def test_the_fleet_owner_is_one_of_the_fleet_image_prefixes():
    assert f"ghcr.io/{FLEET_OWNER}/" in FLEET_IMAGE_PREFIX


@pytest.mark.parametrize("name", NAMES)
def test_a_fleet_template_names_the_fleet_owner_in_repository_registry_and_project(name):
    assert fleet_owner_problems(name, template(name)) == []


SHELL_VARIABLE_REFERENCE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")


def shell_variables_in(text):
    return {a or b for a, b in SHELL_VARIABLE_REFERENCE.findall(text)}


@pytest.mark.parametrize("name", sorted(POSTARGS_BY_DESIGN & set(NAMES)))
def test_a_shell_reference_in_postargs_names_a_variable_the_template_declares(name):
    # A secret reaches the container's command line as "$NAME", expanded inside the container.
    # A misspelt NAME expands to nothing and silently ships the command without its secret.
    declared = {var_name(c) for c in configs(template(name)) if is_variable(c)}
    undeclared = shell_variables_in(template(name).findtext("PostArgs") or "") - declared
    assert not undeclared, f"{name}: PostArgs expands {sorted(undeclared)}, which no Variable sets"


def test_the_postargs_reference_check_bites_on_a_misspelt_variable():
    assert shell_variables_in('sh -c \'exec x --pw "$REDIS_PASWORD" ${OTHER}\'') == {"REDIS_PASWORD", "OTHER"}


@pytest.mark.parametrize("name", NAMES)
def test_the_privilege_posture_is_minimal(name):
    root = template(name)
    privileged = (root.findtext("Privileged") or "").strip()
    if name in PRIVILEGED_BY_DESIGN:
        assert privileged == "true", f"{name}: listed as privileged by design but is not"
    else:
        assert privileged == "false", f"{name}: Privileged={privileged!r}"
    assert not (root.findtext("ExtraParams") or "").strip(), (
        f"{name}: ExtraParams is non-empty — anything there is invisible on the Edit page's "
        f"normal fields and bypasses every rule in this file"
    )
    if name not in POSTARGS_BY_DESIGN:
        assert not (root.findtext("PostArgs") or "").strip(), (
            f"{name}: PostArgs is non-empty and can override any variable asserted here"
        )
    network = (root.findtext("Network") or "").strip()
    wanted = NETWORK_BY_DESIGN[name][0] if name in NETWORK_BY_DESIGN else "bridge"
    assert network == wanted, (
        f"{name}: Network is {network!r} — the fleet policy is {wanted!r} (a NETWORK_BY_DESIGN "
        f"entry names another mode); an operator picks br0 and an address in the UI"
    )
    for cfg in configs(root):
        kind = (cfg.get("Type") or "").strip().lower()
        label = cfg.get("Name")
        target = cfg.get("Target") or ""
        assert kind != "device" or (name, target) in DEVICE_BY_DESIGN, (
            f"{name}: passes a host device through ({target}); a device needs a DEVICE_BY_DESIGN entry"
        )
        if kind != "path":
            continue
        # Target/Default only: Default is always "" by the blank-host-path rule enforced two
        # lines below, so a substring check against those two alone can never fire — the whole
        # class of case the rule exists for is unreachable. Description is where an author
        # documents WHAT a path is for even while the value itself stays blank, so it is the
        # one place this can actually catch a docker-socket mount before it ships.
        both = f"{cfg.get('Target') or ''} {cfg.get('Default') or ''} {cfg.get('Description') or ''}".lower()
        if name not in DOCKER_SOCKET_BY_DESIGN:
            assert "docker.sock" not in both, f"{name}: {label!r} mounts the docker socket"
        elif "docker.sock" in both:
            assert cfg.get("Mode") == "ro", f"{name}: {label!r} mounts the docker socket read-write"
        # The HOST side decides what the container can reach, and a host path is
        # operator-specific by definition: it ships BLANK and is filled in on import. (The
        # leak guard refuses the real share roots; this refuses any value at all.)
        # The value is not echoed: this repo is public and a failing run prints its log.
        default, text = value_of(cfg)
        fixed = HOST_PATH_BY_DESIGN[(name, target)][0] if (name, target) in HOST_PATH_BY_DESIGN else ""
        assert default == fixed and text == fixed, (
            f"{name}: {label!r} ships a host path — host paths are set at creation "
            f"(a HOST_PATH_BY_DESIGN entry names the one value it may ship)"
        )


def posture_exception_problems(host_path, device, network):
    """What is wrong with the three exception lists: a name that is not a template, a Target
    that the template does not declare, or a blank reason. Takes the lists as arguments so a
    synthetic entry can be checked."""
    problems = []
    for label, entries in (("HOST_PATH_BY_DESIGN", host_path), ("DEVICE_BY_DESIGN", device)):
        for (name, target), value in entries.items():
            reason = value[1] if label == "HOST_PATH_BY_DESIGN" else value
            if name not in NAMES:
                problems.append(f"{label}: {name!r} is not a template")
            elif target not in {c.get("Target") for c in configs(template(name))}:
                problems.append(f"{label}: {name} declares no Config with Target {target!r}")
            if not str(reason).strip():
                problems.append(f"{label}: {name} {target} has no reason")
    for name, (_mode, reason) in network.items():
        if name not in NAMES:
            problems.append(f"NETWORK_BY_DESIGN: {name!r} is not a template")
        if not str(reason).strip():
            problems.append(f"NETWORK_BY_DESIGN: {name} has no reason")
    return problems


def test_a_listed_network_exception_is_honoured_for_its_template_only(monkeypatch):
    # The template declares br0 and the list names it: the posture test passes for that template.
    # The same declaration on any unlisted template still fails.
    root = copy.deepcopy(template("tape"))   # never mutate the cached tree
    root.find("Network").text = "br0"
    monkeypatch.setitem(_CACHE, "tape", root)
    monkeypatch.setitem(NETWORK_BY_DESIGN, "tape", ("br0", "synthetic test entry"))
    test_the_privilege_posture_is_minimal("tape")
    monkeypatch.setitem(NETWORK_BY_DESIGN, "tape", ("bridge", "synthetic test entry"))
    with pytest.raises(AssertionError, match="Network is 'br0'"):
        test_the_privilege_posture_is_minimal("tape")


def _tape_with_a_localtime_path_and_a_device(monkeypatch):
    root = copy.deepcopy(template("tape"))   # never mutate the cached tree
    base = {"Display": "advanced", "Required": "false", "Mask": "false", "Description": "x"}
    path = ET.SubElement(root, "Config", {**base, "Name": "tz", "Target": "/etc/localtime",
                                          "Default": "/etc/localtime", "Mode": "ro", "Type": "Path"})
    path.text = "/etc/localtime"
    ET.SubElement(root, "Config", {**base, "Name": "gpu", "Target": "/dev/dri", "Default": "",
                                   "Mode": "", "Type": "Device"})
    monkeypatch.setitem(_CACHE, "tape", root)


def test_a_listed_host_path_and_device_are_honoured_for_their_template(monkeypatch):
    _tape_with_a_localtime_path_and_a_device(monkeypatch)
    monkeypatch.setitem(HOST_PATH_BY_DESIGN, ("tape", "/etc/localtime"), ("/etc/localtime", "synthetic"))
    monkeypatch.setitem(DEVICE_BY_DESIGN, ("tape", "/dev/dri"), "synthetic test entry")
    test_the_privilege_posture_is_minimal("tape")


def test_an_unlisted_host_path_or_device_is_refused(monkeypatch):
    _tape_with_a_localtime_path_and_a_device(monkeypatch)
    with pytest.raises(AssertionError, match="ships a host path"):
        test_the_privilege_posture_is_minimal("tape")
    monkeypatch.setitem(HOST_PATH_BY_DESIGN, ("tape", "/etc/localtime"), ("/etc/localtime", "synthetic"))
    with pytest.raises(AssertionError, match="passes a host device through"):
        test_the_privilege_posture_is_minimal("tape")


def test_every_posture_exception_states_a_reason():
    assert posture_exception_problems(HOST_PATH_BY_DESIGN, DEVICE_BY_DESIGN, NETWORK_BY_DESIGN) == []


def test_a_posture_exception_without_a_reason_is_refused():
    problems = posture_exception_problems({}, {}, {"tape": ("bridge", "  ")})
    assert problems == ["NETWORK_BY_DESIGN: tape has no reason"]


def test_a_host_path_or_device_exception_without_a_reason_is_refused():
    target = next(c.get("Target") for c in configs(template("tape")) if c.get("Type") == "Path")
    assert posture_exception_problems({("tape", target): ("", " ")}, {}, {}) == [
        f"HOST_PATH_BY_DESIGN: tape {target} has no reason"]
    assert posture_exception_problems({}, {("tape", target): ""}, {}) == [
        f"DEVICE_BY_DESIGN: tape {target} has no reason"]


def test_a_posture_exception_naming_no_template_is_refused():
    problems = posture_exception_problems({}, {}, {"no-such-template": ("bridge", "a reason")})
    assert problems == ["NETWORK_BY_DESIGN: 'no-such-template' is not a template"]


@pytest.mark.parametrize("name", NAMES)
def test_the_template_url_names_this_file_and_the_icon_exists(name):
    root = template(name)
    template_url = (root.findtext("TemplateURL") or "").strip()
    icon_url = (root.findtext("Icon") or "").strip()
    raw_prefix = RAW_PREFIX
    assert template_url == f"{raw_prefix}templates/{name}.xml", (
        f"{name}: TemplateURL is {template_url!r} — sync-templates.py maps an installed "
        f"container back to its template with it, and Unraid fetches it from main"
    )
    assert icon_url.startswith(f"{raw_prefix}icons/") and icon_url.endswith(".png"), (
        f"{name}: Icon is {icon_url!r}"
    )
    assert (ICONS / icon_basename(root)).is_file(), f"{name}: icons/{icon_basename(root)} missing"


@pytest.mark.parametrize("name", NAMES)
def test_the_icon_is_256px_and_can_carry_transparency(name):
    # The README states the rule. The PNG header is read directly rather than through
    # Pillow, which CI does not install. STATED LIMIT: this proves the image CAN carry
    # transparency, not that any pixel is transparent. Palette PNGs (colour type 3) pass
    # with a tRNS chunk, because that is what an optimiser produces from a transparent icon.
    data = (ICONS / icon_basename(template(name))).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{name}: icon is not a PNG"
    assert data[12:16] == b"IHDR"
    width = int.from_bytes(data[16:20], "big")
    height = int.from_bytes(data[20:24], "big")
    colour_type = data[25]
    assert (width, height) == (256, 256), f"{name}: icon is {width}x{height}, not 256x256"
    if colour_type in (4, 6):
        return  # an alpha channel, the ordinary case
    assert colour_type in (0, 2, 3), f"{name}: unknown PNG colour type {colour_type}"
    offset, kinds = 8, []
    while offset + 8 <= len(data):
        length = int.from_bytes(data[offset:offset + 4], "big")
        kinds.append(data[offset + 4:offset + 8])
        offset += 12 + length
    assert b"tRNS" in kinds, f"{name}: colour type {colour_type} with no tRNS chunk"


def _readme_rows():
    """The rows of the README's icon/template TABLE — the one whose header is
    `| Container | Icon | Template |` — and nothing else. A pipe-shaped line inside a comment
    or a fenced block is not a row; an indented table still is."""
    lines = README.read_text(encoding="utf-8").splitlines()
    rows, in_table, in_comment, in_fence = [], False, False, False
    for raw in lines:
        line = raw.strip()
        # Text inside an HTML comment or a code fence does not RENDER as a table, so it is
        # not one — including a header line, which is how a whole table hidden in a comment
        # once counted. Either state also ends a table that was open.
        if line.startswith(("```", "~~~")):
            in_fence, in_table = not in_fence, False
            continue
        if in_fence:
            continue
        if in_comment:
            in_comment = "-->" not in line
            continue
        if line.startswith("<!--"):
            in_comment, in_table = "-->" not in line, False
            continue
        if not in_table:
            if line.startswith("|") and "Container" in line and "Template" in line:
                in_table = True
            continue
        if not line.startswith("|"):
            break
        if set(line) <= set("|-: "):
            continue  # the separator row
        rows.append(line)
    assert rows, "the README's `| Container | Icon | Template |` table was not found"
    return rows


@pytest.mark.parametrize("name", NAMES)
def test_the_readme_table_has_a_row_naming_the_template_and_its_icon(name):
    # The README makes this a rule about itself and records that it was broken once. A table
    # ROW, not a substring anywhere in the file — a passing mention in prose is not a row.
    rows = [r for r in _readme_rows() if f"templates/{name}.xml" in r]
    assert rows, f"README has no table row for templates/{name}.xml"
    icon = icon_basename(template(name))
    assert any(f"icons/{icon}" in r for r in rows), f"no README row for {name} names icons/{icon}"


def test_every_icon_file_is_named_by_a_template_and_listed_in_the_readme():
    # The inverse: an icon nothing references is an orphan the README rule also forbids.
    # A dotfile (`.gitkeep`, the usual way to make git track an otherwise-empty directory) is
    # not a candidate icon at all — it has no `icons/<name>.png` shape for any template to
    # name, so it is not "a stray file", it is repo plumbing this rule was never meant to see.
    named = {icon_basename(template(n)) for n in NAMES}
    rows = "\n".join(_readme_rows())
    for icon in sorted(p.name for p in ICONS.iterdir() if p.is_file() and not p.name.startswith(".")):
        assert icon in named, f"icons/{icon} is referenced by no template"
        assert f"icons/{icon}" in rows, f"icons/{icon} has no README row"


# Every KW container, by name: the kw-* family, which includes kw-ops-proxy (kw-ops' socket proxy).
KW_CONTAINERS = [n for n in NAMES if n.startswith("kw-")]


def test_no_two_kw_containers_share_an_icon_file():
    # A KW container shows its own icon. Two KW templates pointing at one file (kw-vault shipped
    # kb-extractor's bytes) is the defect; a shared file is allowed only for the same image, and
    # no two KW containers are one image.
    assert len(KW_CONTAINERS) >= 2, f"no KW templates found in {NAMES!r}"
    by_digest = {}
    for name in KW_CONTAINERS:
        data = (ICONS / icon_basename(template(name))).read_bytes()
        by_digest.setdefault(hashlib.sha256(data).hexdigest(), []).append(name)
    shared = [names for names in by_digest.values() if len(names) > 1]
    assert not shared, f"KW containers share an icon file: {shared}"


def test_icons_planned_holds_only_containers_that_do_not_exist_yet():
    # icons/planned/ is for icons drawn ahead of a template. Once a template lands, its icon
    # moves to icons/ (kw-ops and kw-fincast did); a planned icon whose container exists is stale.
    planned = sorted(p.stem for p in (ICONS / "planned").glob("*.png"))
    built = [n for n in planned if n in NAMES]
    assert not built, f"icons/planned/ holds icons for containers that already have templates: {built}"


@pytest.mark.parametrize("name", NAMES)
def test_a_webui_that_names_a_port_names_one_this_template_declares(name):
    # `[PORT:8000]` is substituted with the HOST port mapped for CONTAINER port 8000. Naming a
    # port no Config declares renders a WebUI link that opens nothing.
    root = template(name)
    webui = (root.findtext("WebUI") or "").strip()
    if not webui:
        return
    declared = {(c.get("Target") or "").strip() for c in configs(root)
                if (c.get("Type") or "").strip().lower() == "port"}
    ports = WEBUI_PORT.findall(webui)
    assert ports, f"{name}: WebUI {webui!r} names no [PORT:n]"
    for port in ports:
        assert port in declared, f"{name}: WebUI names port {port}, which no Config declares"


# ---------------------------------------------------------------------------------------------
# Mutation proofs for unraid-templates#63 (items 1, 2, 4, 6, 7) — each builds the exact shape
# the fixed rule now must catch (or must NOT catch) and exercises the same mechanism the
# parametrized tests above use against the real templates, without touching templates/ itself.
# ---------------------------------------------------------------------------------------------

def test_mutation_duplicate_path_and_port_targets_are_now_caught():
    """#63 item 1: two Configs sharing a Path Target, or sharing a Port (Mode, Target), used to
    pass — only Name and Variable Target were checked for collisions."""
    xml = """<Container><Name>x</Name>
      <Config Name="A" Target="/data" Default="" Mode="rw" Description="d" Type="Path"
              Display="always" Required="true" Mask="false"></Config>
      <Config Name="B" Target="/data" Default="" Mode="ro" Description="d" Type="Path"
              Display="always" Required="true" Mask="false"></Config>
      <Config Name="C" Target="8080" Default="8080" Mode="tcp" Description="d" Type="Port"
              Display="always" Required="true" Mask="false">8080</Config>
      <Config Name="D" Target="8080" Default="8080" Mode="tcp" Description="d" Type="Port"
              Display="always" Required="true" Mask="false">8080</Config>
    </Container>"""
    cfgs = configs(ET.fromstring(xml))
    paths = [var_name(c) for c in cfgs if (c.get("Type") or "").strip().lower() == "path"]
    ports = [((c.get("Mode") or "").strip(), var_name(c))
             for c in cfgs if (c.get("Type") or "").strip().lower() == "port"]
    assert len(paths) != len(set(paths)), "duplicate Path Target should now collide"
    assert len(ports) != len(set(ports)), "duplicate (Mode, Target) Port should now collide"
    # A tcp+udp pair on the SAME port number is legitimate and must NOT collide.
    tcp_udp = [("tcp", "8080"), ("udp", "8080")]
    assert len(tcp_udp) == len(set(tcp_udp)), "a tcp+udp pair on one port must stay legal"


def test_mutation_environment_config_mismatch_is_now_caught():
    """#63 item 4: an <Environment> mirror disagreeing with its Config for a name outside the
    three tl;dw-specific ones used to pass unnoticed, repo-wide."""
    xml = """<Container><Name>x</Name>
      <Config Name="LOG_LEVEL" Target="LOG_LEVEL" Default="info" Mode="" Description="d"
              Type="Variable" Display="always" Required="false" Mask="false">info</Config>
      <Environment>
        <Variable><Name>LOG_LEVEL</Name><Value>debug</Value></Variable>
      </Environment>
    </Container>"""
    root = ET.fromstring(xml)
    config_values = {var_name(c): value_of(c)[0]
                      for c in configs(root) if is_variable(c) and var_name(c)}
    mismatches = [(n, v) for n, v in environment_pairs(root)
                  if n in config_values and config_values[n] != v]
    assert mismatches == [("LOG_LEVEL", "debug")], "the repo-wide mirror check must catch this"


def test_mutation_docker_sock_named_only_in_description_is_now_caught():
    """#63 item 6: a Path whose Target/Default say nothing but whose Description documents a
    docker.sock mount used to pass, because only Target/Default were substring-checked."""
    xml = """<Container><Name>x</Name>
      <Config Name="Host Run" Target="/host_run" Default="" Mode="rw"
              Description="mount docker.sock here" Type="Path"
              Display="always" Required="true" Mask="false"></Config>
    </Container>"""
    cfg = configs(ET.fromstring(xml))[0]
    both = f"{cfg.get('Target') or ''} {cfg.get('Default') or ''} {cfg.get('Description') or ''}".lower()
    assert "docker.sock" in both, "Description must now be part of the docker.sock check"


def test_mutation_a_required_config_hidden_behind_advanced_is_now_caught():
    """UT-BACKUP-AUDIT: a Required=true Config left at Display=advanced (or any non-'always'
    value) used to pass silently — nothing checked Required and Display together."""
    xml = """<Container><Name>x</Name>
      <Config Name="Backups" Target="/backups" Default="" Mode="rw" Description="d" Type="Path"
              Display="advanced" Required="true" Mask="false"></Config>
      <Config Name="Data" Target="/data" Default="" Mode="rw" Description="d" Type="Path"
              Display="always" Required="true" Mask="false"></Config>
    </Container>"""
    cfgs = configs(ET.fromstring(xml))
    violations = [cfg.get("Name") for cfg in cfgs
                  if (cfg.get("Required") or "").strip() == "true"
                  and (cfg.get("Display") or "").strip() != "always"]
    assert violations == ["Backups"], "a required-but-hidden Config must be caught"


def test_mutation_jwt_public_key_and_authorized_keys_are_not_flagged_as_credentials():
    """#63 item 7: the public half of a keypair and an SSH authorized_keys list are not
    secrets — CREDENTIAL_SHAPE matches on `KEY`/`KEYS` regardless, so both need the exception."""
    assert not is_credential_name("JWT_PUBLIC_KEY")
    assert not is_credential_name("AUTHORIZED_KEYS")
    # The shape rule itself must still be wide enough to catch the real thing beside it.
    assert is_credential_name("JWT_PRIVATE_KEY")


def test_mutation_dotfiles_are_not_treated_as_stray_icon_files(tmp_path):
    """#63 item 7: a `.gitkeep` (or any dotfile) used to red the stray-icon-file rule, though it
    has no `icons/<name>.png` shape any template could ever name."""
    (tmp_path / ".gitkeep").write_text("", encoding="utf-8")
    (tmp_path / "real.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    considered = sorted(p.name for p in tmp_path.iterdir()
                         if p.is_file() and not p.name.startswith("."))
    assert considered == ["real.png"], "a dotfile must be excluded from the stray-file scan"


def test_mutation_a_fleet_image_re_pointed_at_another_owner_is_caught():
    """A fleet template whose image or its Registry names a retired owner is flagged by name."""
    xml = """<Container><Name>app</Name>
      <Repository>ghcr.io/texasdaddy/app:stable</Repository>
      <Registry>https://github.com/texasdaddy/app/pkgs/container/app</Registry>
      <Project>https://github.com/sdr-ventures/app</Project>
    </Container>"""
    problems = fleet_owner_problems("app", ET.fromstring(xml))
    assert len(problems) == 2, problems
    assert "Repository" in problems[0] and "'texasdaddy'" in problems[0]
    assert "<Registry>" in problems[1]


def test_mutation_a_fleet_project_link_on_another_owner_is_caught():
    xml = """<Container><Name>app</Name>
      <Repository>ghcr.io/sdr-ventures/app:stable</Repository>
      <Registry>https://github.com/sdr-ventures/app/pkgs/container/app</Registry>
      <Project>https://github.com/other-owner/app</Project>
    </Container>"""
    problems = fleet_owner_problems("app", ET.fromstring(xml))
    assert len(problems) == 1 and "<Project>" in problems[0], problems


def test_mutation_a_third_party_image_is_out_of_the_owner_rule():
    """A third-party image names its own owner in Registry and Project; that is not drift."""
    xml = """<Container><Name>x</Name>
      <Repository>ghcr.io/berriai/litellm:v1.110.2</Repository>
      <Registry>https://github.com/BerriAI/litellm/pkgs/container/litellm</Registry>
      <Project>https://github.com/BerriAI/litellm</Project>
    </Container>"""
    assert fleet_owner_problems("x", ET.fromstring(xml)) == []


def test_mutation_an_absent_registry_or_project_link_names_no_owner_and_passes():
    xml = """<Container><Name>app</Name>
      <Repository>ghcr.io/sdr-ventures/app:stable</Repository>
    </Container>"""
    assert fleet_owner_problems("app", ET.fromstring(xml)) == []
