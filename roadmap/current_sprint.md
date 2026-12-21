# Спринт R1 — «Среда и хвосты http-api» (21 дек – 4 янв, ориентир)

> Первый спринт MVP. Без жёстких дат: делим на 2 недели, буфер — новогодние дни.
> Текущий репозиторий: `AtoDaX/http-api` (Go 1.27, `pgx/v5`, `net/http`, `slog`,
> graceful shutdown, миграции 000001–000004 уже есть).

## Цель

Привести среду в рабочее состояние и закрыть хвосты сервиса, чтобы в R2 уверенно войти
в auth/RBAC. Тип этапа: **дорожка обучения** (код пишешь ты, решения — по запросу).

## A. Среда (сначала!)

- Включить Docker Desktop и интеграцию с WSL2 (сейчас `docker` из WSL недоступен).
- Проверить `docker compose up -d` в `http-api` и `psql`-подключение.
- Проверить `.devcontainer` (Rebuild Container) — уже починен.
- По желанию: поднять лимит RAM WSL (`.wslconfig`).

## B. Хвосты `http-api` (репозиторий проекта)

1. **Баг `stock`.** Запросы `List`, `GetByID`, `Update` не выбирают колонку `stock`,
   поэтому в ответах `Stock` всегда `0`. Найти, объяснить риск и починить (design review).
2. **Транзакционная покупка.** Реализовать операцию покупки через `pgx.Tx`
   (`BeginTx` + `defer tx.Rollback(ctx)`), с `SELECT ... FOR UPDATE` против гонки,
   запись в `purchases`. Проверить поведение при параллельных запросах.
3. **Права БД.** Завести роль `app_user` с минимальными правами вместо `postgres`;
   перевести сервис на неё.
4. **Makefile:** `up`, `down`, `migrate-up`, `migrate-down`, `backup` (`pg_dump`/`pg_restore`).

*Источники:* Espino гл. 6–7; Брикман гл. 9; Харшани #78; PortSwigger → SQLi.

## C. Пробелы Go (по диагностике)

- `context`: `WithTimeout`, брать `r.Context()`, `signal.NotifyContext`; не подменять на `Background()`.
- `*sql.Rows`/pgx: `Close()` вне цикла, проверять `Err()` и ошибки `Scan`.
- Синхронизация: `sync.WaitGroup`; `RWMutex` там, где чтений больше.
- Перед каждым коммитом: `go vet ./...` и `go test -race ./...`.

*Источники:* Боднер гл. 9, 13–14; Cutajar гл. 6, 11; Харшани #58–62.

## D. Linux и Bash

- `set -euo pipefail` (разобрать каждый флаг), обязательное квотирование переменных.
- Безопасные деструктивные операции (не `rm -rf` по пустой переменной), `find … -delete`.
- `ps`, `ss -tulpn`, `lsof -i :8080`; наблюдение `TIME_WAIT`/`CLOSE_WAIT`.
- Практика: переписать `workspace/diagnostic/linux/monitor.sh` безопасно (в новом файле).

## Definition of Done

- [ ] Docker и compose работают из WSL; сервис поднимается.
- [ ] Баг `stock` исправлен, есть объяснение причины.
- [ ] Транзакционная покупка с `FOR UPDATE` реализована и проверена.
- [ ] Сервис ходит в БД под `app_user`; `Makefile` с миграциями и бэкапом.
- [ ] `go vet ./...` и `go test -race ./...` зелёные.
- [ ] Безопасный Bash-скрипт мониторинга.

## Блиц-вопросы (в конце спринта)

1. Зачем `defer tx.Rollback(ctx)` после `BeginTx`, если мы вызываем `Commit`?
2. Как `SELECT ... FOR UPDATE` защищает от TOCTOU в сценарии покупки?
3. Чем `context.WithTimeout` отличается от `WithCancel` и кто вызывает `cancel()`?
