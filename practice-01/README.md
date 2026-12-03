# Практическая работа № 1. Git. Организация проекта

## Какие навыки освоены

- Клонирование репозитория с GitHub, настройка связи между `main` и `origin/main`, получение и отправка изменений.
- Подготовка файлов к коммиту, создание рабочих веток и слияние в режимах fast-forward и `--no-ff`.
- Ручное разрешение конфликта и анализ графа коммитов.

## Ход работы

### 1. Клонирование и начальный коммит

Создал пустой публичный репозиторий на GitHub и клонировал его. В ветке `main` создал `main.py` с выводом `Hello, World!`, `README.md` с заголовком `Project Name` и пустой файл `docs/info.txt`. Добавил их в индекс и зафиксировал начальную структуру проекта.

```bash
git clone https://github.com/linchik90xz/zpo-practical-works.git
cd zpo-practical-works
git add main.py README.md docs/info.txt
git commit -m "feat: initial project structure added"
```

### 2. Ветка с персональным приветствием

В ветке `feature/add_greeting` добавил параметр `name` в функцию `main` и передал ей имя `Student`. После коммита вернулся в `main`, выполнил слияние и удалил рабочую ветку. У `main` не появилось собственных коммитов после ответвления, поэтому Git выполнил fast-forward. При запуске программа вывела `Hello, Student!`.

```bash
git checkout -b feature/add_greeting
git add main.py
git commit -m "feat: add personalized greeting function"
git checkout main
git merge feature/add_greeting
git branch -d feature/add_greeting
python3 main.py
```

### 3. Первая отправка на GitHub

Поскольку репозиторий был пустым, первым вызовом `git push` создал на GitHub ветку `main` и настроил её отслеживание. Следующий `git pull` подтвердил, что локальная ветка актуальна. Открыл на GitHub [состояние проекта после первого push](https://github.com/linchik90xz/zpo-practical-works/tree/d53a95701d1e2ca408eb76bab6b985488e4393b5).

```bash
git push -u origin main
git pull --ff-only origin main
```

### 4. Разрешение конфликта в README

В ветке `hotfix/readme_update` заменил заголовок на `Super Project v2.0`. В ветке `main` ту же строку заменил на `Super Project v1.9`. При слиянии Git отметил конфликт. Оставил вариант `Super Project v2.0`, удалил маркеры конфликта, добавил исправленный файл в индекс и завершил слияние.

![Конфликт в README.md и коммит после исправления](screenshots/01-readme-conflict.png)

### 5. Самостоятельное задание с config.ini

Создал ветку `feature/config` и добавил [config.ini](project/config.ini). После коммита вернулся в `main` и выполнил слияние с `--no-ff`. В истории появился коммит с двумя родителями. Затем удалил ветку `feature/config`.

```ini
[SETTINGS]
debug = True
language = ru
```

```bash
git checkout -b feature/config
git add config.ini
git commit -m "chore: add config file"
git checkout main
git merge --no-ff feature/config
git branch -d feature/config
```

### 6. История и итоговая отправка

Посмотрел историю командой `git log --oneline --graph --all`. Первые три хеша сверху на момент выполнения задания — `18ba229`, `beda3c8` и `2e9b4ef`. Выполнил `git push origin main` и проверил, что вершина [ветки после выполнения заданий](https://github.com/linchik90xz/zpo-practical-works/tree/18ba22928639d13af0d1f7315b4fccc34c4a89b5) совпала с локальным коммитом. Итоговые файлы для запуска собраны в папке [project](project/).

![Граф коммитов, совпадение main и origin/main и результат запуска Python](screenshots/02-git-history.png)

## Контрольные вопросы

1. **Чем отличаются `git merge` и `git rebase`?** `merge` объединяет изменения веток и сохраняет хеши существующих коммитов. `rebase` переносит коммиты на новую базу и при переносе создаёт их версии с новыми хешами. [Документация Git о merge](https://git-scm.com/docs/git-merge), [документация Git о rebase](https://git-scm.com/docs/git-rebase).
2. **Зачем нужен `--no-ff`?** При интеграции новых коммитов опция создаёт коммит слияния даже тогда, когда возможен fast-forward. При настройках по умолчанию, если текущая ветка является предком присоединяемой, Git просто перемещает указатель. Если ветки разошлись, обычное слияние создаёт коммит с двумя родителями.
3. **Что делать при отказе `non-fast-forward` во время `git push`?** Зафиксировать или временно отложить незавершённые изменения, выполнить `git fetch origin` и посмотреть расхождение через `git log --oneline --left-right HEAD...origin/main`. Затем выполнить `git merge origin/main`. При конфликте исправить файлы, добавить их через `git add` и завершить слияние через `git commit`. После проверки повторить `git push origin main`. [Документация Git о push](https://git-scm.com/docs/git-push).
4. **Что такое индекс и зачем `git add` для отслеживаемого файла?** Индекс содержит версии файлов, которые войдут в следующий коммит. `git add` обновляет в индексе версию файла из рабочей папки. Если после этого файл изменился снова, для коммита свежих правок нужно повторить `git add`. [Документация Git о git add](https://git-scm.com/docs/git-add).
5. **Как отменить изменения вне индекса?** Команда `git restore -- имя_файла` восстановит рабочую копию отслеживаемого файла из индекса и отбросит правки, которые ещё не были добавлены в индекс. [Документация Git о restore](https://git-scm.com/docs/git-restore).
6. **Как посмотреть изменённые файлы до коммита?** `git status --short` показывает подготовленные, неподготовленные и новые файлы. `git diff --name-only` перечисляет изменённые отслеживаемые файлы с правками вне индекса, а `git diff --cached --name-only` показывает файлы, уже подготовленные к коммиту. [Документация Git о status](https://git-scm.com/docs/git-status).
