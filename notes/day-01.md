# День 01 — 2026-12-21

## Тема: настройка среды, каталог библиотеки, входная диагностика, пересборка плана

### Что сделано
- Починен `.devcontainer/devcontainer.json` (валидный образ, Go/Python-фичи, postCreate).
- Написан сканер `library_index/scan_books.py`; сгенерирован `library_index/catalog.md`
  (15 файлов, 327 глав, теги `[BASE]/[UPDATE]/[SKIP]`) и `library_index/chapter_map.json`.
- Проведена входная диагностика по 4 блокам; материалы — в `workspace/diagnostic/`.
- Заполнены `roadmap/skills_assessment.md`, `roadmap/memory_log.md`.
- Пересобран `roadmap/master_plan.md` (редакция 3, под дедлайн ВКР) и `roadmap/current_sprint.md` (R1).

### Ключевая теория дня
- **Теги библиотеки:** `[BASE]` — читать сплошняком; `[UPDATE]` — со сверкой на стек 2026;
  `[SKIP]` — академическое/мёртвое (Docker Swarm, Promtail и т.п.).
- **Актуализация 2026:** Promtail EOL → Grafana Alloy; контейнер = namespaces (что видим)
  + cgroups (сколько можно); секреты — не в `ENV`/слоях, а через BuildKit/OIDC.
- **План:** якоря `MVP` 31.03, `Диплом` 15.04; инфраструктура — `kind` в WSL2.

### Пробелы (подробно — в `roadmap/memory_log.md`)
- Go: `context` (отмена/дедлайн), работа с `*sql.Rows`, `WaitGroup`.
- Linux/Bash: строгий режим, квотирование, безопасные деструктивные операции, TCP-состояния.
- Docker/K8s: multi-stage, non-root, namespaces/cgroups, K8s-hardening.
- CI/CD и DevSecOps: нулевой старт (supply chain, сканеры, OIDC).

### Состояние проекта `http-api`
Готово: CRUD, `pgxpool`, миграции, `slog`, graceful shutdown. Нет: транзакций, auth, тестов,
Dockerfile, CI. Баг: `stock` не выбирается в `List`/`GetByID`/`Update`.

### Следующий шаг (завтра утром)
1. Включить Docker Desktop + WSL-интеграцию; проверить `docker compose up -d`.
2. Спринт R1, блок B: Design Review по багу `stock` и транзакционной покупке (`FOR UPDATE`).
