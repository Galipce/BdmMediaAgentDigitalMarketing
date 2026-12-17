"""Spec 0021 (plan step 4): deploy/bdm.sh against a fake `docker` (deploy/tests/fakes). No network, no
real Docker: each test builds a server home (BDM_HOME) and reads what the script did (AC-4..AC-7, AC-9)
and checks the compose file's rules (AC-2, AC-3)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[1]
SCRIPT = DEPLOY / "bdm.sh"
FAKES = DEPLOY / "tests" / "fakes"
COMPOSE = (DEPLOY / "compose.yml").read_text(encoding="utf-8")
SH = shutil.which("sh") or "sh"

SECRETS = {
    "POSTGRES_PASSWORD": "pg-secret-0021-xyz",
    "JWT_SECRET": "jwt-secret-0021-xyz-long-enough-for-tests",
    "EXTERNAL_TOKEN_KEY": "token-key-0021-xyz",
    "AI_ENGINE_TOKEN": "ai-token-0021-xyz-long-enough-32-chars",
    "ANTHROPIC_API_KEY": "sk-ant-0021-xyz",
    "NGROK_URL": "example.ngrok-free.dev",
    "NGROK_AUTHTOKEN": "ngrok-token-0021-xyz",
}


@dataclass
class Server:
    home: Path
    fake: Path

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "PATH": f"{FAKES}{os.pathsep}{os.environ['PATH']}",
            "BDM_HOME": str(self.home),
            "HOME": str(self.home.parent),
            "FAKE": str(self.fake),
            "BDM_HEALTH_WAIT": "0",
        }
        return subprocess.run([SH, str(SCRIPT), *args], env=env, capture_output=True, text=True, encoding="utf-8", timeout=60, check=False)

    def file(self, name: str) -> str:
        p = self.home / name
        return p.read_text(encoding="utf-8").strip() if p.exists() else ""

    def calls(self) -> list[str]:
        p = self.fake / "calls"
        return p.read_text(encoding="utf-8").splitlines() if p.exists() else []

    def switch(self, name: str, *lines: str) -> None:
        (self.fake / name).write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")

    def log(self) -> str:
        return self.file("deploy.log")


@pytest.fixture
def server(tmp_path: Path) -> Server:
    for f in FAKES.iterdir():
        f.chmod(0o755)
    home, fake = tmp_path / "bdm", tmp_path / "fake"
    home.mkdir()
    fake.mkdir()
    env = home / ".env"
    env.write_text("".join(f"{k}={v}\n" for k, v in SECRETS.items()), encoding="utf-8")
    env.chmod(0o600)
    s = Server(home, fake)
    s.switch("main_version", "aaa111")
    return s


def installed(s: Server, tag: str = "main") -> None:
    r = s.run("install", tag)
    assert r.returncode == 0, r.stdout + r.stderr


# --- install and the automatic update (AC-5) -----------------------------------------------------


def test_install_runs_the_release_by_its_commit_and_adds_the_crontab_lines(server: Server):
    """Review F2: main is resolved to its commit; current is never a moving name."""
    installed(server)
    assert server.file("current") == "aaa111"
    assert server.file("releases/aaa111/compose.yml") == "compose of aaa111"
    assert server.file("bin/bdm.sh").endswith("# bdm of aaa111")
    cron = server.file("../fake/crontab").splitlines()
    assert any(line.startswith("*/5 * * * * sh ") and line.endswith("update >/dev/null 2>&1 # bdm") for line in cron)
    assert any(line.startswith("17 3 * * * sh ") and line.endswith("backup >/dev/null 2>&1 # bdm") for line in cron)
    # installing again keeps one copy of the lines
    installed(server)
    assert len([x for x in server.file("../fake/crontab").splitlines() if x.endswith("# bdm")]) == 2


def test_update_installs_a_new_main_version(server: Server):
    installed(server)
    server.switch("main_version", "bbb222")
    r = server.run("update")
    assert r.returncode == 0, r.stderr
    assert server.file("current") == "bbb222"
    assert server.file("previous") == "aaa111"
    calls = server.calls()
    order = [i for i, c in enumerate(calls) if "pg_dump" in c or "alembic upgrade head" in c or " up -d --remove-orphans" in c]
    kinds = ["pg_dump" if "pg_dump" in calls[i] else "alembic" if "alembic" in calls[i] else "up" for i in order]
    assert kinds[-3:] == ["pg_dump", "alembic", "up"]  # backup before migration, migration before start (G-3)
    assert "kuruldu: bbb222" in server.log()


def test_update_skips_when_the_version_is_unchanged(server: Server):
    installed(server)
    server.switch("main_version", "bbb222")
    server.run("update")
    before = len(server.calls())
    assert server.run("update").returncode == 0
    new = server.calls()[before:]
    assert all("compose" not in c and "pg_dump" not in c for c in new)


def test_a_release_whose_images_are_not_all_there_yet_is_tried_again(server: Server):
    """Review F1: a download failure is not a refusal; the next run installs the same release."""
    installed(server)
    server.switch("main_version", "hhh888")
    server.switch("missing", "ghcr.io/galipce/bdm-web:hhh888")
    server.run("update")
    assert server.file("current") == "aaa111" and server.file("failed") == ""
    assert "kalıp indirilemedi: bdm-web:hhh888" in server.log()
    server.switch("missing")
    server.run("update")
    assert server.file("current") == "hhh888"


def test_old_releases_are_removed_keeping_current_and_previous(server: Server):
    """Review F3: only this app's images (by tag and label) and release folders; never `prune -a`."""
    installed(server)
    for version in ("bbb222", "ccc333", "ddd444"):
        server.switch("main_version", version)
        server.run("update")
    assert sorted(p.name for p in (server.home / "releases").iterdir()) == ["ccc333", "ddd444"]
    calls = server.calls()
    for svc in ("api", "ai-engine", "web"):
        assert any(f"image rm ghcr.io/galipce/bdm-{svc}:aaa111" in c for c in calls), svc
        assert any(f"image rm ghcr.io/galipce/bdm-{svc}:bbb222" in c for c in calls), svc
        assert not any(f"image rm ghcr.io/galipce/bdm-{svc}:ccc333" in c for c in calls), svc
    prunes = [c for c in calls if "image prune" in c]
    assert prunes and all("--filter label=org.bdm.app=bdm" in c and " -a" not in c for c in prunes)


# --- pin (AC-6) -------------------------------------------------------------------------------------


def test_pinned_tag_blocks_automatic_update(server: Server):
    installed(server)
    server.switch("branch_version", "b0020aa")
    r = server.run("pin", "branch-feature-0020-marka-kesfi")
    assert r.returncode == 0, r.stdout + r.stderr
    assert server.file("current") == "b0020aa"
    assert server.file("pinned") == "branch-feature-0020-marka-kesfi"
    server.switch("main_version", "ccc333")
    server.run("update")
    server.run("update")
    assert server.file("current") == "b0020aa"
    waits = [line for line in server.log().splitlines() if "bekliyor: sabit sürüm" in line]
    assert len(waits) == 1 and "ccc333" in waits[0]  # said once per new main release


def test_unpin_installs_latest_main(server: Server):
    installed(server)
    server.run("pin", "branch-x")
    server.switch("main_version", "ddd444")
    r = server.run("unpin")
    assert r.returncode == 0, r.stdout + r.stderr
    assert server.file("pinned") == ""
    assert server.file("current") == "ddd444"


def test_a_failed_pin_does_not_pin(server: Server):
    installed(server)
    server.switch("branch_version", "bad0001")
    server.switch("migrate_fail", "bad0001")
    assert server.run("pin", "branch-bad").returncode == 1
    assert server.file("pinned") == "" and server.file("current") == "aaa111"


def test_a_tag_that_is_not_a_plain_name_is_refused(server: Server):
    """Review F12: a tag becomes a path and an image name."""
    bad_tags = ["../x", "a b", "-x", "x;rm"]
    if os.name != "nt":  # Windows' argv splits a newline into two arguments; CI (Linux) runs it
        bad_tags.append("ok\nbad;x")
    for bad in bad_tags:
        r = server.run("pin", bad)
        assert r.returncode == 1 and "geçersiz etiket" in r.stdout, bad
    assert not (server.home / "x").exists()


# --- a release that fails stays out (AC-7) ----------------------------------------------------------


def test_failed_migration_keeps_previous(server: Server):
    installed(server)
    server.switch("main_version", "eee555")
    server.switch("migrate_fail", "eee555")
    assert server.run("update").returncode == 0  # cron: the failure is logged, not raised
    assert server.file("current") == "aaa111"
    assert server.file("../fake/running") == "aaa111"  # the services were never switched
    assert "kurulmadı (eee555): veritabanı güncellemesi başarısız; çalışan sürüm: aaa111" in server.log()
    # the refused release is not retried every five minutes
    before = len(server.calls())
    server.run("update")
    assert not any("alembic" in c for c in server.calls()[before:])


def test_unhealthy_release_rolls_back_to_the_installed_commit(server: Server):
    """Review F2: the first release after install rolls back to the install's commit, not to :main."""
    installed(server)
    server.switch("main_version", "fff666")
    server.switch("unhealthy", "fff666")
    server.run("update")
    assert server.file("current") == "aaa111"
    assert server.file("../fake/running") == "aaa111"
    assert "geri dönüldü: fff666 sağlıksız; çalışan sürüm: aaa111" in server.log()
    rollback = [c for c in server.calls() if " up -d --remove-orphans" in c][-1]
    assert "releases/aaa111/compose.yml" in rollback and rollback.endswith("BDM_TAG=aaa111")


def test_a_release_whose_services_did_not_start_is_not_installed(server: Server):
    """Review F4: the old containers are still running and healthy — that is not "installed"."""
    installed(server)
    server.switch("main_version", "jjj000")
    server.switch("up_fail", "jjj000")
    server.run("update")
    assert server.file("current") == "aaa111"
    assert "kurulmadı (jjj000): servisler başlatılamadı" in server.log()
    # `up` says ok but recreates nothing: the running images are the old release's
    server.switch("main_version", "jjj001")
    server.switch("up_noop", "jjj001")
    server.run("update")
    assert server.file("current") == "aaa111"
    assert "sağlıksız (jjj001): api=eski-kalıp ai-engine=eski-kalıp web=eski-kalıp" in server.log()


def test_ngrok_down_is_not_healthy(server: Server):
    """Review F4: the HTTPS address is part of a healthy release (AC-1)."""
    installed(server)
    server.switch("main_version", "kkk111")
    server.switch("ngrok_down")
    server.run("update")
    assert server.file("current") == "aaa111"
    assert "ngrok=exited" in server.log()


def test_backup_before_migration(server: Server):
    installed(server)
    server.switch("main_version", "ggg777")
    server.switch("dump_fail")
    server.run("update")
    assert server.file("current") == "aaa111"
    assert "kurulmadı (ggg777): yedek alınamadı" in server.log()
    assert not any("alembic" in c and "ggg777" in c for c in server.calls())
    assert server.file("failed") == ""  # tried again on the next run (F1)


def test_a_stopped_database_is_started_and_backed_up_before_migrating(server: Server):
    """Review F5: the backup is never skipped because the database happened to be down."""
    installed(server)
    server.switch("main_version", "lll222")
    server.switch("db_down")
    server.run("update")
    assert server.file("current") == "lll222"
    calls = server.calls()
    start = next(i for i, c in enumerate(calls) if "up -d --wait db" in c and c.endswith("BDM_TAG=aaa111"))
    dumped = next(i for i, c in enumerate(calls) if "pg_dump" in c and i > start)
    migrated = next(i for i, c in enumerate(calls) if "alembic" in c and c.endswith("BDM_TAG=lll222"))
    assert start < dumped < migrated


def test_a_database_that_will_not_start_stops_the_release(server: Server):
    installed(server)
    server.switch("main_version", "mmm333")
    server.switch("db_down")
    server.switch("db_wont_start")
    server.run("update")
    assert server.file("current") == "aaa111"
    assert not any("alembic" in c and "mmm333" in c for c in server.calls())


# --- one run at a time (review F8) -----------------------------------------------------------------


def test_a_lock_of_a_live_run_is_respected(server: Server):
    installed(server)
    lock = server.home / "lock"
    lock.mkdir()
    pid_file = server.fake / "live_pid"
    live = subprocess.Popen([SH, "-c", f"echo $$ > '{pid_file.as_posix()}'; exec sleep 60"])
    try:
        for _ in range(100):
            if pid_file.exists() and pid_file.read_text().strip():
                break
            time.sleep(0.05)
        (lock / "pid").write_text(pid_file.read_text())  # a run that is still working
        server.switch("main_version", "nnn444")
        assert server.run("update").returncode == 0
        assert server.file("current") == "aaa111"
        assert lock.exists()
    finally:
        live.kill()


def test_a_lock_of_a_dead_run_is_taken_over(server: Server):
    installed(server)
    lock = server.home / "lock"
    lock.mkdir()
    (lock / "pid").write_text("999999\n")  # no such process
    server.switch("main_version", "ooo555")
    server.run("update")
    assert server.file("current") == "ooo555"
    assert not lock.exists()


# --- secrets (AC-4) ---------------------------------------------------------------------------------


def test_check_env_names_missing_without_values(server: Server):
    env = server.home / ".env"
    env.write_text(f"POSTGRES_PASSWORD={SECRETS['POSTGRES_PASSWORD']}\nJWT_SECRET=CHANGE_ME\n", encoding="utf-8")
    r = server.run("check-env")
    assert r.returncode == 1
    out = r.stdout + r.stderr + server.log()
    assert "JWT_SECRET" in out and "ANTHROPIC_API_KEY" in out and "NGROK_AUTHTOKEN" in out
    assert "POSTGRES_PASSWORD" not in out.split("eksik değer:")[1]  # the set one is not named
    assert SECRETS["POSTGRES_PASSWORD"] not in out


def test_an_empty_quoted_value_is_missing_and_mode_400_is_accepted(server: Server):
    """Review F12."""
    env = server.home / ".env"
    text = env.read_text(encoding="utf-8").replace(f"JWT_SECRET={SECRETS['JWT_SECRET']}", 'JWT_SECRET=""')
    env.write_text(text, encoding="utf-8")
    r = server.run("check-env")
    assert r.returncode == 1 and "JWT_SECRET" in r.stdout
    env.write_text(text.replace('JWT_SECRET=""', f"JWT_SECRET={SECRETS['JWT_SECRET']}"), encoding="utf-8")
    server.switch("mode", "400")
    assert server.run("check-env").returncode == 0


def test_env_file_must_be_owner_only(server: Server):
    server.switch("mode", "644")
    r = server.run("check-env")
    assert r.returncode == 1 and "chmod 600" in r.stdout


def test_no_secret_values_in_logs_or_calls(server: Server):
    installed(server)
    server.switch("main_version", "iii999")
    server.run("update")
    server.run("backup")
    seen = server.log() + "\n".join(server.calls())
    for value in SECRETS.values():
        if value != SECRETS["NGROK_URL"]:
            assert value not in seen


def test_no_secret_values_in_deploy_files():
    """Only names reach the repo: env.example holds placeholders; compose takes values from the env file."""
    example = (DEPLOY / "env.example").read_text(encoding="utf-8")
    for line in example.splitlines():
        if line and not line.startswith("#"):
            name, _, value = line.partition("=")
            assert value in {"CHANGE_ME"} or "example" in value, name
    assert not re.search(r"(sk-ant-|ghp_|github_pat_|AKIA)[A-Za-z0-9]", COMPOSE)
    for dockerfile in (DEPLOY / "docker").iterdir():
        text = dockerfile.read_text(encoding="utf-8")
        assert "ANTHROPIC_API_KEY" not in text and "SECRET" not in text and ".env" not in text, dockerfile.name


# --- backups (AC-9) ---------------------------------------------------------------------------------


def test_backup_keeps_seven_days(server: Server):
    installed(server)
    backups = server.home / "backups"
    old, recent = backups / "daily-old.dump", backups / "daily-recent.dump"
    old.write_text("x")
    recent.write_text("x")
    now = time.time()
    os.utime(old, (now - 8 * 86400, now - 8 * 86400))
    os.utime(recent, (now - 5 * 86400, now - 5 * 86400))
    assert server.run("backup").returncode == 0
    names = sorted(p.name for p in backups.iterdir())
    assert "daily-old.dump" not in names and "daily-recent.dump" in names
    assert any(n.startswith("daily-") and n != "daily-recent.dump" for n in names)


def test_restore_asks_for_yes_then_migrates_and_starts(server: Server):
    installed(server)
    dump = server.home / "local.dump"
    dump.write_text("PGDMP")
    assert server.run("restore", str(dump)).returncode == 1  # no --yes, nothing happens
    assert not any("pg_restore" in c for c in server.calls())
    r = server.run("restore", str(dump), "--yes")
    assert r.returncode == 0, r.stdout + r.stderr
    calls = server.calls()
    steps = [c for c in calls if any(k in c for k in ("pre-restore", "pg_dump", "dropdb", "createdb", "pg_restore", "alembic", " up -d"))]
    joined = " ".join(steps)
    assert joined.index("dropdb") < joined.index("pg_restore") < joined.rindex("alembic") < joined.rindex(" up -d")
    assert any(p.name.startswith("pre-restore-") for p in (server.home / "backups").iterdir())
    # the given file is what goes back, not the backup taken just before
    assert (server.fake / "restored").read_text(encoding="utf-8").strip() == "PGDMP"


# --- the compose file (AC-2, AC-3) -----------------------------------------------------------------


def _service_block(name: str) -> str:
    m = re.search(rf"^  {re.escape(name)}:\n(.*?)(?=^  [a-z-]+:\n|^[a-z]+:)", COMPOSE, re.DOTALL | re.MULTILINE)
    assert m, name
    return m.group(1)


def test_compose_publishes_only_web():
    assert COMPOSE.count("ports:") == 1
    assert '"3100:3000"' in _service_block("web")
    for svc in ("db", "api", "ai-engine", "ngrok"):
        assert "ports:" not in _service_block(svc), svc


def test_compose_has_memory_limits():
    limits = {svc: re.search(r"mem_limit: (\d+)m", _service_block(svc)) for svc in ("db", "api", "ai-engine", "web", "ngrok")}
    assert all(limits.values()), limits
    assert sum(int(m.group(1)) for m in limits.values() if m) <= 1200
    for svc in ("db", "api", "ai-engine", "web", "ngrok"):
        assert "<<: *common" in _service_block(svc)  # restart: unless-stopped (AC-1)
    assert "restart: unless-stopped" in COMPOSE


def test_each_service_gets_only_its_secrets():
    assert "ANTHROPIC_API_KEY" in _service_block("ai-engine")
    assert "ANTHROPIC_API_KEY" not in _service_block("api") and "ANTHROPIC_API_KEY" not in _service_block("web")
    assert "environment" not in _service_block("web")
    assert "env_file" not in COMPOSE  # values are picked by name, never the whole file


def test_restore_stops_when_the_current_database_cannot_be_backed_up(server: Server):
    """Review F6: no copy of the database as it is, no overwrite."""
    installed(server)
    dump = server.home / "local.dump"
    dump.write_text("PGDMP")
    server.switch("dump_fail")
    r = server.run("restore", str(dump), "--yes")
    assert r.returncode == 1 and "yedeği alınamadı" in r.stdout
    assert not any("dropdb" in c or "pg_restore" in c for c in server.calls())


@pytest.mark.skipif(os.name == "nt", reason="file modes are POSIX")
def test_backups_are_the_owners_only(server: Server):
    """Review F12: umask 077."""
    installed(server)
    server.run("backup")
    for f in (server.home / "backups").iterdir():
        assert f.stat().st_mode & 0o077 == 0, f.name


def test_pinning_a_commit_keeps_its_image(server: Server):
    """Re-review R2-4: a commit given by name is the tag that gets installed; it is not untagged."""
    installed(server)
    assert server.run("pin", "ccc999").returncode == 0
    assert server.file("current") == "ccc999"
    assert not any("image rm ghcr.io/galipce/bdm-api:ccc999" in c for c in server.calls())


def test_example_values_left_for_a_feature_are_named_as_a_warning(server: Server):
    """VERIFY Q-3: the panel still starts; the leftover example values are named, never a real value."""
    env = server.home / ".env"
    env.write_text(
        env.read_text(encoding="utf-8")
        + "GOOGLE_CLIENT_ID=CHANGE_ME\nGOOGLE_CLIENT_SECRET=real-google-secret-0021\n"
        + "INSTAGRAM_REDIRECT_URI=https://example.ngrok-free.dev/api/oauth/instagram/callback\n",
        encoding="utf-8",
    )
    r = server.run("check-env")
    assert r.returncode == 0
    assert "uyarı: örnek değer duruyor: GOOGLE_CLIENT_ID INSTAGRAM_REDIRECT_URI" in r.stdout
    assert "GOOGLE_CLIENT_SECRET" not in r.stdout and "real-google-secret-0021" not in r.stdout + server.log()


def test_media_store_example_values_are_named_as_a_warning(server: Server):
    """Spec 0017 on the server: the media store's lines are optional like Google's; an example left is named."""
    env = server.home / ".env"
    env.write_text(
        env.read_text(encoding="utf-8")
        + "MEDIA_S3_ENDPOINT=https://example.r2.cloudflarestorage.com\nMEDIA_S3_BUCKET=bdm-media\n"
        + "MEDIA_S3_ACCESS_KEY_ID=CHANGE_ME\nMEDIA_S3_SECRET_ACCESS_KEY=real-media-secret-0017\n",
        encoding="utf-8",
    )
    r = server.run("check-env")
    assert r.returncode == 0
    assert "uyarı: örnek değer duruyor: MEDIA_S3_ENDPOINT MEDIA_S3_ACCESS_KEY_ID" in r.stdout
    assert "real-media-secret-0017" not in r.stdout + server.log()
