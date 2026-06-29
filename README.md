# 국내/해외 주식 관심종목 텔레그램 알림 봇

## 1. 프로젝트 소개

여러 Telegram 사용자가 각자 관심 종목을 등록하고, 종목별 진입가, 손절가, 익절가를 기준으로 현재가 차이를 리포트 받는 백엔드 자동화 프로젝트입니다. 국내주식과 해외주식을 함께 지원하며, 스케줄러가 하루 4회 시장별 리포트를 실행하도록 구성되어 있습니다.

이 저장소는 개인용 단일 스크립트가 아니라 멀티 유저, DB 저장, 가격 조회 인터페이스, 알림 로그, Docker 배포 구성을 갖춘 포트폴리오형 백엔드 프로젝트입니다.

## 2. 프로젝트 배경

주식 관심종목 관리는 사용자가 늘어나면 단순 메모나 개인 스크립트로 운영하기 어렵습니다. 같은 종목이라도 사용자마다 진입가와 리스크 기준이 다르고, 국내장과 미국장은 시간대와 운영 조건이 다릅니다.

이 프로젝트는 그런 요구를 서비스 구조로 풀기 위해 다음 문제를 다룹니다.

- 사용자별 관심종목과 기준가를 영속 저장
- 국내/해외 시장을 분리한 스케줄링
- 가격 조회 API 교체가 쉬운 추상화
- 중복 종목 제거로 API 호출량 최적화
- 알림 로그 기반 중복 발송 방지

## 3. 주요 기능

- Telegram 명령어 기반 사용자 등록 및 관심종목 CRUD
- `KR`, `US` 시장 지원
- 국내 종목 6자리 숫자 코드 검증
- 해외 종목 대문자 심볼 정규화
- 0보다 큰 진입가, 손절가, 익절가 검증
- 사용자별 동일 종목의 서로 다른 기준가 저장
- Mock 가격 제공자로 API 키 없이 전체 플로우 실행
- TossMarketDataProvider 기반 운영 Provider 선택 구조
- 시장별 하루 4회 리포트 스케줄
- 현재가 대비 기준가별 차이율 계산
- 가격 스냅샷과 알림 로그 저장
- 스케줄 리포트 중복 발송 방지

## 4. Telegram 명령어 사용 예시

```text
/start
/help
/add KR 005930 70000 65000 80000
/add US AAPL 180 160 220
/list
/update AAPL 185 165 230
/remove AAPL
/report_now
```

`/add` 형식:

```text
/add <market> <symbol> <entry_price> <stop_price> <target_price>
```

`/update`와 `/remove`는 사용자 자신의 활성 관심종목에서 심볼 기준으로 동작합니다.

## 5. 시스템 아키텍처

```text
Telegram User
    |
    v
python-telegram-bot handlers
    |
    v
Watchlist Service ---- SQLAlchemy ORM ---- PostgreSQL / SQLite
    |
    v
Report Service
    |
    +---- MarketDataProvider interface
    |         +---- MockMarketDataProvider
    |         +---- TossMarketDataProvider
    |
    +---- TelegramNotifier
    |
    v
notification_logs / price_snapshots
```

주요 모듈:

- `trade_watch_bot/bot.py`: Telegram 명령어 핸들러
- `trade_watch_bot/models.py`: SQLAlchemy 모델
- `trade_watch_bot/services/watchlist.py`: 사용자와 관심종목 CRUD
- `trade_watch_bot/services/reporting.py`: 가격 조회, 리포트 생성, 로그 저장
- `trade_watch_bot/providers/`: 가격 조회 Provider 계층
- `trade_watch_bot/scheduler.py`: 시장별 APScheduler 작업 등록
- `trade_watch_bot/settings.py`: `.env` 기반 설정

## 6. 데이터 흐름

1. 사용자가 `/start`로 Telegram chat을 등록합니다.
2. 사용자가 `/add`로 시장, 심볼, 진입가, 손절가, 익절가를 저장합니다.
3. APScheduler가 시장별 리포트 작업을 호출합니다.
4. ReportService가 활성 관심종목을 조회합니다.
5. `market + symbol` 기준으로 중복을 제거합니다.
6. MarketDataProvider를 통해 종목별 가격을 1회씩 조회합니다.
7. 현재가와 기준가의 차이를 `(현재가 - 기준가) / 기준가 * 100`으로 계산합니다.
8. 사용자별 메시지를 생성하고 Telegram으로 전송합니다.
9. 가격 결과는 `price_snapshots`, 알림 결과는 `notification_logs`에 저장합니다.
10. 동일 날짜, 동일 `session_type`, 동일 사용자에게 이미 성공 발송된 로그가 있으면 재발송을 건너뜁니다.

## 7. DB 구조

### users

- `id`
- `telegram_chat_id`
- `username`
- `first_name`
- `is_active`
- `created_at`
- `updated_at`

### watch_items

- `id`
- `user_id`
- `market`
- `symbol`
- `entry_price`
- `stop_price`
- `target_price`
- `is_active`
- `created_at`
- `updated_at`

`user_id + market + symbol`에 unique 제약을 둬서 사용자별 종목 기준가를 안정적으로 갱신합니다. 서로 다른 사용자는 같은 종목을 다른 기준가로 저장할 수 있습니다.

### price_snapshots

- `id`
- `market`
- `symbol`
- `current_price`
- `provider`
- `session_type`
- `status`
- `error_message`
- `captured_at`

### notification_logs

- `id`
- `user_id`
- `telegram_chat_id`
- `market`
- `session_type`
- `status`
- `message`
- `error_message`
- `deduplication_key`
- `report_date`
- `sent_at`
- `created_at`

`deduplication_key`는 스케줄 리포트의 중복 발송 방지에 사용됩니다.

## 8. 기술 스택

- Python 3.11+
- python-telegram-bot
- SQLAlchemy
- PostgreSQL, SQLite
- APScheduler
- pydantic-settings, python-dotenv
- Docker, Docker Compose
- pytest

## 9. 핵심 설계 포인트

### MarketDataProvider 추상화

`MarketDataProvider.get_price(market, symbol)` 인터페이스로 가격 조회를 분리했습니다. 리포트 생성 로직은 실제 API가 Mock인지 Toss인지 알 필요가 없습니다.

### MockProvider에서 Toss Provider로 교체 가능

기본값은 `MockMarketDataProvider`입니다. API 키 없이 `/report_now`, 스케줄 리포트, 테스트가 모두 동작합니다. 운영 환경에서는 `MARKET_DATA_PROVIDER=toss`와 Toss API 설정을 통해 `TossMarketDataProvider`로 교체할 수 있습니다.

Toss Provider는 공식 Open API 스펙에 맞춰 OAuth2 Client Credentials Grant로 access token을 발급받고, `GET /api/v1/prices?symbols=AAPL,MSFT` 응답의 `result[].lastPrice`를 현재가로 파싱합니다. 인증, 요청 구성, 응답 파싱은 분리되어 단위 테스트가 가능합니다. KIS는 검증된 구현으로 포함하지 않고 향후 확장 가능한 Provider 후보로만 문서화합니다.

### 사용자별 관심 종목 관리

Telegram chat id를 기준으로 사용자를 구분합니다. 같은 `AAPL`이라도 사용자 A는 `180/160/220`, 사용자 B는 `200/180/250`처럼 독립 기준가를 가질 수 있습니다.

### 중복 종목 제거 기반 API 호출 최적화

리포트 실행 시 사용자별로 가격을 조회하지 않습니다. 전체 활성 관심종목에서 `market + symbol`을 중복 제거한 뒤 종목당 한 번만 조회하고, 결과를 사용자별 기준가와 비교합니다.

### 시장별 스케줄링

APScheduler의 CronTrigger를 사용합니다.

- 국내 시가: `KR_OPEN`
- 국내 종가: `KR_CLOSE`
- 해외 시가: `US_OPEN`
- 해외 종가: `US_CLOSE`

국내장은 `Asia/Seoul`, 미국장은 `America/New_York` 시간대를 사용합니다. 미국장 스케줄은 현지 시간대 기준으로 등록되어 서머타임 변화에 대응하기 쉽습니다.

### 알림 로그 기반 중복 방지

스케줄 리포트는 `YYYY-MM-DD:session_type:user_id` 형태의 deduplication key를 사용합니다. 같은 사용자에게 같은 세션 리포트가 이미 성공 전송됐다면 재실행되어도 중복 발송하지 않습니다. `/report_now`는 사용자가 직접 요청하는 기능이므로 반복 실행이 가능하게 별도 key를 생성합니다.

## 10. 예외 처리 및 운영 고려사항

- 가격 조회 실패 시 설정된 횟수만큼 재시도합니다.
- 최종 실패한 가격 조회는 `price_snapshots.status = FAILED`로 저장합니다.
- Telegram 전송 실패는 `notification_logs.status = FAILED`로 저장합니다.
- 기본 휴장일 처리는 주말 스킵 구조로 시작합니다.
- 실제 휴장일 캘린더는 `MarketCalendar`를 확장해 한국거래소, NYSE 휴장일 데이터와 연결할 수 있습니다.
- Toss API 호출량을 줄이기 위해 종목별 1회 조회 구조를 유지합니다.
- 민감정보는 `.env`로만 주입하며 코드에 하드코딩하지 않습니다.
- 앱 시작 시 실행 환경, DB 종류, 선택된 `MarketDataProvider`, Scheduler job 등록 상태를 로그로 남깁니다.
- 현재 MVP는 Telegram polling 기반 백그라운드 봇이므로 별도 HTTP API나 public port를 제공하지 않습니다.

## 11. 로컬 실행 방법

PowerShell 또는 로컬 `python` 명령어 실행은 개발용입니다. 터미널을 닫거나 PC가 꺼지면 Telegram Bot과 APScheduler도 함께 종료됩니다. 24시간 운영은 Docker와 Oracle Cloud Always Free VM 배포 방식으로 실행합니다.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

`.env`에서 `TELEGRAM_BOT_TOKEN`을 실제 BotFather 토큰으로 바꾼 뒤 실행합니다.

```bash
python -m trade_watch_bot
```

앱 시작 순서:

1. `.env` 및 환경변수 로드
2. `DATABASE_URL` 기반 DB 연결 및 테이블 생성
3. Telegram Bot 초기화
4. 명령어 핸들러 등록
5. APScheduler job 4개 등록 및 시작
6. Telegram polling 실행

로컬 기본 DB는 SQLite입니다. 앱 시작 시 `Base.metadata.create_all()`로 필요한 테이블을 생성합니다. Alembic은 아직 포함하지 않았으므로 운영 마이그레이션이 필요해지면 Alembic 도입을 권장합니다.

## 12. Docker 실행 방법

```bash
cp .env.example .env
```

`.env`에 Telegram Bot Token을 입력한 뒤 실행합니다. 로컬 Docker Compose는 PostgreSQL 컨테이너를 함께 띄우고, bot 서비스는 `restart: unless-stopped`로 백그라운드 재시작 정책을 사용합니다. Telegram polling 방식이므로 별도 `ports` 노출은 없습니다.

```bash
docker compose up --build
```

백그라운드 실행:

```bash
docker compose up -d --build
```

로그 확인:

```bash
docker compose logs -f
```

종료:

```bash
docker compose down
```

Docker 컨테이너 기본 실행 명령은 다음입니다.

```dockerfile
CMD ["python", "-m", "trade_watch_bot"]
```

`.env` 파일은 Docker 이미지에 복사하지 않습니다. Compose 실행 시에는 `env_file: .env`로 주입합니다. 운영 서버에서도 `.env`는 VM 내부에만 두고 Git에 커밋하지 않습니다.

## 13. Oracle Cloud Always Free VM + Supabase 운영 배포

운영 환경은 Oracle Cloud Always Free VM에서 Docker 컨테이너를 24시간 실행하고, Supabase PostgreSQL을 `DATABASE_URL`로 연결하는 구조를 기준으로 합니다. Telegram polling 방식이므로 public HTTP endpoint나 도메인이 필요하지 않습니다.

### Supabase PostgreSQL 설정

1. Supabase에서 프로젝트를 생성합니다.
2. Project Settings -> Database -> Connection string에서 Session pooler 문자열을 확인합니다.
3. 무료/IPv4 환경에서는 direct connection보다 Shared Pooler session mode를 권장합니다.
4. SQLAlchemy에서 사용할 수 있도록 다음 형태를 권장합니다.

```text
postgresql+psycopg2://postgres.<project-ref>:<password>@aws-<region>.pooler.supabase.com:5432/postgres?sslmode=require
```

Supabase 또는 다른 호스팅 서비스가 `postgres://...` 또는 `postgresql://...` 형태를 제공해도 앱 시작 시 `postgresql+psycopg2://...`로 정규화합니다. 비밀번호에 특수문자가 있으면 URL 인코딩이 필요할 수 있습니다.

5. Oracle VM 내부 `.env`의 `DATABASE_URL`에 연결 문자열을 등록합니다.
6. 현재 프로젝트는 앱 시작 시 `create_all()`로 초기 테이블을 생성합니다. 운영 데이터가 쌓인 이후 스키마 변경이 필요해지면 Alembic migration을 도입하는 것이 좋습니다.

### Oracle VM 배포 절차

자세한 순서는 `docs/oracle-cloud-always-free.md`를 참고합니다.

1. Oracle Cloud에서 Always Free VM을 생성합니다.
2. VM에 SSH로 접속합니다.
3. Docker와 Docker Compose plugin을 설치합니다.
4. GitHub repository를 clone합니다.
5. `.env.example`을 `.env`로 복사하고 실제 secret을 입력합니다.
6. 운영용 Compose 파일로 봇 컨테이너를 실행합니다.

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

7. 로그를 확인합니다.

```bash
docker compose -f docker-compose.prod.yml logs -f
```

정상 시작 시 다음 로그를 확인합니다.

```text
Starting TradeWatchBot
Database initialized
Telegram bot initialized and command handlers registered
Registered scheduler job
APScheduler started
Starting Telegram polling
```

8. Telegram에서 `/start`, `/list`, `/report_now`로 봇 동작을 확인합니다.

현재 MVP는 webhook이 아니라 polling 방식입니다. 따라서 public HTTP endpoint가 필수는 아닙니다. VM 방화벽에서 봇용 inbound port를 열 필요도 없습니다. SSH 접속용 22번 포트만 관리하면 됩니다.

### 24시간 동작 구조

- Telegram Bot 프로세스와 APScheduler가 같은 앱 프로세스 안에서 24시간 실행됩니다.
- APScheduler는 앱 시작 시 국내 시가, 국내 종가, 해외 시가, 해외 종가 job을 등록합니다.
- 주식 가격 API는 24시간 계속 호출하지 않고 하루 4회 리포트 job 실행 시점에만 호출합니다.
- Docker Compose의 `restart: unless-stopped` 정책이 컨테이너 재시작을 담당합니다.
- VM 재부팅 후에도 Docker 서비스가 자동 시작되도록 설정합니다.
- Always Free VM은 포트폴리오/개인 사용 기준입니다. 대규모 사용자나 고빈도 알림이 필요하면 유료 인프라, worker 분리, 큐 기반 처리를 검토해야 합니다.

## 14. 환경변수 설정

필수:

- `TELEGRAM_BOT_TOKEN`
- `DATABASE_URL`
- `APP_ENV`
- `TZ`
- `MARKET_DATA_PROVIDER`: `mock` 또는 `toss`

선택:

- `KR_MARKET_TIMEZONE`
- `US_MARKET_TIMEZONE`
- `KR_OPEN_HOUR`, `KR_OPEN_MINUTE`
- `KR_CLOSE_HOUR`, `KR_CLOSE_MINUTE`
- `US_OPEN_HOUR`, `US_OPEN_MINUTE`
- `US_CLOSE_HOUR`, `US_CLOSE_MINUTE`
- `PRICE_RETRY_ATTEMPTS`
- `PRICE_RETRY_DELAY_SECONDS`
- `TOSS_API_BASE_URL`
- `TOSS_CLIENT_ID`
- `TOSS_CLIENT_SECRET`
- `TOSS_TOKEN_PATH`
- `TOSS_PRICES_PATH`
- `TOSS_TIMEOUT_SECONDS`

실제 Toss API `client_id`, `client_secret`과 Telegram 토큰은 `.env.example`에 넣지 말고 로컬 `.env` 또는 배포 환경의 secret manager에만 저장해야 합니다.

예시:

```env
TELEGRAM_BOT_TOKEN=
DATABASE_URL=
MARKET_DATA_PROVIDER=mock
APP_ENV=development
TZ=Asia/Seoul
```

Toss 운영 Provider 사용 예시:

```env
MARKET_DATA_PROVIDER=toss
TOSS_API_BASE_URL=https://openapi.tossinvest.com
TOSS_CLIENT_ID=
TOSS_CLIENT_SECRET=
TOSS_TOKEN_PATH=/oauth2/token
TOSS_PRICES_PATH=/api/v1/prices
```

## 15. 테스트 방법

```bash
pytest
```

테스트 범위:

- 시장/심볼/가격 검증
- 사용자별 동일 종목의 서로 다른 기준가 저장
- 관심종목 제거와 수정
- 중복 종목 제거 기반 가격 조회
- 가격 스냅샷 저장
- 알림 로그 저장과 중복 발송 방지
- `/report_now` 반복 실행 가능성
- 시장별 4개 스케줄 작업 등록
- 필수 Telegram 명령어 등록
- 환경변수 누락 시 명확한 오류 처리
- PostgreSQL URL 정규화

## 16. 한계 및 개선 방향

- Toss API endpoint와 인증 방식은 운영 환경의 계약에 맞춰 `.env`로 주입해야 합니다.
- KIS는 현재 구현 완료 Provider가 아니며, 향후 별도 검증 후 Provider 후보로 추가할 수 있습니다.
- 실제 휴장일 처리는 주말 스킵까지만 기본 제공하며, 공식 휴장일 캘린더 연동이 필요합니다.
- DB 마이그레이션 도구는 포함하지 않았습니다. 운영 배포에서는 Alembic 도입을 권장합니다.
- Telegram 전송은 Bot API HTTP 호출로 구현되어 있습니다. 대규모 사용자를 고려하면 rate limit과 큐 기반 발송을 추가할 수 있습니다.
- 종목명은 MockProvider의 일부 심볼만 실제 이름을 사용합니다. 실제 Provider에서는 API 응답의 종목명을 매핑해야 합니다.
- 가격 알림 조건은 현재 리포트 중심입니다. 추후 기준가 도달 이벤트 알림, 변동률 임계값 알림, 사용자별 알림 시간 설정을 추가할 수 있습니다.
- WebSocket 기반 기준가 도달 이벤트 알림은 이번 MVP 범위가 아닙니다.
- Redis/Celery 기반 작업 큐, worker 분리, health check endpoint, 모니터링/알림 시스템은 향후 개선 방향입니다.

## 17. 투자 추천이 아니라는 고지

이 프로젝트는 관심종목 모니터링과 포트폴리오용 백엔드 구현 예시입니다. 제공되는 가격, 계산 결과, 상태 요약은 투자 추천이나 매매 신호가 아니며, 실제 투자 판단과 책임은 사용자 본인에게 있습니다.
