# 운영 DB 백업과 복원

Neon Free는 6시간 안의 시점으로만 되돌릴 수 있어요. 그보다 오래된 실수(잘못 지운 행, 잘못 돌린 마이그레이션)를 되살리려고 매일 따로 백업해요.

- **언제**: 매일 03:30 KST(18:30 UTC). GitHub의 예약 실행은 몇 분에서 수십 분 늦을 수 있어요. 손으로도 돌릴 수 있어요(Actions → Backup → Run workflow).
- **무엇을**: `.github/workflows/backup.yml`이 Neon 운영 DB를 `pg_dump`(custom 형식)로 떠서, `scripts/backup_db.sh`가 곧바로 [age](https://age-encryption.org)로 암호화해요. 평문 덤프는 디스크·로그·산출물 어디에도 남지 않아요.
- **어디에**: 그 실행의 Actions 산출물 `haedok-db-<실행 번호>`(`haedok-<UTC 시각>.dump.age` 한 개). 기본 7일 보관해요.
- **왜 암호화**: 공개 저장소라 Actions 산출물과 로그를 다른 사람도 받을 수 있어요. 여는 키(개인 키)는 저장소·GitHub·Vercel 어디에도 두지 않아요.
- 설정이 없으면(포크, 설정 전) 실패하지 않고 "백업 건너뜀" 알림만 남겨요.

## 처음 한 번: 설정 (주인이 할 일)

### 1. age 키 만들기

```bash
brew install age            # macOS. Ubuntu는 sudo apt install age
age-keygen -o haedok-backup-key.txt
# 화면에 나오는 "Public key: age1…" 가 공개 키예요 (파일 안에도 주석으로 적혀 있어요)
```

- `haedok-backup-key.txt`가 **개인 키**예요. 이 키가 없으면 백업을 열 수 없어요.
- 보관: 비밀번호 관리자(1Password 등)의 보안 메모에 파일 내용을 통째로 넣고, 오프라인 사본 하나(USB 등)를 따로 둬요. 저장소, GitHub Secrets, Vercel, 클라우드 드라이브 평문 폴더에는 두지 않아요. 넣은 뒤 컴퓨터의 파일은 지워요.
- 예비 키를 권해요: 같은 방법으로 키를 하나 더 만들어 다른 운영자가 보관하고, 공개 키 둘을 쉼표로 이어 적으면 어느 키로든 열 수 있어요(아래 3번).

### 2. Neon 연결 주소와 버전

- Neon 콘솔 → **Connect** → Connection pooling을 **끈** 직접 연결 주소를 복사해요. 호스트 이름에 `-pooler`가 없어야 해요(`pg_dump`는 풀러를 거치지 못해요). 앱(Vercel)의 `DATABASE_URL`은 그대로 둬요.
- 가능하면 백업 전용 읽기 역할을 만들어 그 주소를 써요(Neon SQL Editor에서). Neon에서 이 권한 부여가 되는지는 아직 확인하지 못했어요. 안 되면 앱과 같은 역할 주소를 써도 돼요.

  ```sql
  CREATE ROLE haedok_backup LOGIN PASSWORD '<긴 무작위 비밀번호>';
  GRANT pg_read_all_data TO haedok_backup;
  ```

- Neon 콘솔 → 프로젝트 **Settings**에서 Postgres 버전(16, 17 …)을 확인해요. 백업과 복원에 같은 메이저 버전의 도구를 써야 해요.

### 3. GitHub에 넣기

저장소 **Settings → Secrets and variables → Actions**에서:

| 종류 | 이름 | 값 |
|---|---|---|
| Secret | `BACKUP_DATABASE_URL` | 2번의 직접 연결 주소 |
| Variable | `BACKUP_AGE_RECIPIENT` | `age1…` 공개 키. 예비 키가 있으면 `age1…,age1…` |
| Variable | `BACKUP_PG_MAJOR` | Neon의 Postgres 메이저 버전(예: `17`). 비우면 17 |
| Variable(선택) | `BACKUP_RETENTION_DAYS` | 산출물 보관 일수. 비우면 7 |

`gh`로 해도 돼요(비밀값은 프롬프트에 붙여 넣어 셸 기록에 남지 않게):

```bash
gh secret set BACKUP_DATABASE_URL
gh variable set BACKUP_AGE_RECIPIENT --body "age1…"
gh variable set BACKUP_PG_MAJOR --body "17"
```

공개 키는 비밀이 아니라 Variable에 둬요. 개인 키는 어디에도 넣지 않아요.

### 4. 첫 실행 확인

Actions → **Backup** → **Run workflow**. 끝나면 실행 화면 아래 Artifacts에 `haedok-db-<번호>`가 생겨요. 그다음 아래 "복원 연습"을 한 번 해 봐요.

알아 둘 것: 공개 저장소에서 60일 동안 아무 활동이 없으면 GitHub가 예약 워크플로를 꺼요. 예약 실행이 실패하면 GitHub가 워크플로 파일의 cron 줄을 마지막으로 바꾼 사람에게 알림을 보내요.

## 복원

준비물: `age`, 백업과 같은 메이저 버전의 PostgreSQL 클라이언트(macOS는 `brew install postgresql@17` → `/opt/homebrew/opt/postgresql@17/bin/pg_restore`), 연습용 Docker.

`pg_restore`는 덤프를 뜬 `pg_dump`와 같거나 더 새 버전이어야 해요. `pg_dump` 17로 뜬 파일을 `pg_restore` 16에 주면 `unsupported version (1.16) in file header`로 멈춰요.

### 1. 받기

Actions → Backup → 원하는 날의 실행 → Artifacts에서 zip을 받아 풀어요. 또는:

```bash
gh run list --workflow backup.yml --limit 10
gh run download <실행 번호> -n haedok-db-<실행 번호>
```

### 2. 풀기

평문 덤프는 사용자 정보가 다 들어 있어요. 내 컴퓨터(디스크 암호화가 켜진 곳)에서만 풀고, 끝나면 지워요.

```bash
age --decrypt -i haedok-backup-key.txt -o haedok.dump haedok-20261207T183012Z.dump.age
```

### 3. 복원할 곳 만들기 — 운영 DB에 바로 덮어쓰지 않아요

- **연습·내용 확인**: 버려도 되는 로컬 Postgres. 운영 DB가 pgvector 확장을 쓰므로 pgvector 이미지를, 태그는 `BACKUP_PG_MAJOR`와 같게 해요.

  ```bash
  docker run -d --name haedok-restore -e POSTGRES_PASSWORD=restore \
    -p 127.0.0.1:55499:5432 pgvector/pgvector:pg17
  TARGET="postgresql://postgres:restore@127.0.0.1:55499/postgres"
  ```

- **실제 사고**: Neon 콘솔에서 새 브랜치(또는 새 데이터베이스)를 만들고 그 직접 연결 주소를 `TARGET`으로 써요.

### 4. 복원

```bash
pg_restore --no-owner --no-privileges --exit-on-error -d "$TARGET" haedok.dump
```

로컬 PostgreSQL 클라이언트 없이 연습할 때는 컨테이너 안의 `pg_restore`에 바로 흘려 넣어도 돼요. 이러면 평문 덤프가 디스크에 생기지 않아요(2번을 건너뛰어요). 이 저장소에서 확인한 방법이 이거예요.

```bash
age --decrypt -i haedok-backup-key.txt haedok-20261207T183012Z.dump.age \
  | docker exec -i haedok-restore pg_restore --no-owner --no-privileges --exit-on-error -U postgres -d postgres
```

Neon에 복원하다가 `COMMENT ON EXTENSION`처럼 확장 소유자 권한 오류로 멈추면 `--exit-on-error`를 빼고 다시 돌린 뒤, 끝에 나온 오류가 그런 주석·소유자 오류뿐인지 확인해요(Neon에서는 아직 해 보지 못했어요).

### 5. 확인

```bash
psql "$TARGET" -c "select version_num from alembic_version"   # uv run alembic heads 와 같아야 해요
psql "$TARGET" -c "select count(*) from users" -c "select count(*) from reading_posts" -c "select max(created_at) from reading_posts"
```

`max(created_at)`로 백업 시점이 맞는지 봐요.

### 6. 실제로 되돌릴 때

Vercel 환경 변수 `DATABASE_URL`을 새 브랜치의 **pooled** 주소(호스트에 `-pooler`)로 바꾸고 다시 배포해요. 백업 시점 이후의 가입·게시물은 없어지니, 영향을 받은 사람에게 알릴지 정해요.

### 7. 정리

```bash
rm haedok.dump haedok-backup-key.txt   # 평문 덤프와 꺼낸 키
docker rm -f haedok-restore
```

복원 연습은 처음 한 번, 그 뒤로는 분기마다 한 번 권해요.

## 이 저장소에서 확인한 것 (2026-12-07, Docker)

- 버려도 되는 Postgres 17(pgvector) 컨테이너에 `alembic upgrade head`(51개 표)와 샘플 행(한글 본문, `bytea` 아바타, 메일 기록)을 넣었어요.
- Ubuntu 24.04 컨테이너에서 워크플로와 같은 명령으로 `postgresql-client-17`(17.12)과 `age`(1.1.1)를 설치하고 `scripts/backup_db.sh`로 덤프·암호화했어요.
- 결과 파일은 age 머리말로 시작하고, 평문 표지(이메일, `PGDMP`, 본문)가 들어 있지 않았어요. 받는 사람 키 둘을 쉼표로 넣으면 둘 중 어느 개인 키로도 열렸어요.
- 새 Postgres 17 컨테이너에 `pg_restore --no-owner --no-privileges --exit-on-error`가 오류 없이 끝났고, 표 51개의 행 수, `alembic_version`, 한글 본문, `bytea`가 원본과 같았어요.
- `BACKUP_PG_MAJOR=16`으로 Postgres 16 서버에서도 같은 순서(덤프 → 암호화 → 16에 복원)를 확인했어요.
- `pg_dump`가 실패하면(틀린 비밀번호 등) 파일을 남기지 않고 실패로 끝나요. 같은 이름의 파일이 있으면 덮어쓰지 않아요.

## 확인하지 못한 것

- 실제 GitHub Actions 실행(예약, 산출물 업로드). 저장소에 올라간 뒤 Run workflow로 한 번 확인해야 해요.
- Neon에서 직접 덤프·복원: 직접 연결과 `sslmode=require`, `pg_read_all_data` 부여, 확장 주석 권한 오류 여부.
- 공개 저장소 산출물을 받을 수 있는 범위(GitHub 문서를 이번에 다시 읽지 못했어요). 그래서 늘 암호화된 파일만 올려요.
