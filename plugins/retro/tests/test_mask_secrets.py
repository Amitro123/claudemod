"""retro mask(): the credential shapes a transcript contains (issue #183, promise P21).

Broken invariant: "TOKEN_RE and the Bearer rule cover the credential shapes a transcript contains". The list was
written for ghp_/gho_ and a Bearer scheme only; ghu_/ghs_/ghr_, Authorization headers of any scheme and
`curl -u user:pass` passed through. Fake values are built at runtime so no literal secret sits in the repository."""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DISTILL = ROOT / "skills" / "distill" / "scripts"
sys.path.insert(0, str(DISTILL))

import trace as TR  # noqa: E402
import transcript as T  # noqa: E402

BODY = "Q7" * 15            # 30 alphanumerics
B64 = "Zm9vYmFy" * 4        # a Basic credential shape
PW = "Pw" + "Zx9" * 6       # a password
STRIPE = "sk_" + "live_" + BODY  # an API key used as the user name

# (id, text, secret that must be gone)
FORMS = [
    ("ghp", "token ghp_" + BODY + " end", BODY),
    ("gho", "token gho_" + BODY + " end", BODY),
    ("ghu", "token ghu_" + BODY + " end", BODY),
    ("ghs", "token ghs_" + BODY + " end", BODY),
    ("ghr", "token ghr_" + BODY + " end", BODY),
    ("auth-bearer", "curl -H 'Authorization: Bearer " + BODY + "' https://x", BODY),
    ("auth-basic", "Authorization: Basic " + B64, B64),
    ("auth-token", "Authorization: token " + BODY, BODY),
    ("curl-u", "curl -u alice:" + PW + " https://x", PW),
    ("auth-basic-quoted-key", 'headers={"Authorization": "Basic ' + B64 + '"}', B64),
    ("auth-token-quoted-key", "headers={'Authorization': 'token " + "ab12" * 10 + "'}", "ab12" * 10),
    # review round 2: an empty side of the colon, schemes beyond bearer/basic/token, the argument-list form
    ("curl-u-empty-user", "curl -u :" + PW + " https://x", PW),                              # Azure DevOps: PAT as password
    ("curl-u-empty-password", "curl https://api.stripe.com/v1/charges -u " + STRIPE + ": ", STRIPE),  # Stripe: key as user
    ("auth-negotiate", "Authorization: Negotiate " + B64, B64),
    ("auth-ntlm", "Authorization: NTLM " + B64, B64),
    ("argv-list", 'run(["curl", "-u", "alice:' + PW + '", "https://x"])', PW),
    ("argv-list-user-eq", "['curl', '--user=alice:" + PW + "', 'https://x']", PW),
    # 2026-11-25 inspector run (lead on transcript.py:457-459): shapes the inspector's copy of this masker (decide.py)
    # gained in #199 and retro did not. Each fails on the code before this change.
    ("bearer-lowercase", "curl -H 'bearer " + BODY + "' https://x", BODY),        # no Authorization name, scheme in lower case
    ("bearer-uppercase", "BEARER " + BODY, BODY),
    ("x-api-key-header", "curl -H 'x-api-key: " + BODY + "' https://x", BODY),    # Anthropic, many REST APIs
    ("x-api-key-json", '{"X-Api-Key": "' + BODY + '"}', BODY),                    # the header name quoted, in a dict
    ("x-api-key-equals", "X-API-KEY=" + BODY, BODY),
    ("npm-token", "//registry.npmjs.org/ token npm_" + "Q7" * 18, "Q7" * 18),
    ("stripe-live-key", "key " + STRIPE, BODY),
    ("stripe-restricted-test", "rk_" + "test_" + BODY, BODY),
    ("google-api-key", "key=AIza" + "Q7" * 17 + "Z", "Q7" * 17 + "Z"),             # 35 characters after AIza
    ("aws-session-key-id", "ASIA" + "Q7ZX" * 4, "Q7ZX" * 4),                       # temporary credentials (STS)
    # Review of #207: the form json.dumps gives (Call.brief()'s fallback) puts a letter right before the word: `\nBearer`
    # is the two characters `\` `n`. Masked before #207 (no `\b`), so a `\b` there was a regression.
    ("bearer-after-json-newline", '{"note": "line1\\nBearer ' + BODY + '"}', BODY),
    ("bearer-after-json-tab", '{"h": "x\\tBearer ' + BODY + '"}', BODY),
    ("bearer-glued-underscore", "auth_Bearer " + BODY, BODY),
    ("x-api-key-after-json-newline", '{"h": "Accept: x\\nX-Api-Key: ' + BODY + '"}', BODY),
    # 2026-12-18 probe (the brain-hud fix's sweep): inspector's contextual rules (decide.py mask_secrets), none of them in
    # retro. Each fails on the code before this change.
    ("env-assignment", "export DB_PASSWORD=" + PW + " && run", PW),                # an env name ending in a secret word
    ("env-compound-key", "SECRET_KEY='" + PW + "' python app.py", PW),
    ("url-userinfo", "psql postgres://admin:" + PW + "@db.internal/app", PW),    # a password in a connection URL
    ("password-flag", "mytool --password " + PW + " run", PW),
    ("password-flag-equals", "deploy --client-secret=" + PW, PW),
    ("json-secret-key", '{"api_key": "' + PW + '"}', PW),
    ("query-token", "curl 'https://x/api?token=" + PW + "&q=1'", PW),
    ("npmrc-authtoken", "//registry.npmjs.org/:_authToken=" + PW, PW),
    ("aws-configure-set", "aws configure set aws_secret_access_key " + PW, PW),
    ("aws-assign", "aws_secret_access_key = " + PW, PW),
    ("azure-account-key", "DefaultEndpointsProtocol=https;AccountName=a;AccountKey=" + B64 + "==;EndpointSuffix=x", B64),
    ("azure-shared-access-key", "Endpoint=sb://x/;SharedAccessKeyName=root;SharedAccessKey=" + B64, B64),
]


@pytest.mark.parametrize("text,secret", [(t, s) for _, t, s in FORMS], ids=[i for i, _, _ in FORMS])
def test_mask_hides_each_form(text, secret):
    assert secret not in T.mask(text)


def test_json_secret_inside_a_json_string_is_hidden_once_encoded():
    # `"{\"password\": \"x\"}"`: JSON text held in a JSON string, as mask() and mask_data() see it. Encoded a second
    # time (json.dumps of the digest, then mask() on the text) it is not caught, in inspector's copy either
    # (docs/open-items.d), so this row stays out of FORMS' both-formats test.
    text = '"{\\"password\\": \\"' + PW + '\\"}"'
    assert PW not in T.mask(text)
    assert PW not in json.dumps(T.mask_data({"final": text}))

def digest_dict(text: str) -> dict:
    return {"final": text, "notes": [text, {"k": text}]}


@pytest.mark.parametrize("text,secret", [(t, s) for _, t, s in FORMS], ids=[i for i, _, _ in FORMS])
def test_mask_hides_each_form_in_both_digest_formats(text, secret):
    d = digest_dict(text)
    assert secret not in T.mask(json.dumps(d))          # text path over serialized data
    assert secret not in json.dumps(T.mask_data(d))     # JSON digest path


@pytest.mark.parametrize("text,secret", [(t, s) for _, t, s in FORMS], ids=[i for i, _, _ in FORMS])
def test_trace_cli_markdown_and_json_hide_each_form(tmp_path, text, secret):
    # one file per form: the text is the last paragraph, so it is the digest's `final` and reaches the output
    f = tmp_path / "run.md"
    f.write_text("Do it.\n\n" + text + "\n", encoding="utf-8")
    md = subprocess.run([sys.executable, str(DISTILL / "trace.py"), str(f)], capture_output=True, text=True, encoding="utf-8")
    assert md.returncode == 0 and secret not in md.stdout
    js = subprocess.run([sys.executable, str(DISTILL / "trace.py"), "--json", str(f)], capture_output=True, text=True, encoding="utf-8")
    assert js.returncode == 0
    json.loads(js.stdout)
    assert secret not in js.stdout


@pytest.mark.parametrize("text", [
    "sudo -u bob ls",
    "git push -u origin main",
    "Authorization is required",
    "ghx_abc",
    "the gh command and ghost words",
    # controls for the contextual rules (2026-12-18): a name that isn't a secret, a flag with no value, a count
    "PRIMARY_KEY=id SORT_KEY=createdAt",
    "claude --max-tokens 100 --password-stdin",
    "SharedAccessKeyName=RootManageSharedAccessKey;Endpoint=sb://x/",
    "see https://example.com/docs?page=2",
    '{"tokens": 12, "passwordless": true}',
], ids=["sudo-u", "git-push-u", "authorization-prose", "ghx-prefix", "gh-in-prose",
        "non-secret-key-names", "flags-without-value", "azure-key-name", "plain-query", "json-non-secret-keys"])
def test_plain_text_is_unchanged(text):
    assert T.mask(text) == text


# Each case names why it was chosen. This covers the named shapes only, not every variant.
BOUNDARY = [
    ("short-token-stays", "ghs_" + "ab" * 5, "ghs_" + "ab" * 5, None),                  # under 20 chars: not a token shape
    ("user-equals-form", "curl --user=alice:" + PW + " https://x", None, PW),            # --user=value, no space
    ("quoted-password-with-space", 'curl -u "alice:pa ss' + PW + '" https://x', None, "ss" + PW),  # space inside quotes
    ("lowercase-header", "authorization: bearer " + BODY, None, BODY),                   # case-insensitive
    ("header-no-scheme", "Authorization: " + BODY, None, BODY),                          # raw value after the colon
    ("token-in-url", "git clone https://x:ghs_" + BODY + "@github.com/o/r", None, BODY),  # embedded in a URL
    ("powershell-header", 'Invoke-WebRequest -H "Authorization: Bearer ' + BODY + '" https://x', None, BODY),
    ("curl-u-cut-inside-quote", 'curl -H x -u "alice:' + PW[:6], None, PW[:6]),             # Call.brief() cuts at 160 chars
    ("curl-u-single-quote-cut", "curl -u 'alice:" + PW[:6], None, PW[:6]),                  # same cut, single quote
    ("curl-u-quote-in-password", 'curl -u alice:pa"' + PW + " https://x", None, PW),        # quote char inside password
    ("curl-u-attached", "curl -ualice:" + PW + " https://x", None, PW),                     # short form without a space
    ("header-split-lines", "Authorization:\nnext line", "next line", None),                 # match stays on one line
    # review round 2
    ("curl-u-empty-both", "curl -u : https://x", None, None),                               # a bare colon: nothing to hide, must not crash
    ("curl-u-docker-uid-gid", "docker run -u 1000:1000 img", "img", "1000:1000"),            # MASKED on purpose: uid:gid is the shape of user:pass; over-masking is the safe side
    ("curl-u-no-colon-stays", "curl -u alice https://x", "curl -u alice https://x", None),   # no colon: curl prompts for the password, nothing to hide
    ("json-in-markdown-closing-quote", '{"cmd": "curl -u alice:' + PW + '", "y": 1}', '[token]", "y": 1}', PW),  # the quote that closes the string stays
    ("json-in-markdown-single-quote", "{'cmd': 'curl -u alice:" + PW + "', 'y': 1}", "[token]', 'y': 1}", PW),
    ("curl-u-in-parens", "(curl -u alice:" + PW + ")", None, PW),                            # a credential before a close paren is still hidden
    ("auth-any-scheme-unquoted", "Authorization: Digest " + B64 + " https://x", None, B64),  # an unknown scheme word is consumed with its value
    ("auth-scheme-word-only-line", "Authorization: Bearer\nnext", "next", None),            # scheme with no value: stays on its line
    # 2026-11-25 parity with the inspector copy: prose and short names stay readable
    ("bearer-in-prose", "the bearer of bad news", "the bearer of bad news", None),            # under 16 characters after the word
    ("npm-word-stays", "run npm_install and npm_config_cache", "run npm_install and npm_config_cache", None),  # under 30
    ("stripe-short-stays", "sk_" + "live_ab", "sk_" + "live_ab", None),                       # under 10 after the prefix
    ("x-api-key-in-prose", "send the x-api-key header", "send the x-api-key header", None),   # no `:` or `=`: no value
]


@pytest.mark.parametrize("text,keep,gone", [(t, k, g) for _, t, k, g in BOUNDARY], ids=[i for i, *_ in BOUNDARY])
def test_boundary_cases(text, keep, gone):
    out = T.mask(text)
    if keep is not None:
        assert keep in out
    if gone is not None:
        assert gone not in out


def test_unterminated_quote_masks_to_end_of_line_only():
    out = T.mask('curl -u "alice:' + PW + " https://x\nnext line")
    assert PW not in out
    assert "next line" in out   # the match never runs past its line


def test_header_inside_json_string_stays_valid_json():
    d = {"cmd": 'curl -H "Authorization: Bearer ' + BODY + '" -u "alice:' + PW + '" https://x'}
    raw = json.dumps(T.mask_data(d))
    back = json.loads(raw)
    assert BODY not in raw and PW not in raw and "https://x" in back["cmd"]
    # the masked JSON text itself (not per string) also keeps its quotes
    assert json.loads(T.mask(json.dumps({"c": "Authorization: Bearer " + BODY})))


HOST_LAYOUT = ROOT.parent / "brain-hud" / "skills" / "mistake-brain" / "scripts" / "host_layout.py"
PROBES = [
    ("ghp_" + BODY, BODY), ("gho_" + BODY, BODY), ("ghu_" + BODY, BODY), ("ghs_" + BODY, BODY), ("ghr_" + BODY, BODY),
    ("Authorization: Bearer " + BODY, BODY), ("Authorization: Basic " + B64, B64), ("Authorization: token " + BODY, BODY),
    ("curl -u alice:" + PW + " https://x", PW), ("curl --user=alice:" + PW + " https://x", PW),
    ('headers={"Authorization": "Basic ' + B64 + '"}', B64),
    # A quoted key with the token scheme: brain-hud masks it too since #194 (host_layout.py) and #195 (journal.ts).
    ("headers={'Authorization': 'token " + "ab12" * 10 + "'}", "ab12" * 10),
]


def test_retro_mask_and_brain_hud_redact_agree_on_shared_probes():
    spec = importlib.util.spec_from_file_location("host_layout_for_drift_test", HOST_LAYOUT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    for text, secret in PROBES:
        assert secret not in T.mask(text), f"retro mask leaks: {text[:30]}"
        assert secret not in mod.redact_secrets(text), f"brain-hud redact leaks: {text[:30]}"


def test_argument_list_in_json_digest_keeps_json_valid_and_hides_credential():
    # mask_data sees "-u" and the credential as two strings of one list: it pairs them (the text rules can't)
    d = {"args": ["curl", "-u", "alice:" + PW, "https://x"], "more": ["--user", ":" + PW]}
    raw = json.dumps(T.mask_data(d))
    back = json.loads(raw)
    assert PW not in raw and back["args"][0] == "curl" and back["args"][3] == "https://x" and len(back["args"]) == 4


def test_call_brief_cut_at_160_chars_still_hides_a_cut_credential():
    cmd = "curl -sS -X POST https://example.invalid/api/very/long/path " + "x" * 80 + " -u alice:" + PW
    brief = T.Call(id="1", tool="Bash", input={"command": cmd}).brief()
    assert len(brief) <= 160
    for cut in (brief, brief[:-3]):
        assert "PwZ" not in T.mask(cut)


# ---- review fixes (PR #193): escaped quotes, backslash in argv text, separators, quadratic time ----
# Broken invariant: "a curl credential is hidden whatever quotes surround it". The quoted branch of CURL_USER_RE
# expected a bare quote, but Call.brief() falls back to json.dumps(input), where the same quote is `\"`.
ESCAPED = [
    ("dq-u", 'curl -u "alice:' + PW + '" https://x'),
    ("dq-user-long", 'curl --user "svc:' + PW + '" https://x'),
    ("dq-empty-user", 'curl -u ":' + PW + '" https://x'),
    ("dq-user-equals", 'curl --user="svc:' + PW + '" https://x'),
    ("sq-u", "curl -u 'alice:" + PW + "' https://x"),
]


@pytest.mark.parametrize("cmd", [c for _, c in ESCAPED], ids=[i for i, _ in ESCAPED])
def test_escaped_quote_credential_is_hidden_everywhere(cmd):
    d = {"cmd": cmd}
    brief = T.Call(id="1", tool="Bash", input=d).brief()   # no "command" key: brief() is json.dumps(input)
    assert "\\\"" in brief or "'" in cmd                   # the form under test really has escaped quotes
    assert PW not in T.mask(brief)
    assert PW not in T.mask(json.dumps(d))
    assert PW not in json.dumps(T.mask_data(d))
    assert "https://x" in T.mask(brief)                    # the rest of the command stays
    assert json.loads(T.mask(json.dumps(d)))["cmd"].endswith("https://x")   # masked JSON text still parses



# The inspector run of 2026-12-03 (a sibling of #245): a quoted credential ended at an escaped quote of its own kind,
# so `curl -u "alice:pa\"PW"` showed the tail. Rows: the reported double-quoted form; the single-quoted mirror; the
# json.dumps form (Call.brief()'s fallback), where the command's backslash is `\\`; a backslash ending the password
# (`\\` before the closing quote) and the same dumped, which must still close the value.
ESCAPED_INSIDE = [
    ("dq-escaped-quote", 'curl -u "alice:pa\\"' + PW + '" https://x'),
    ("sq-escaped-quote", "curl -u 'alice:pa\\'" + PW + "' https://x"),
    ("dq-escaped-quote-dumped", json.dumps({"c": 'curl -u "alice:pa\\"' + PW + '" https://x'})),
    ("backslash-ends-password", 'curl -u "alice:' + PW + '\\\\" https://x'),
    ("backslash-ends-password-dumped", json.dumps({"c": 'curl -u "alice:' + PW + '\\\\" https://x'})),
]


@pytest.mark.parametrize("text", [t for _, t in ESCAPED_INSIDE], ids=[i for i, _ in ESCAPED_INSIDE])
def test_an_escaped_quote_inside_a_quoted_credential_is_part_of_it(text):
    out = T.mask(text)
    assert PW not in out and "https://x" in out, out
    if text.startswith("{"):
        json.loads(out)                                  # masked JSON text still parses

ARGV_TEXT = [
    ("backslash-password", json.dumps(["curl", "-u", "alice:p\\w" + PW]), "w" + PW),          # JSON text `p\w...`
    ("backslash-ends-password", json.dumps(["curl", "-u", "alice:" + PW + "\\"]), PW),         # `...\\"` closes the string
    ("backslash-in-user", json.dumps(["curl", "--user", "DOM\\alice:" + PW]), PW),
    ("nested-escaped-quotes", json.dumps(json.dumps(["curl", "-u", "alice:" + PW])), PW),     # `[\"curl\", \"-u\", ...]`
    # open-items 13: the value ended at the first quote of either kind, so the part after the other kind showed.
    # Rows: the reported double-quoted list; the single-quoted mirror; Python's repr, which picks double quotes for a
    # value holding `'` inside a single-quoted list; a user holding the other quote (nothing was masked); an escaped
    # quote of the same kind in JSON text, and the same inside a list dumped twice.
    ("other-quote-in-password", '["curl", "-u", "alice:pa\'' + PW + '"]', PW),
    ("other-quote-single-quoted", "['curl', '-u', 'alice:pa\"" + PW + "']", PW),
    ("python-repr-mixed-quotes", repr(["curl", "-u", "alice:pa'" + PW]), PW),
    ("other-quote-in-user", '["curl", "-u", "al\'ice:' + PW + '"]', PW),
    ("escaped-same-quote-json", json.dumps(["curl", "-u", 'alice:pa"' + PW]), PW),
    ("escaped-same-quote-nested", json.dumps(json.dumps(["curl", "-u", 'alice:pa"' + PW])), PW),
]


@pytest.mark.parametrize("text,gone", [(t, g) for _, t, g in ARGV_TEXT], ids=[i for i, *_ in ARGV_TEXT])
def test_argument_list_text_hides_credential_with_backslash(text, gone):
    assert gone not in T.mask(text)


def test_argv_text_scales_linearly_in_colons():
    import time
    times = {}
    for n in (2000, 4000, 8000):
        text = '"-u", "' + ":" * n + "\n"
        t0 = time.perf_counter()
        T.mask(text)
        times[n] = time.perf_counter() - t0
    assert times[8000] < 0.25, times       # was 0.77 s: quadratic in the number of colons


SEPARATORS = [
    # (id, text, must stay, must be gone)
    ("semicolon", "curl -u alice:" + PW + ";echo ok", ";echo ok", PW),                # a shell separator ends the value
    ("pipe", "curl -u alice:" + PW + "|grep x", "|grep x", PW),
    ("ampersand", "curl -u alice:" + PW + "&&echo ok", "&&echo ok", PW),
    ("close-paren", "(curl -u alice:" + PW + ")", ")", PW),
    # DELIBERATE: a comma is a legal password character and the usual separator of prose and JSON; the value runs
    # through it. `,more` is lost, which is the safe side (the credential is whole-hidden, never half-hidden).
    ("comma-consumed", "curl -u alice:" + PW + ",more", None, PW),
    ("comma-no-leak", "curl -u alice:ab,c" + PW, None, PW),
]


@pytest.mark.parametrize("text,keep,gone", [(t, k, g) for _, t, k, g in SEPARATORS], ids=[i for i, *_ in SEPARATORS])
def test_unquoted_credential_stops_at_shell_separators(text, keep, gone):
    out = T.mask(text)
    assert gone not in out
    if keep is not None:
        assert keep in out


def test_argv_list_pairing_over_masks_a_colon_string_on_purpose():
    # DELIBERATE (safe side): mask_data cannot tell a credential from any other colon string after a -u element.
    # Over-masking keeps the JSON valid; a tighter rule would leak `["curl", "-u", ":" + PW]`-style forms.
    out = T.mask_data(["note", "-u", "Time: 10:30", "after"])
    assert out == ["note", "-u", "[token]", "after"]
    assert T.mask_data(["curl", "-u", "alice:" + PW]) == ["curl", "-u", "[token]"]


# The contextual rules are copied from inspector (decide.py) verbatim; a fix there must reach retro too (2026-12-18).
COPIED_FROM_INSPECTOR = ["URL_USERINFO_RE", "QUERY_SECRET_RE", "AWS_SET_RE", "AWS_ASSIGN_RE", "NPM_AUTH_RE",
                         "X_API_KEY_RE", "PASSWORD_FLAG_RE", "JSON_SECRET_RE", "JSON_SECRET_ESC_RE", "AZURE_KEY_RE",
                         "ENV_SECRET_RE", "TOKEN_RE", "BEARER_RE", "PRIVATE_KEY_RE", "ADO_PAT_RE"]
INSPECTOR_DECIDE = ROOT.parent / "inspector" / "skills" / "inspect" / "scripts" / "decide.py"


@pytest.mark.skipif(not INSPECTOR_DECIDE.is_file(), reason="inspector's decide.py is not beside this plugin")
@pytest.mark.parametrize("name", COPIED_FROM_INSPECTOR)
def test_contextual_rules_equal_inspectors(name):
    spec = importlib.util.spec_from_file_location("_inspector_decide_for_retro", INSPECTOR_DECIDE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    ours, theirs = getattr(T, name), getattr(mod, name)
    assert (ours.pattern, ours.flags) == (theirs.pattern, theirs.flags)


@pytest.mark.skipif(not INSPECTOR_DECIDE.is_file(), reason="inspector's decide.py is not beside this plugin")
def test_contextual_rules_run_in_inspectors_order():
    # The order matters (ENV runs last, so a JSON or flag value is taken first): the rules retro shares with inspector's
    # mask_secrets run in the same sequence in mask() (factory review of this change, F2).
    import inspect
    import re as _re
    spec = importlib.util.spec_from_file_location("_inspector_decide_order", INSPECTOR_DECIDE)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    theirs = _re.findall(r"\b([A-Z_]+_RE)\.sub\(", inspect.getsource(mod.mask_secrets))
    ours = [n for n in _re.findall(r"\b([A-Z_]+_RE)\.sub\(", inspect.getsource(T.mask)) if n in theirs]
    assert len(theirs) > 10 and ours == theirs
