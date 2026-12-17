#!/bin/sh
# Spec 0021 / ADR 0013: the panel on the home server. POSIX sh, no sudo.
#
#   bdm.sh install [tag]   first install (default tag: main); adds the crontab lines
#   bdm.sh update          crontab, every 5 min: a new :main release → backup, migrate, start, health;
#                          an unhealthy release goes back to the previous one; a pinned tag waits
#   bdm.sh pin <tag>       install a branch build (e.g. branch-feature-0020-marka-kesfi) and hold it
#   bdm.sh unpin           let the automatic update run again (installs the latest :main)
#   bdm.sh status          the running release, the pin, the services' health, the last log lines
#   bdm.sh backup          crontab, daily: a database dump; dumps older than 7 days are deleted
#   bdm.sh restore <file> --yes   put a dump back (pg_dump -Fc; also the one-time move of the local
#                          data, spec R-8); the panel stops while it runs, then migrates and starts
#   bdm.sh check-env       names a missing value in ~/bdm/.env; never prints a value
#
# Files (BDM_HOME, default ~/bdm): .env (the owner's secrets, mode 600), current, previous, pinned,
# releases/<tag>/compose.yml (taken from the release's api image), backups/, deploy.log, bin/bdm.sh.
# Nothing here prints or logs a value of .env.
set -eu

BDM_HOME="${BDM_HOME:-$HOME/bdm}"
REGISTRY="${BDM_REGISTRY:-ghcr.io/galipce}"
SERVICES="api ai-engine web"
HEALTH_WAIT="${BDM_HEALTH_WAIT:-180}"
KEEP_DAYS=7
REQUIRED="POSTGRES_PASSWORD JWT_SECRET EXTERNAL_TOKEN_KEY AI_ENGINE_TOKEN ANTHROPIC_API_KEY NGROK_URL NGROK_AUTHTOKEN"

log() {
  mkdir -p "$BDM_HOME"
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >> "$BDM_HOME/deploy.log"
}
say() { printf '%s\n' "$*"; log "$*"; }
die() { say "HATA: $*"; exit 1; }
read_file() { [ -f "$1" ] && cat "$1" || true; }

# --- the env file: names only -------------------------------------------------------------------
check_env() {
  env_file="$BDM_HOME/.env"
  [ -f "$env_file" ] || die ".env yok: $env_file (deploy/env.example'dan kopyalayın)"
  missing=""
  for name in $REQUIRED; do
    value=$(sed -n "s/^$name=//p" "$env_file" | tail -n 1)
    case "$value" in ""|CHANGE_ME) missing="$missing $name" ;; esac
  done
  [ -z "$missing" ] || die "eksik değer:$missing"
  mode=$(stat -c %a "$env_file" 2>/dev/null || echo 600)
  [ "$mode" = 600 ] || die ".env izni $mode; 'chmod 600 $env_file' gerekli"
}

# --- compose for one release ---------------------------------------------------------------------
# POSIX sh has no local variables: each helper uses its own prefix so a caller's values survive.
compose() {
  c_tag=$1; shift
  BDM_TAG="$c_tag" docker compose -p bdm -f "$BDM_HOME/releases/$c_tag/compose.yml" --env-file "$BDM_HOME/.env" "$@"
}

image_version() {
  docker image inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$1" 2>/dev/null | sed -n 's/^APP_VERSION=//p' | head -n 1
}

fetch_release() {
  f_tag=$1
  for f_svc in $SERVICES; do
    docker pull -q "$REGISTRY/bdm-$f_svc:$f_tag" >/dev/null 2>&1 || { log "kalıp indirilemedi: bdm-$f_svc:$f_tag"; return 1; }
  done
  mkdir -p "$BDM_HOME/releases/$f_tag"
  docker run --rm --entrypoint cat "$REGISTRY/bdm-api:$f_tag" /deploy/compose.yml > "$BDM_HOME/releases/$f_tag/compose.yml.new" \
    && docker run --rm --entrypoint cat "$REGISTRY/bdm-api:$f_tag" /deploy/bdm.sh > "$BDM_HOME/releases/$f_tag/bdm.sh" \
    && mv "$BDM_HOME/releases/$f_tag/compose.yml.new" "$BDM_HOME/releases/$f_tag/compose.yml" \
    || { log "sürüm dosyaları okunamadı: $f_tag"; return 1; }
}

healthy() {
  h_tag=$1
  h_end=$(( $(date +%s) + HEALTH_WAIT ))
  while :; do
    h_bad=""
    for h_svc in $SERVICES; do
      h_state=$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "bdm-$h_svc-1" 2>/dev/null || echo missing)
      [ "$h_state" = healthy ] || h_bad="$h_bad $h_svc=$h_state"
    done
    [ -z "$h_bad" ] && return 0
    [ "$(date +%s)" -ge "$h_end" ] && { log "sağlıksız ($h_tag):$h_bad"; return 1; }
    sleep 5
  done
}

dump() {
  # $1: file name prefix. Only when the database is running. Custom format (compressed, no pipe:
  # a failing pg_dump fails the backup).
  [ "$(docker inspect -f '{{.State.Status}}' bdm-db-1 2>/dev/null || true)" = running ] || return 0
  mkdir -p "$BDM_HOME/backups"
  d_file="$BDM_HOME/backups/$1-$(date -u +%Y%m%dT%H%M%SZ).dump"
  if docker exec bdm-db-1 pg_dump -U bdm -d bdm --no-owner -Fc > "$d_file.part"; then
    mv "$d_file.part" "$d_file"
    log "yedek: $(basename "$d_file")"
  else
    rm -f "$d_file.part"
    log "yedek alınamadı"
    return 1
  fi
}

# --- one release: fetch, backup, migrate, start, health; otherwise the previous one stays -------
deploy() {
  tag=$1
  current=$(read_file "$BDM_HOME/current")
  fetch_release "$tag" || return 1
  dump "pre-$tag" || { log "kurulmadı ($tag): yedek alınamadı"; return 1; }
  compose "$tag" up -d --wait db >/dev/null 2>&1 || { log "kurulmadı ($tag): veritabanı başlamadı"; return 1; }
  if ! compose "$tag" run --rm --no-deps api alembic upgrade head >> "$BDM_HOME/deploy.log" 2>&1; then
    log "kurulmadı ($tag): veritabanı güncellemesi başarısız; çalışan sürüm: ${current:-yok}"
    return 1
  fi
  compose "$tag" up -d --remove-orphans >/dev/null 2>&1 || true
  if healthy "$tag"; then
    [ -n "$current" ] && [ "$current" != "$tag" ] && printf '%s\n' "$current" > "$BDM_HOME/previous"
    printf '%s\n' "$tag" > "$BDM_HOME/current"
    mkdir -p "$BDM_HOME/bin"
    cp "$BDM_HOME/releases/$tag/bdm.sh" "$BDM_HOME/bin/bdm.sh.new" && mv "$BDM_HOME/bin/bdm.sh.new" "$BDM_HOME/bin/bdm.sh"
    say "kuruldu: $tag ($(image_version "$REGISTRY/bdm-api:$tag"))"
    docker image prune -f >/dev/null 2>&1 || true
    return 0
  fi
  if [ -n "$current" ] && [ "$current" != "$tag" ]; then
    compose "$current" up -d --remove-orphans >/dev/null 2>&1 || true
    say "geri dönüldü: $tag sağlıksız; çalışan sürüm: $current"
  else
    say "kurulmadı ($tag): sağlık denetimi başarısız; önceki sürüm yok"
  fi
  return 1
}

# --- one run at a time ---------------------------------------------------------------------------
lock() {
  mkdir -p "$BDM_HOME"
  if ! mkdir "$BDM_HOME/lock" 2>/dev/null; then
    # a lock older than 30 minutes is a crashed run
    if [ -n "$(find "$BDM_HOME/lock" -maxdepth 0 -mmin +30 2>/dev/null)" ]; then
      rm -rf "$BDM_HOME/lock" && mkdir "$BDM_HOME/lock" || exit 0
    else
      exit 0
    fi
  fi
  trap 'rm -rf "$BDM_HOME/lock"' EXIT INT TERM
}

update() {
  lock
  check_env
  docker pull -q "$REGISTRY/bdm-api:main" >/dev/null 2>&1 || { log "main denetlenemedi (GHCR)"; exit 0; }
  latest=$(image_version "$REGISTRY/bdm-api:main")
  [ -n "$latest" ] || { log "main sürümü okunamadı"; exit 0; }
  pinned=$(read_file "$BDM_HOME/pinned")
  if [ -n "$pinned" ]; then
    if [ "$(read_file "$BDM_HOME/waiting")" != "$latest" ]; then
      printf '%s\n' "$latest" > "$BDM_HOME/waiting"
      log "bekliyor: sabit sürüm $pinned; main'de yeni sürüm $latest ('bdm.sh unpin' ile kurulur)"
    fi
    exit 0
  fi
  [ "$latest" = "$(read_file "$BDM_HOME/current")" ] && exit 0
  [ "$latest" = "$(read_file "$BDM_HOME/failed")" ] && exit 0   # tried and refused: wait for the next one
  if deploy "$latest"; then rm -f "$BDM_HOME/failed"; else printf '%s\n' "$latest" > "$BDM_HOME/failed"; fi
}

install_cron() {
  self="$BDM_HOME/bin/bdm.sh"
  lines="*/5 * * * * sh $self update >/dev/null 2>&1 # bdm
17 3 * * * sh $self backup >/dev/null 2>&1 # bdm"
  { crontab -l 2>/dev/null | grep -v '# bdm$' || true; printf '%s\n' "$lines"; } | crontab -
}

backup() {
  dump daily || exit 1
  find "$BDM_HOME/backups" -name '*.dump' -mtime +$((KEEP_DAYS - 1)) -exec rm -f {} + 2>/dev/null || true
}

restore() {
  file=${1:-}; confirm=${2:-}
  [ -f "$file" ] || die "yedek dosyası yok: $file"
  [ "$confirm" = --yes ] || die "veritabanının yerine yazar; emin iseniz: bdm.sh restore $file --yes"
  current=$(read_file "$BDM_HOME/current")
  [ -n "$current" ] || die "kurulu sürüm yok"
  lock
  dump "pre-restore" || true
  compose "$current" stop web api >/dev/null 2>&1 || true
  docker exec bdm-db-1 dropdb -U bdm --force bdm && docker exec bdm-db-1 createdb -U bdm bdm \
    || die "veritabanı yeniden oluşturulamadı (önceki hali: backups/pre-restore-*)"
  docker exec -i bdm-db-1 pg_restore -U bdm -d bdm --no-owner --exit-on-error < "$file" \
    || die "geri yükleme başarısız: $(basename "$file") (önceki hali: backups/pre-restore-*)"
  compose "$current" run --rm --no-deps api alembic upgrade head >> "$BDM_HOME/deploy.log" 2>&1 \
    || die "geri yüklendi ama veritabanı güncellemesi başarısız"
  compose "$current" up -d >/dev/null 2>&1
  healthy "$current" && say "geri yüklendi: $(basename "$file")" || die "geri yüklendi ama servisler sağlıksız"
}

status() {
  printf 'çalışan: %s\n' "$(read_file "$BDM_HOME/current" | tr -d '\n')"
  printf 'sabit: %s\n' "$(read_file "$BDM_HOME/pinned" | tr -d '\n')"
  printf 'önceki: %s\n' "$(read_file "$BDM_HOME/previous" | tr -d '\n')"
  for svc in db $SERVICES ngrok; do
    printf '%s: %s\n' "$svc" "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "bdm-$svc-1" 2>/dev/null || echo yok)"
  done
  tail -n 10 "$BDM_HOME/deploy.log" 2>/dev/null || true
}

cmd=${1:-}
[ $# -gt 0 ] && shift
case "$cmd" in
  check-env) check_env; say "ortam dosyası tamam" ;;
  install)
    check_env
    lock
    mkdir -p "$BDM_HOME/bin" "$BDM_HOME/backups" "$BDM_HOME/releases"
    deploy "${1:-main}" || exit 1
    install_cron
    say "crontab: güncelleme 5 dakikada bir, yedek her gece 03:17"
    ;;
  update) update ;;
  pin)
    [ -n "${1:-}" ] || die "kullanım: bdm.sh pin <etiket>"
    check_env
    lock
    deploy "$1" || exit 1
    printf '%s\n' "$1" > "$BDM_HOME/pinned"
    rm -f "$BDM_HOME/waiting"
    say "sabitlendi: $1 (otomatik güncelleme 'bdm.sh unpin'e kadar bekler)"
    ;;
  unpin)
    rm -f "$BDM_HOME/pinned" "$BDM_HOME/waiting" "$BDM_HOME/failed"
    say "sabitleme kaldırıldı; main'in son sürümü kuruluyor"
    update
    ;;
  status) status ;;
  backup) backup ;;
  restore) restore "${1:-}" "${2:-}" ;;
  *) sed -n '2,15p' "$0"; exit 2 ;;
esac
