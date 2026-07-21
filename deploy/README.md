- docker build --tag postingbot:latest --file Dockerfile .
- minikube start
- eval $(minikube -p minikube docker-env)
- kubectl config current-context
- source prod.env
- envsubst < deploy/configmap.yaml | kubectl apply -f -
kubectl create namespace trafficbot
**redis**
- kubectl create namespace trafficbot
- helm repo add bitnami https://charts.bitnami.com/bitnami
- helm install trafficbot-redis bitnami/redis -f deploy/redis/custom-values.yaml -n trafficbot --create-namespace
- helm upgrade trafficbot-redis bitnami/redis -f deploy/redis/custom-values.yaml -n trafficbot --create-namespace
- kubectl port-forward statefulset/trafficbot-redis-master 6380:6379
- redis-cli -h 127.0.0.1 -p 6380
*app*
- envsubst < deploy/configmap.yaml | kubectl apply -f - -n trafficbot
- kubectl apply --filename deploy/app/deployment.yaml -n trafficbot
- kubectl apply --filename deploy/pg_bouncer/deployment.yaml -n trafficbot
- kubectl apply --filename deploy/mongobetween/deployment.yaml -n trafficbot
- kubectl apply -f deploy/mongobetween/service.yaml -n trafficbot
- kubectl apply -f deploy/pg_bouncer/service.yaml -n trafficbot
- kubectl apply -f deploy/app/service.yaml -n trafficbot
*workers*
- envsubst < deploy/configmap.yaml | kubectl apply -f -
- kubectl apply --filename deploy/workers/beat-deployment.yaml -n trafficbot
- kubectl apply --filename deploy/workers/deployment.yaml -n trafficbot
- kubectl delete --filename deploy/workers/tasks-deployment.yaml -n trafficbot
- kubectl apply --filename deploy/workers/tasks-deployment.yaml -n trafficbot
- kubectl delete --filename deploy/workers/messages-deployment.yaml -n trafficbot
- kubectl apply --filename deploy/workers/messages-deployment.yaml -n trafficbot
- kubectl apply --filename deploy/workers/hpa.yaml -n trafficbot
*scale workers*
- kubectl scale deploy postingbot-celery --replicas=1
- kubectl scale deploy postingbot-celery --replicas=20
- kubectl scale deploy trafficbot-messages-second --replicas=4 -n trafficbot
*them proxy*
- kubectl delete configmap twemproxy-conf -n trafficbot
- kubectl create configmap twemproxy-conf --from-file=deploy/twemproxy/twemproxy.yml -n trafficbot
- kubectl apply -f deploy/twemproxy/deployment.yaml -n trafficbot
- kubectl apply -f deploy/twemproxy/service.yaml -n trafficbot
- kubectl port-forward deployment/twemproxy 6380:6380 -n trafficbot

**certs and LB**
- TBA

**delete**
- helm delete postingbot-redis

-----------------------------------
**logs for app(replace with app name)**
- kubectl get pods --output=name | grep postingbot | head -n 1 | xargs kubectl logs


**delete pod**
- kubectl get pods --output=name | grep postingbot | head -n 1 | xargs kubectl delete


**local testing**
- kubectl port-forward deployment/postingbot 8081:8081
- kubectl port-forward statefulset/trafficbot-redis-master 6380:6379

- helm uninstall postingbot-redis


**cloud**
- gcloud init
- gcloud services enable containerregistry.googleapis.com container.googleapis.com
- gcloud artifacts repositories create postingbot --repository-format=docker --location=europe-central2
- gcloud container clusters get-credentials postingbot --location europe-central2
- gcloud auth configure-docker europe-central2-docker.pkg.dev
- docker build --tag trafficbot:latest --file Dockerfile .
- docker tag trafficbot:latest europe-central2-docker.pkg.dev/PROJECT_ID/postingbot/trafficbot:latest
- gcloud auth print-access-token | docker login -u oauth2accesstoken --password-stdin https://europe-central2-docker.pkg.dev
- docker push europe-central2-docker.pkg.dev/PROJECT_ID/postingbot/trafficbot:latest
- gcloud components install gke-gcloud-auth-plugin
- gcloud container clusters get-credentials cluster-1 --zone europe-central2-c --project PROJECT_ID

- **nginx**
- kubectl apply -f deploy/nginx/cert-manager.yaml -n trafficbot 
- kubectl apply -f deploy/nginx/ingress-values.yaml -n trafficbot 

**mongobetween**
- docker build --tag postingbot:mongobetween --file Dockerfile .
- docker tag postingbot:mongobetween europe-central2-docker.pkg.dev/PROJECT_ID/postingbot/postingbot:mongobetween
- docker push europe-central2-docker.pkg.dev/PROJECT_ID/postingbot/postingbot:mongobetween
**twemproxy**
- docker build --tag postingbot:twemproxy --file Dockerfile .
- docker tag postingbot:twemproxy europe-central2-docker.pkg.dev/PROJECT_ID/postingbot/twemproxy:latest
- docker push europe-central2-docker.pkg.dev/PROJECT_ID/postingbot/twemproxy:latest


kubectl -n trafficbot get pods -o jsonpath='{.items[*].metadata.name}' | tr ' ' '\n' | grep -v 'trafficbot-redis-master-0' | xargs kubectl -n trafficbot delete pod --force
kubectl get pods -o name -n trafficbot | grep "trafficbot-messages-second" | xargs -I {} kubectl logs {} -n trafficbot

kubectl get pods -o name -n trafficbot  | xargs -I {} kubectl logs {} -n trafficbot | grep "retry"