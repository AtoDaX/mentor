# Вопросы входной диагностики

Проходим по блокам, по 2–3 вопроса за раз. Сначала отвечаешь словами (без IDE),
потом разбираем мини-задачи из соседних папок. Решений здесь нет.

## Блок 1. Go (память, конкурентность, context, ошибки)

1. Почему срез (`slice`), переданный в функцию, «меняется» после `append` у вызывающего,
   а его `len` — нет? Что при этом происходит с `cap` и когда возникает «потеря» данных?
2. В чём разница `sync.Mutex` и `sync.RWMutex`? Что произойдёт при конкурентной записи в
   обычную `map` и как это ловится во время тестов?
3. Зачем `context.Context` всегда идёт первым аргументом и что не так с вызовом
   `store.ListUsers(context.Background())` внутри обработчика запроса?
4. Мини-задача: в `workspace/diagnostic/go/main.go` найди не менее пяти проблем
   (гонка, утечка горутин, `context`, ошибки, SQL). Опиши риск и порядок исправления.

## Блок 2. Linux и сети

1. Что делает `set -euo pipefail` и почему `if [ -n $X ]` и `for f in $(ls)` опасны?
2. Чем отличаются `SIGTERM` и `SIGKILL`, что такое процесс-зомби и как посмотреть,
   какой процесс слушает порт 8080?
3. Как проходит DNS-резолвинг от приложения до ответа (`dig`, `/etc/resolv.conf`,
   `nsswitch`), и чем отличаются состояния TCP `TIME_WAIT` и `CLOSE_WAIT` в `ss -tan`?
4. Мини-задача: в `workspace/diagnostic/linux/monitor.sh` найди проблемы надёжности
   и безопасности и предложи порядок их устранения.

## Блок 3. Docker и Kubernetes

1. Чем multi-stage сборка лучше однослойной, почему `root`-пользователь и `latest` тег —
   риски, и как секрет может попасть в слой образа?
2. Как `namespaces` и `cgroups` создают иллюзию контейнера; зачем `seccomp`, AppArmor и
   сброс `capabilities`?
3. Перечисли обязательный минимум `securityContext` для пода и объясни роль
   `NetworkPolicy`, PSS и различия `Secret` и `ConfigMap`.
4. Мини-задача: в `workspace/diagnostic/docker/Dockerfile` и `deployment.yaml` найди
   проблемы и опиши риски.

## Блок 4. CI/CD и DevSecOps

1. Почему GitHub Actions рекомендуют пиннить по полному commit SHA, а не по тегу?
   Что случилось с `aquasecurity/trivy-action` в марте 2026?
2. Почему `permissions: write-all`, `pull_request_target` с checkout чужого кода и
   долгоживущие облачные ключи — опасны? Чем их заменить (OIDC, least privilege)?
3. Какую роль в пайплайне играют `Semgrep`, `govulncheck`, `Trivy`, `Gitleaks`
   и где каждый из них ставится?
4. Мини-задача: в `workspace/diagnostic/cicd/.github/workflows/build.yml` найди
   проблемы supply chain, прав токена и инъекций.
