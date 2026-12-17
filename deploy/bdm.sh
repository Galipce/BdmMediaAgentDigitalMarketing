#!/bin/sh
# Spec 0021 / ADR 0013: the panel on the home server. POSIX sh, no sudo.
#
#   bdm.sh install [tag]   first install (default: main); adds the crontab lines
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
# A release is always installed by its commit (the image's APP_VERSION), never by a moving name such
# as main or branch-…: current and previous are immutable and a rollback starts exactly the images
# that ran before. Files (BDM_HOME, default ~/bdm): .env (the owner's secrets, mode 600 or 400),
# current, previous, pinned, failed, releases/<commit>/ (compose.yml and bdm.sh from the release's api
# image), backups/, deploy.log, bin/bdm.sh. Nothing here prints or logs a value of .env.
set -eu
umask 077  # dumps and release files are the owner's only (review 0021 F12)

BDM_HOME="${BDM_HOME:-$HOME/bdm}"
REGISTRY="${BDM_REGISTRY:-ghcr.io/galipce}"
SERVICES="api ai-engine web"
HEALTH_WAIT="${BDM_HEALTH_WAIT:-180}"
KEEP_DAYS=7
REQUIRED="POSTGRES_PASSWORD JWT_SECRET EXTERNAL_TOKEN_KEY AI_ENGINE_TOKEN ANTHROPIC_API_KEY NGROK_URL NGROK_AUTHTOKEN"
# a feature's values: the panel runs without them (that feature is off), but an example value left
# from env.example is named as a warning (VERIFY Q-3)
OPTIONAL="GOOGLE_CLIENT_ID GOOGLE_CLIENT_SECRET GOOGLE_REDIRECT_URI INSTAGRAM_APP_ID INSTAGRAM_APP_SECRET INSTAGRAM_CONFIG_ID INSTAGRAM_REDIRECT_URI MEDIA_S3_ENDPOINT MEDIA_S3_BUCKET MEDIA_S3_ACCESS_KEY_ID MEDIA_S3_SECRET_ACCESS_KEY"
# deploy's answers: 0 installed; 1 refused (migration failed or the release was unhealthy: not tried
# again until a newer release); 2 could not try (download, backup, database start: tried again on the
# next run) — review 0021 F1
REFUSED=1
RETRY=2

log() {
  mkdir -p "$BDM_HOME"
  printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >> "$BDM_HOME/deploy.log"
}
say() { printf '%s\n' "$*"; log "$*"; }
die() { say "HATA: $*"; exit 1; }
read_file() { [ -f "$1" ] && cat "$1" || true; }

valid_tag() {
  # a tag goes into file paths and image names: one line of letters, digits, . _ - only (review 0021
  # F12, re-review R2-4)
  case "$1" in *'
'*) return 1 ;; esac
  printf '%s' "$1" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$'
}

# --- the env file: names only -------------------------------------------------------------------
check_env() {
  env_file="$BDM_HOME/.env"
  [ -f "$env_file" ] || die ".env yok: $env_file (deploy/env.example'dan kopyalayın)"
  missing=""
  for name in $REQUIRED; do
    value=$(sed -n "s/^$name=//p" "$env_file" | tail -n 1 | tr -d "\"' ")
    case "$value" in ""|CHANGE_ME) missing="$missing $name" ;; esac
  done
  [ -z "$missing" ] || die "eksik değer:$missing"
  examples=""
  for name in $OPTIONAL; do
    value=$(sed -n "s/^$name=//p" "$env_file" | tail -n 1 | tr -d "\"' ")
    case "$value" in CHANGE_ME|*://example.*) examples="$examples $name" ;; esac
  done
  [ -z "$examples" ] || say "uyarı: örnek değer duruyor:$examples (o özellik çalışmaz; gerçek değeri yazın ya da satırı silin)"
  mode=$(stat -c %a "$env_file" 2>/dev/null || echo 600)
  case "$mode" in 600|400) ;; *) die ".env izni $mode; 'chmod 600 $env_file' gerekli" ;; esac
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

resolve() {
  # a name (main, branch-…) → the commit it points at now; prints nothing when it cannot be read
  r_name=$1
  docker pull -q "$REGISTRY/bdm-api:$r_name" >/dev/null 2>&1 || return 0
  r_version=$(image_version "$REGISTRY/bdm-api:$r_name")
  valid_tag "$r_version" && printf '%s\n' "$r_version"
  # a branch name's local tag is not kept (the commit tag is); :main stays as the update's probe,
  # and a commit given by name is already the tag that is installed (re-review R2-4)
  [ "$r_name" = main ] || [ "$r_name" = "$r_version" ] || docker image rm "$REGISTRY/bdm-api:$r_name" >/dev/null 2>&1 || true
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
  # every app service runs THIS release's image and is healthy, and ngrok runs (review 0021 F4)
  h_tag=$1
  h_end=$(( $(date +%s) + HEALTH_WAIT ))
  while :; do
    h_bad=""
    for h_svc in $SERVICES ngrok; do
      h_seen=$(docker inspect -f '{{.Config.Image}} {{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "bdm-$h_svc-1" 2>/dev/null || echo "- missing")
      h_image=${h_seen% *}
      h_state=${h_seen##* }
      if [ "$h_svc" = ngrok ]; then
        [ "$h_state" = running ] || h_bad="$h_bad ngrok=$h_state"
      elif [ "$h_image" != "$REGISTRY/bdm-$h_svc:$h_tag" ]; then
        h_bad="$h_bad $h_svc=eski-kalıp"
      else
        [ "$h_state" = healthy ] || h_bad="$h_bad $h_svc=$h_state"
      fi
    done
    [ -z "$h_bad" ] && return 0
    [ "$(date +%s)" -ge "$h_end" ] && { log "sağlıksız ($h_tag):$h_bad"; return 1; }
    sleep 5
  done
}

db_running() { [ "$(docker inspect -f '{{.State.Status}}' bdm-db-1 2>/dev/null || true)" = running ]; }

dump() {
  # $1: file name prefix. The database must be running: a backup is never skipped silently (F5).
  # Custom format (compressed, no pipe: a failing pg_dump fails the backup).
  db_running || { log "yedek alınamadı: veritabanı çalışmıyor"; return 1; }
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

cleanup() {
  # keep the running and the previous release; the others' images and files go (F3). Only images of
  # this app are touched (their label), never another application's on this shared server.
  for k_dir in "$BDM_HOME"/releases/*; do
    [ -d "$k_dir" ] || continue
    k_tag=$(basename "$k_dir")
    [ "$k_tag" = "$(read_file "$BDM_HOME/current")" ] && continue
    [ "$k_tag" = "$(read_file "$BDM_HOME/previous")" ] && continue
    for k_svc in $SERVICES; do
      docker image rm "$REGISTRY/bdm-$k_svc:$k_tag" >/dev/null 2>&1 || true
    done
    rm -rf "$k_dir"
  done
  docker image prune -f --filter label=org.bdm.app=bdm >/dev/null 2>&1 || true
}

# --- one release (a commit): fetch, backup, migrate, start, health; otherwise the previous stays ---
deploy() {
  tag=$1
  current=$(read_file "$BDM_HOME/current")
  fetch_release "$tag" || return $RETRY
  if [ -n "$current" ]; then
    # the database of the running release, started if it was down, then backed up (F5)
    db_running || compose "$current" up -d --wait db >/dev/null 2>&1 || { log "kurulmadı ($tag): veritabanı başlamadı"; return $RETRY; }
    dump "pre-$tag" || { log "kurulmadı ($tag): yedek alınamadı"; return $RETRY; }
  fi
  compose "$tag" up -d --wait db >/dev/null 2>&1 || { log "kurulmadı ($tag): veritabanı başlamadı"; return $RETRY; }
  if ! compose "$tag" run --rm --no-deps api alembic upgrade head >> "$BDM_HOME/deploy.log" 2>&1; then
    log "kurulmadı ($tag): veritabanı güncellemesi başarısız; çalışan sürüm: ${current:-yok}"
    return $REFUSED
  fi
  d_ok=no
  if compose "$tag" up -d --remove-orphans >/dev/null 2>&1; then
    healthy "$tag" && d_ok=yes
  else
    log "kurulmadı ($tag): servisler başlatılamadı"
  fi
  if [ "$d_ok" = yes ]; then
    [ -n "$current" ] && [ "$current" != "$tag" ] && printf '%s\n' "$current" > "$BDM_HOME/previous"
    printf '%s\n' "$tag" > "$BDM_HOME/current"
    mkdir -p "$BDM_HOME/bin"
    cp "$BDM_HOME/releases/$tag/bdm.sh" "$BDM_HOME/bin/bdm.sh.new" && mv "$BDM_HOME/bin/bdm.sh.new" "$BDM_HOME/bin/bdm.sh"
    say "kuruldu: $tag"
    cleanup
    return 0
  fi
  if [ -n "$current" ] && [ "$current" != "$tag" ]; then
    compose "$current" up -d --remove-orphans >/dev/null 2>&1 || true
    say "geri dönüldü: $tag sağlıksız; çalışan sürüm: $current"
  else
    say "kurulmadı ($tag): servisler başlamadı ya da sağlık denetimi başarısız; önceki sürüm yok"
  fi
  return $REFUSED
}

# --- one run at a time ---------------------------------------------------------------------------
lock() {
  # the lock holds its owner's PID; it is stale only when that process is gone (F8)
  mkdir -p "$BDM_HOME"
  if ! mkdir "$BDM_HOME/lock" 2>/dev/null; then
    l_pid=$(read_file "$BDM_HOME/lock/pid")
    if [ -n "$l_pid" ] && kill -0 "$l_pid" 2>/dev/null; then
      exit 0  # another run is working
    fi
    rm -rf "$BDM_HOME/lock"
    mkdir "$BDM_HOME/lock" 2>/dev/null || exit 0
  fi
  printf '%s\n' "$$" > "$BDM_HOME/lock/pid"
  trap 'rm -rf "$BDM_HOME/lock"' EXIT
  trap 'exit 1' INT TERM
}

update() {
  lock
  check_env
  latest=$(resolve main)
  [ -n "$latest" ] || { log "main denetlenemedi (GHCR)"; exit 0; }
  pinned=$(read_file "$BDM_HOME/pinned")
  if [ -n "$pinned" ]; then
    if [ "$(read_file "$BDM_HOME/waiting")" != "$latest" ]; then
      printf '%s\n' "$latest" > "$BDM_HOME/waiting"
      log "bekliyor: sabit sürüm $pinned; main'de yeni sürüm $latest ('bdm.sh unpin' ile kurulur)"
    fi
    exit 0
  fi
  [ "$latest" = "$(read_file "$BDM_HOME/current")" ] && exit 0
  [ "$latest" = "$(read_file "$BDM_HOME/failed")" ] && exit 0   # refused: wait for a newer release
  u_rc=0
  deploy "$latest" || u_rc=$?
  case $u_rc in
    0) rm -f "$BDM_HOME/failed" ;;
    "$REFUSED") printf '%s\n' "$latest" > "$BDM_HOME/failed" ;;
    *) log "yeniden denenecek: $latest" ;;
  esac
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
  db_running || compose "$current" up -d --wait db >/dev/null 2>&1 || die "veritabanı başlamadı"
  # no copy of the database as it is now, no overwrite (review 0021 F6)
  dump "pre-restore" || die "şimdiki veritabanının yedeği alınamadı; geri yükleme yapılmadı"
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
  printf 'reddedilen: %s\n' "$(read_file "$BDM_HOME/failed" | tr -d '\n')"
  for svc in db $SERVICES ngrok; do
    printf '%s: %s\n' "$svc" "$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "bdm-$svc-1" 2>/dev/null || echo yok)"
  done
  tail -n 10 "$BDM_HOME/deploy.log" 2>/dev/null || true
}

install_or_pin() {
  # $1: install | pin; $2: a name (main, branch-…) or a commit
  i_cmd=$1; i_name=$2
  valid_tag "$i_name" || die "geçersiz etiket: $i_name"
  check_env
  lock
  mkdir -p "$BDM_HOME/bin" "$BDM_HOME/backups" "$BDM_HOME/releases"
  i_tag=$(resolve "$i_name")
  [ -n "$i_tag" ] || die "kalıp bulunamadı: bdm-api:$i_name (GHCR girişi ve etiket doğru mu?)"
  i_rc=0
  deploy "$i_tag" || i_rc=$?
  [ "$i_rc" = 0 ] || exit 1
  if [ "$i_cmd" = pin ]; then
    printf '%s\n' "$i_name" > "$BDM_HOME/pinned"
    rm -f "$BDM_HOME/waiting"
    say "sabitlendi: $i_name ($i_tag); otomatik güncelleme 'bdm.sh unpin'e kadar bekler"
  else
    install_cron
    say "crontab: güncelleme 5 dakikada bir, yedek her gece 03:17"
  fi
}

cmd=${1:-}
[ $# -gt 0 ] && shift
case "$cmd" in
  check-env) check_env; say "ortam dosyası tamam" ;;
  install) install_or_pin install "${1:-main}" ;;
  update) update ;;
  pin)
    [ -n "${1:-}" ] || die "kullanım: bdm.sh pin <etiket>"
    install_or_pin pin "$1"
    ;;
  unpin)
    rm -f "$BDM_HOME/pinned" "$BDM_HOME/waiting" "$BDM_HOME/failed"
    say "sabitleme kaldırıldı; main'in son sürümü kuruluyor"
    update
    ;;
  status) status ;;
  backup) backup ;;
  restore) restore "${1:-}" "${2:-}" ;;
  *) sed -n '2,13p' "$0"; exit 2 ;;
esac
