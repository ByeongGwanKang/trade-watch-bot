# Oracle Cloud Always Free VM 배포 가이드

이 문서는 TradeWatchBot을 Oracle Cloud Always Free VM에서 24시간 실행하기 위한 운영 절차입니다. 데이터베이스는 Supabase PostgreSQL을 사용하고, 봇 프로세스는 VM의 Docker 컨테이너로 실행합니다.

## 전체 흐름

1. Oracle Cloud Always Free 계정 생성
2. Ampere A1 또는 AMD Always Free VM 생성
3. SSH 키로 VM 접속
4. Docker 설치
5. GitHub repository clone
6. VM 내부 `.env` 작성
7. `docker-compose.prod.yml`로 컨테이너 실행
8. Telegram에서 봇 명령어 테스트
9. 로그와 재시작 정책 확인

## 1. Oracle Cloud에서 VM 만들기

Oracle Cloud Console에서 Compute Instance를 생성합니다.

- Image: Ubuntu 22.04 또는 24.04
- Shape: Always Free eligible shape
- Network: 기본 VCN 사용 가능
- SSH key: 새 키를 만들거나 기존 public key 등록
- Public IP: SSH 접속을 위해 필요

Telegram polling 방식이므로 봇을 위한 inbound HTTP port는 열 필요가 없습니다. SSH 접속용 22번 포트만 필요합니다.

## 2. VM 접속

Windows PowerShell 예시:

```powershell
ssh -i C:\path\to\oracle-key.key ubuntu@<VM_PUBLIC_IP>
```

접속 사용자명은 이미지에 따라 다를 수 있습니다. Ubuntu 이미지는 보통 `ubuntu`를 사용합니다.

## 3. Docker 설치

이 저장소에는 Ubuntu 계열 VM용 Docker 설치 스크립트가 포함되어 있습니다.

```bash
git clone <YOUR_GITHUB_REPOSITORY_URL> trade-watch-bot
cd trade-watch-bot
bash scripts/setup-oracle-ubuntu.sh
```

스크립트가 `Log out and back in` 메시지를 출력하면 SSH 연결을 끊고 다시 접속합니다.

```bash
exit
ssh -i /path/to/oracle-key.key ubuntu@<VM_PUBLIC_IP>
cd trade-watch-bot
docker compose version
```

## 4. 운영 환경변수 작성

VM 내부에서 `.env.example`을 복사합니다.

```bash
cp .env.example .env
nano .env
```

운영용 핵심 값은 다음과 같습니다.

```env
TELEGRAM_BOT_TOKEN=<BotFather token>
APP_ENV=production
TZ=Asia/Seoul
DATABASE_URL=postgresql+psycopg2://postgres.<project-ref>:<database-password>@aws-<region>.pooler.supabase.com:5432/postgres?sslmode=require
MARKET_DATA_PROVIDER=toss
TOSS_API_BASE_URL=https://openapi.tossinvest.com
TOSS_CLIENT_ID=<Toss client id>
TOSS_CLIENT_SECRET=<Toss client secret>
TOSS_TOKEN_PATH=/oauth2/token
TOSS_PRICES_PATH=/api/v1/prices
TOSS_TIMEOUT_SECONDS=10
```

주의사항:

- `.env`는 절대 Git에 커밋하지 않습니다.
- Supabase는 Session pooler 연결 문자열을 권장합니다.
- Supabase pooler username은 보통 `postgres.<project-ref>` 형태입니다.
- `DATABASE_URL` 끝에 `sslmode=require`를 붙입니다.
- DB 비밀번호에 특수문자가 있으면 URL 인코딩이 필요할 수 있습니다.

## 5. 컨테이너 실행

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

상태 확인:

```bash
docker compose -f docker-compose.prod.yml ps
```

로그 확인:

```bash
docker compose -f docker-compose.prod.yml logs -f
```

정상 로그 예시:

```text
Starting TradeWatchBot
Database initialized
Telegram bot initialized and command handlers registered
APScheduler started
Starting Telegram polling
```

## 6. Telegram에서 검증

Telegram 앱에서 봇에게 명령어를 보냅니다.

```text
/start
/add US AAPL 180 160 220
/list
/report_now
```

`/report_now`가 현재가와 기준가 대비 차이율 메시지를 보내면 운영 구동이 정상입니다.

## 7. 운영 명령어

업데이트 반영:

```bash
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

재시작:

```bash
docker compose -f docker-compose.prod.yml restart bot
```

중지:

```bash
docker compose -f docker-compose.prod.yml down
```

최근 로그:

```bash
docker compose -f docker-compose.prod.yml logs --tail=100 bot
```

## 8. 재부팅 후 자동 실행

Docker 서비스는 설치 스크립트에서 자동 시작되도록 설정합니다.

```bash
sudo systemctl is-enabled docker
```

`docker-compose.prod.yml`의 `restart: unless-stopped` 정책 때문에 VM이 재부팅되어 Docker가 다시 시작되면 bot 컨테이너도 다시 올라옵니다.

## 9. 문제 해결

DB 인증 실패:

- Supabase Database password가 맞는지 확인합니다.
- Session pooler username이 `postgres.<project-ref>` 형태인지 확인합니다.
- `DATABASE_URL`에 `sslmode=require`가 있는지 확인합니다.

Toss 인증 실패:

- `MARKET_DATA_PROVIDER=toss`일 때 `TOSS_CLIENT_ID`, `TOSS_CLIENT_SECRET`이 필요합니다.
- Toss API 키는 공백이나 따옴표가 섞이지 않게 입력합니다.

Telegram polling 충돌:

- 같은 Bot Token으로 로컬 PowerShell과 Oracle VM에서 동시에 실행하지 않습니다.
- 운영 서버를 켠 뒤에는 로컬 `python -m trade_watch_bot` 실행을 종료합니다.

컨테이너가 계속 재시작됨:

```bash
docker compose -f docker-compose.prod.yml logs --tail=200 bot
```

로그에서 환경변수 누락, DB 접속 실패, Toss 인증 실패 메시지를 확인합니다.
