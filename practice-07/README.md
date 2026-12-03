# Практическая работа № 7. Kubernetes

## Какие навыки освоены

- Запуск Minikube с Docker-драйвером, загрузка локального образа и развёртывание API через Deployment.
- Настройка NodePort, Ingress и ConfigMap. Передача пароля PostgreSQL из Secret.
- Диагностика и масштабирование pod’ов, хранение данных PostgreSQL в PVC.

## Ход работы

1. На существующей Linux-ВМ запустил отдельный профиль Minikube с Docker-драйвером, 2 CPU и 4 ГиБ памяти. Собрал [образ FastAPI](Dockerfile) на ВМ и передал его в кластер через `minikube image load`.
2. Развернул две реплики FastAPI. В [манифесте приложения](k8s/app.yaml) объявил HTTP-пробы, лимиты ресурсов, NodePort и Ingress. Передал версию приложения из ConfigMap через `envFrom` и вернул её в `GET /version`.
3. Развернул [PostgreSQL как StatefulSet](k8s/postgres.yaml) со своим томом. SQL-схема загружается при первичной инициализации базы. Пароль для приложения и базы передаётся через Kubernetes Secret, созданный на ВМ.
4. Проверил приложение через NodePort и маршрутизацию через Ingress для `fastapi.test`. Масштабировал Deployment до трёх реплик и проверил сохранность тестовой записи после пересоздания pod’а PostgreSQL.

## Результаты проверки

- Minikube v1.39.0 запустил Kubernetes v1.37.0. NodePort вернул `{"status":"healthy"}`, а Ingress на хосте `fastapi.test` вернул `{"version":"1.0.0"}`.
- У Deployment были готовы сначала две реплики, а после масштабирования — три. Проверил состояние pod’а через `kubectl describe`, ответ на пробу через `kubectl logs`, версию Python через `kubectl exec` и метрики через `kubectl top pods`.
- PVC PostgreSQL перешёл в состояние `Bound`. После удаления `postgres-0` StatefulSet создал pod с новым UID. Повторный GET через Ingress вернул ранее записанный товар.
- Kubernetes Dashboard вернул HTML-страницу через внутренний API-прокси.

![Minikube, PVC, проверка NodePort и Ingress](screenshots/01-deployment.png)

![Три реплики, сохранение записи PostgreSQL и диагностика](screenshots/02-verification.png)

## Как запустить учебный стенд

Из каталога работы на Linux с Minikube, Docker и kubectl запустите отдельный профиль. Конвейер ниже передаёт случайное значение напрямую в Secret через stdin. Команду создания Secret выполняйте один раз для нового стенда.

```bash
minikube start -p zpo-k8s --driver=docker --memory=4096 --cpus=2
minikube -p zpo-k8s addons enable ingress
minikube -p zpo-k8s addons enable metrics-server
docker build -t fastapi-k8s:v1 .
minikube -p zpo-k8s image load fastapi-k8s:v1
openssl rand -hex 24 | tr -d '\n' |
  kubectl --context zpo-k8s create secret generic postgres-auth \
    --from-file=POSTGRES_PASSWORD=/dev/stdin
kubectl --context zpo-k8s apply -f k8s/postgres.yaml
kubectl --context zpo-k8s rollout status statefulset/postgres --timeout=180s
kubectl --context zpo-k8s -n ingress-nginx rollout status deployment/ingress-nginx-controller --timeout=180s
kubectl --context zpo-k8s apply -f k8s/app.yaml
kubectl --context zpo-k8s rollout status deployment/fastapi-deployment --timeout=180s
```

Проверка с Linux-хоста учебного кластера:

```bash
node_ip=$(minikube -p zpo-k8s ip)
curl -fsS "http://${node_ip}:30080/health"
curl -fsS -H 'Host: fastapi.test' "http://${node_ip}/version"
```

Аддон Ingress NGINX используется для воспроизведения методички внутри изолированного учебного стенда. Поддержка контроллера завершилась в марте 2026 года. [Объявление Kubernetes](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/).

## Остановка стенда

Чтобы остановить учебный кластер и сохранить его состояние, выполните `minikube stop -p zpo-k8s`. Команда `minikube delete -p zpo-k8s` удаляет профиль и его локальное хранилище.

## Контрольные вопросы

1. **Для чего нужен Minikube?** Он создаёт учебный Kubernetes-кластер для локальных опытов. В этой работе кластер одноузловой. В production обычно отдельно проектируют отказоустойчивость, доступ, наблюдаемость и резервное копирование.
2. **Чем отличаются Deployment, StatefulSet и DaemonSet?** Deployment управляет взаимозаменяемыми репликами, StatefulSet даёт стабильные имена и отдельные тома, DaemonSet размещает копию pod’а на каждом подходящем узле.
3. **Какие бывают Service?** ClusterIP предоставляет внутренний адрес. NodePort открывает выделенный порт узла. LoadBalancer запрашивает внешний балансировщик у инфраструктуры. ExternalName сопоставляет имя сервиса с DNS-именем.
4. **Зачем `imagePullPolicy: Never`?** Это указывает использовать образ, уже загруженный на узел. Если образа там нет, pod не запустится.
5. **Как масштабировать приложение?** Указать `replicas` в манифесте или вызвать `kubectl scale deployment fastapi-deployment --replicas=3`. Для автоматического изменения числа реплик можно использовать HPA при наличии метрик.
6. **Как диагностировать CrashLoopBackOff?** Проверить события через `kubectl describe pod`, посмотреть `kubectl logs --previous` и проверить код выхода, пробы, настройки контейнера и доступность зависимостей.
7. **Что делает Ingress?** Ingress описывает маршрутизацию HTTP по хостам и путям. Правила исполняет Ingress-контроллер. Service типа LoadBalancer обеспечивает внешний сетевой вход к сервису.
8. **Как сохранить данные после удаления pod’а?** Подключить PersistentVolumeClaim к каталогу данных. PostgreSQL использует PVC, создаваемый StatefulSet. Сохранность при потере всего узла зависит от хранилища и резервных копий.
