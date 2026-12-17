#!/usr/bin/env bash
# 운영 DB를 pg_dump(custom 형식)로 떠서 곧바로 age로 암호화한다 — 평문 덤프는 디스크에 한 번도 쓰지 않는다.
# 쓰는 곳: .github/workflows/backup.yml(매일). 키 만들기 · 복원 순서는 docs/launch/backup.md.
#
# 환경 변수
#   BACKUP_DATABASE_URL   postgresql://…  Neon이면 주소에 -pooler가 없는 직접 연결(pg_dump는 풀러를 못 거친다)
#   BACKUP_AGE_RECIPIENT  age1… 공개 키. 여러 개면 쉼표로(예: 주 키, 예비 키)
#   PG_DUMP               pg_dump 경로(기본 pg_dump). 서버와 메이저 버전이 같거나 더 새 것이어야 한다
#   OUT_DIR               결과를 둘 폴더(기본 현재 폴더)
# 표준 출력 마지막 줄: 만든 파일 경로(OUT_DIR/haedok-<UTC 시각>.dump.age)
set -euo pipefail

: "${BACKUP_DATABASE_URL:?BACKUP_DATABASE_URL이 필요해요}"
: "${BACKUP_AGE_RECIPIENT:?BACKUP_AGE_RECIPIENT가 필요해요}"
PG_DUMP="${PG_DUMP:-pg_dump}"
OUT_DIR="${OUT_DIR:-.}"

umask 077
out="$OUT_DIR/haedok-$(date -u +%Y%m%dT%H%M%SZ).dump.age"

recipients=()
IFS=',' read -ra keys <<< "$BACKUP_AGE_RECIPIENT"
for key in "${keys[@]}"; do
  key="${key//[[:space:]]/}"
  if [ -n "$key" ]; then recipients+=(--recipient "$key"); fi
done
if [ "${#recipients[@]}" -eq 0 ]; then
  echo "BACKUP_AGE_RECIPIENT에 공개 키가 없어요" >&2
  exit 1
fi

# 다 쓰기 전에는 .partial 이름으로 둔다 — 중간에 실패하면 그것만 지우고, 있던 파일은 건드리지 않는다
tmp="$out.partial"
if [ -e "$out" ] || [ -e "$tmp" ]; then
  echo "같은 이름의 백업 파일이 이미 있어요: $out" >&2
  exit 1
fi
trap 'rm -f "$tmp"' EXIT
# --no-owner · --no-privileges 는 복원할 때(pg_restore) 준다 — custom 형식 덤프에서는 무시된다
"$PG_DUMP" --format=custom --dbname="$BACKUP_DATABASE_URL" | age --encrypt "${recipients[@]}" --output "$tmp"

# 평문이 아니라 age 파일인지 확인한다(첫 줄이 age 머리말)
if [ "$(head -c 21 "$tmp")" != "age-encryption.org/v1" ]; then
  echo "암호화된 파일이 아니에요 — 지웠어요" >&2
  exit 1
fi
mv "$tmp" "$out"
trap - EXIT
echo "$out"
