# Kubernetes házi feladat - Többkomponensű webalkalmazás (`u0lupw`)

Ez a repó a Kubernetes házi feladathoz készült kétrétegű alkalmazást tartalmazza. Az alapja egy Nginx frontend és egy Python (Flask + Gunicorn) backend, melléjük került egy ConfigMap-ből vezérelhető terhelésgenerátor, HPA (Horizontal Pod Autoscaler), a végén pedig az egész be lett csomagolva egy Helm chartba.

- Neptun kód / namespace: `u0lupw`
- Docker Hub image: `ago012/python-homework` (`1.0` és `2.0`)
- Backend Service port (`RandomPort-1`): `8085` (`ClusterIP`)
- Frontend NodePort (`RandomPort-2`): `31742` (`NodePort`)
- Helm chart: `u0lupwhw` (`helm/u0lupwhw/`)

## 1. Az alkalmazás áttekintése

Három Deployment fut a `u0lupw` namespace-ben:

- **Nginx frontend (`nginx-frontend`):** A hivatalos `nginx:1.27-alpine` image-et használja. Az `index.html` és az `nginx.conf` is a `nginx-config` ConfigMap-ből van becsatolva, így nem kellett hozzá saját image-et buildelni. A `/` alatt adja vissza az oldalt, az `/api/message`, `/api/info`, `/api/compute` és `/health` hívásokat pedig Kubernetes DNS-en keresztül továbbítja a backend Service-nek (`python-backend.u0lupw.svc.cluster.local:8085`). A `helm uninstall` utáni azonnali újratelepítésnél belefutottam abba, hogy az Nginx még a régi, törölt Service IP-t cache-elte és timeoutolt, ezért került bele a `kube-dns` resolver 5 másodperces érvényességgel.
- **Python backend (`python-backend`):** Flask alkalmazás Gunicorn mögött (2 worker, 4 thread) az `5000`-es porton. 2 replikával indul, innen skálázza a `python-hpa` 2 és 5 között. A 4 végpont:
  - `GET /api/message` - visszaad egy egyszerű JSON üzenetet.
  - `GET /api/info` - visszaadja a konténer hostname-jét és a verziót, ezen látszik, hogy több pod között oszlanak el a kérések.
  - `GET /api/compute?seconds=N` - prímszámokat keres `N` másodpercig (0.1 és 15 másodperc közé korlátozva), és visszaadja a hostname-et, a futási időt és a találatok számát.
  - `GET /health` - HTTP 200-at ad a readiness és liveness probe-oknak.
- **Terhelésgenerátor (`python-load-generator`):** Ugyanazt a Docker image-et használja, mint a backend, csak `APP_MODE=load-generator` változóval. A beállításait (`BACKEND_URL`, `REQUEST_INTERVAL`, `COMPUTE_DURATION`, `CONCURRENT_REQUESTS`) a `load-generator-config` ConfigMap-ből kapja `envFrom`-mal. `requests` és `ThreadPoolExecutor` segítségével küld párhuzamos kéréseket az `/api/compute`-ra, és kiírja a logba az eredményeket meg az esetleges hibákat is.

### Miért saját helyi klaszteren futtattam?

Először az egyetemi klaszterre (`130.127.132.222`) másoltam fel a fájlokat a `/home/kube/u0lupw` mappába, és ott próbáltam elindítani a manifesteket. Viszont mind a négy worker node (`node-1`-től `node-4`-ig) 99%-on volt CPU requestekkel (350-440%-os limittel), így több mint 10 perc után is mind a 4 pod `Pending` maradt `Insufficient cpu` hibával:

```text
NAME                                     READY   STATUS    RESTARTS   AGE
nginx-frontend-5ff7697b8d-7vfh7          0/1     Pending   0          10m
python-backend-c48548c77-h7zrk           0/1     Pending   0          10m
python-backend-c48548c77-lggg9           0/1     Pending   0          10m
python-load-generator-55f5fb4c5c-cg5h9   0/1     Pending   0          10m

node-1:  cpu 7961m (99%) 28750m (359%)
node-2:  cpu 3970m (99%) 17600m (440%)
node-3:  cpu 7991m (99%) 28050m (350%)
node-4:  cpu 3987m (99%) 15850m (396%)
```

Nem akartam taint toleration-nel a közös `master` node-ra ráengedni a CPU-terhelést, a feladatkiírás 10.3-as pontja pedig kifejezetten engedi a saját klasztert (*"Alternatively, you may use your own K8s cluster."*). Ezért a beragadt `u0lupw` namespace-t töröltem a közös klaszterről (a fájlok és ez a README viszont fenn vannak a `/home/kube/u0lupw` mappában), és a saját gépemen csináltam egy helyi `kind` klasztert:
- telepítettem a `~/.local/bin`-be a `kind` (v0.25.0), `kubectl` (v1.38.0) és `helm` (v3.16.3) binárisokat,
- létrehoztam egy 1 node-os Kubernetes v1.31.2 klasztert (`kind-u0lupw-hw`), ahol a `31742`-es port ki van vezetve `localhost:31742`-re,
- feltettem rá a `metrics-server`-t, hogy a `kubectl top` és a HPA is rendesen működjön.

## 2. Architektúra

```mermaid
flowchart TB
    Client["Böngésző / curl<br/>http://localhost:31742"]

    subgraph NS["Namespace: u0lupw"]
        NginxSvc["nginx-frontend Service<br/>NodePort 80:31742"]
        NginxCM["nginx-config<br/>ConfigMap"]
        NginxPod["nginx-frontend<br/>1 replika"]

        PySvc["python-backend Service<br/>ClusterIP 8085 -> 5000"]
        PyDep["python-backend<br/>2-5 replika (APP_MODE=server)"]
        HPA["python-hpa<br/>CPU cél: 50%"]

        LoadCM["load-generator-config<br/>ConfigMap"]
        LoadDep["python-load-generator<br/>1 replika (APP_MODE=load-generator)"]
    end

    Client --> NginxSvc --> NginxPod
    NginxCM -.-> NginxPod
    NginxPod --> PySvc
    LoadCM -.-> LoadDep --> PySvc
    PySvc --> PyDep
    HPA -.-> PyDep
```

### Mappaszerkezet

```text
kubernetes-homework-u0lupw/
├── python-app/
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── nginx/
│   ├── index.html
│   └── nginx.conf
├── k8s/
│   ├── namespace.yaml
│   ├── python-deployment.yaml
│   ├── python-service.yaml
│   ├── python-hpa.yaml
│   ├── nginx-configmap.yaml
│   ├── nginx-deployment.yaml
│   ├── nginx-service.yaml
│   ├── load-generator-configmap.yaml
│   └── load-generator-deployment.yaml
├── helm/
│   └── u0lupwhw/
│       ├── Chart.yaml
│       ├── values.yaml
│       ├── README.md
│       └── templates/
│           ├── python-deployment.yaml
│           ├── python-service.yaml
│           ├── python-hpa.yaml
│           ├── nginx-deployment.yaml
│           ├── nginx-service.yaml
│           ├── nginx-configmap.yaml
│           ├── load-generator-deployment.yaml
│           └── load-generator-configmap.yaml
├── screenshots/
│   ├── getMessage.png
│   ├── getBackendInfo.png
│   ├── runCompute.png
│   └── checkHealth.png
├── deploy.sh
├── .gitignore
└── README.md
```

*Elnevezésről röviden:* a `helm lint` miatt a chart nevének kisbetűsnek kell lennie és meg kell egyeznie a mappa nevével, ezért lett `YourNeptunCodeHW` helyett `u0lupwhw` a `helm/u0lupwhw/` mappában. A kiírásban pár táblázatnál bent maradt a `webapp` namespace, de a 10.3-as rész alapján végig a `u0lupw`-t használtam.

## 3. Docker image létrehozása

A backend és a terhelésgenerátor is ugyanabból a `python-app/Dockerfile`-ból készül (`python:3.11-slim`). A `CMD` induláskor megnézi az `APP_MODE` értékét:
- `server` módban elindítja a Gunicornt (`--workers 2 --threads 4 --bind 0.0.0.0:5000 --timeout 30`). A 2 worker azért jó, mert így a `/health` akkor sem akad meg, ha az egyik worker épp prímeket számol.
- `load-generator` módban simán elindítja a `python app.py`-t.

Build és push parancsok (`1.0` és a 8.2-es frissítéshez használt `2.0`):

```bash
# 1.0
docker build -t ago012/python-homework:1.0 ./python-app
docker push ago012/python-homework:1.0

# 2.0 (az /api/message szövege "Hello from Python v2.0!", az APP_VERSION pedig 2.0 lett)
docker build -t ago012/python-homework:2.0 ./python-app
docker push ago012/python-homework:2.0
```

A Docker Hubra feltöltött digestek:
- `ago012/python-homework:1.0`: `sha256:2dc981a7b584e515acbbe2aadd2449b5c6e62bd076c141d5b82d0f06cdbed9fd`
- `ago012/python-homework:2.0`: `sha256:aef42d10deee2048c967e64c1fe013e03716d794fb96cafc9b0b92613a935e02`

## 4. Kubernetes telepítés

### Helyi `kind` klaszter

`kind-config.yaml`:

```yaml
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
name: u0lupw-hw
nodes:
  - role: control-plane
    extraPortMappings:
      - containerPort: 31742
        hostPort: 31742
        protocol: TCP
```

Klaszter létrehozása és `metrics-server` telepítése (a `kind` miatt kell a `--kubelet-insecure-tls`):

```bash
kind create cluster --config /tmp/kind-config.yaml

kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deployment metrics-server -n kube-system \
  --type='json' \
  -p='[{"op": "add", "path": "/spec/template/spec/containers/0/args/-", "value": "--kubelet-insecure-tls"}]'
```

### Telepítés nyers manifestekkel

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/
kubectl get all,cm,hpa -n u0lupw
```

A Helm telepítés előtt így töröltem a nyers erőforrásokat:

```bash
kubectl delete ns u0lupw
```

## 5. Terhelésgenerálás

A terhelésgenerátor a `load-generator-config` ConfigMap-ből kapja a környezeti változókat (`envFrom`):

| Paraméter | Mit csinál | Kezdőérték |
|---|---|---|
| `BACKEND_URL` | Backend Service címe | `http://python-backend:8085` |
| `REQUEST_INTERVAL` | Várakozás két kör (batch) között (mp) | `1` |
| `COMPUTE_DURATION` | `/api/compute?seconds=` értéke (mp) | `5` |
| `CONCURRENT_REQUESTS` | Hány kérés menjen egyszerre egy körben | `3` |

Mivel a környezeti változók nem frissülnek maguktól a már futó podban, ConfigMap módosítás után újra kell indítani a Deploymentet:

```bash
kubectl rollout restart deployment/python-load-generator -n u0lupw
```

A Helm chartban a Pod-sablonokra tettem egy `checksum/config` annotációt (a load generatorra és az Nginxre is), így `helm upgrade`-nél magától újraindulnak, ha változik a ConfigMap.

### Kipróbált terhelések

| Teszt | `REQUEST_INTERVAL` | `COMPUTE_DURATION` | `CONCURRENT_REQUESTS` | Mi történt |
|---|---:|---:|---:|---|
| Alacsony | `15` | `1` | `1` | `1%-15%` CPU, a HPA visszament és maradt 2 replikán. |
| Közepes | `6` | `2` | `1` | Az aktív backend podok `77m-101m` CPU-ra mentek fel (`36%/50%` 4 replikánál). |
| Alapértelmezett | `1` | `5` | `3` | `284%/50%` CPU, a HPA 2 -> 4 -> 5 replikára skálázott. |
| Nagy | `1` | `10` | `10` | Mind az 5 pod `438m-459m` CPU-n ment (`459%/50%`), megállt 5-nél. |

## 6. Erőforrás-kezelés és monitorozás

A három Deploymentnél beállított request és limit értékek:

| Komponens | CPU request | CPU limit | RAM request | RAM limit |
|---|---:|---:|---:|---:|
| `python-backend` | `100m` | `500m` | `128Mi` | `256Mi` |
| `nginx-frontend` | `50m` | `250m` | `64Mi` | `128Mi` |
| `python-load-generator` | `50m` | `200m` | `64Mi` | `128Mi` |

### A feladat kérdései (5. fejezet)

1. **Mi a különbség a CPU request és a CPU limit között?**
   A request az a minimum, amit a konténer biztosan megkap, és a scheduler is ez alapján nézi meg, befér-e a pod egy node-ra (ha nincs elég szabad request, `Pending` marad). A limit pedig a felső plafon: ennél több CPU-t akkor sem ehet a konténer, ha a gép egyébként üres.
2. **Mi történik, ha egy konténer a CPU limit fölé próbál menni?**
   A CPU-t vissza lehet fogni (throttle), úgyhogy a kernel nem öli meg a konténert, csak lelassítja. Ez szépen látszott a nagy terheléses tesztnél is, ahol mind az 5 backend pod `438m-459m` körül megállt az `500m` limit alatt.
3. **Mi történik, ha túllépi a memória limitet?**
   A memóriát nem lehet csak úgy lelassítani, ha elfogy a keret, a Linux OOM-killer leállítja a folyamatot. Kubernetesben ilyenkor `OOMKilled` jelenik meg (exit code 137), és újraindul a konténer.
4. **Miért kellenek a CPU requestek a HPA-hoz?**
   Mert a HPA százalékos módban a tényleges használatot a CPU requesthez viszonyítja (`használat / request * 100%`), nem a limithez. Request nélkül nem tudja kiszámolni a százalékot.
5. **Melyik komponens használja a legtöbb CPU-t nagy terhelésnél?**
   A `python-backend`, mert az számolja a prímeket. A `python-load-generator` (`3m`) nagyrészt csak vár a HTTP válaszokra, az `nginx-frontend` (`0m`) pedig ilyenkor nem is kap forgalmat, mert a generátor közvetlenül a backend Service-t hívja.

## 7. Horizontal Pod Autoscaling (HPA)

A `python-hpa` az `autoscaling/v2` API-t használja a `python-backend` Deploymentre: `minReplicas: 2`, `maxReplicas: 5`, CPU cél pedig `50%` (mivel a request `100m`, ez podonként `50m`-et jelent).

A Kubernetes nagyjából ezzel a képlettel számolja ki a kívánt replikaszámot:

```text
desiredReplicas = ceil(currentReplicas * (currentMetricValue / desiredMetricValue))
```

Szóval `100m` request és `50%` cél mellett:
- ha 2 replika átlag `196m`-et eszik (`196%`), akkor `ceil(2 * 196 / 50) = 8` jön ki, de mivel `maxReplicas: 5`, a HPA 5-nél megáll (`ScalingLimited: TooManyReplicas`).
- ha a terhelés visszaesik `50%` alá (`1%-15%`), a HPA nem csökkent azonnal, hanem kivárja az alapértelmezett 5 perces (300 mp) stabilizációs ablakot (`ScaleDownStabilized`), hogy ne ugráljon fel-le a podok száma. Utána visszaskáláz 2-re.

Röviden a 3 HPA teszt:
- **A (minimum replika):** alacsony terhelésnél (`15/1/1`) 2 replika fut (`cpu: 15%/50%`).
- **B (felskálázás):** `1/5/3` és `1/10/10` terhelésnél felment 2 -> 4 -> 5 replikára, és 5-nél megállt még `459%/50%`-nál is.
- **C (visszaskálázás):** `15/1/1`-re visszavéve az 5 perces várakozás után lement 2 replikára (`New size: 2; reason: All metrics below target`).

## 8. Hibatűrés és helyreállás

Mind a `python-backend`, mind az `nginx-frontend` podot kézzel töröltem teszteléshez, és mindkettőt azonnal pótolta a Kubernetes (a kimenetek a 10. pontban vannak).

### A feladat kérdései (7.3-as fejezet)

- **Deployment:** Ez írja le, mit szeretnénk futtatni (milyen image, hány replika, milyen probe-ok). Alatta ReplicaSeteket kezel, és ezzel lehet megállás nélkül frissíteni (rolling update) vagy visszagörgetni az alkalmazást.
- **ReplicaSet:** Az a dolga, hogy mindig pontosan annyi pod fusson, amennyi be van állítva. Ha egyet kitörlünk vagy elszáll, rögtön indít helyette egy újat.
- **Service:** Ad egy állandó belső IP-t (`ClusterIP`) és DNS-nevet (`python-backend`), és szétosztja a kéréseket a `Ready` állapotú podok között. Így a klienseknek nem kell foglalkozniuk azzal, hogy a podok IP-je folyton változik.
- **Miért nem törik el az oldal, ha törlünk egy podot?** Mert a ReplicaSet rögtön elindít egy másikat, a Service pedig kiveszi a törölt podot a listájából, és addig a többire küldi a forgalmat, amíg az új el nem készül.
- **Mi lesz a HPA replikaszámával egy Python pod törlésekor?** Nem változik (nálam végig `5` maradt). Az elveszett pod pótlása a ReplicaSet feladata, nem a HPA-é.

## 9. Helm és automatizált telepítés

A `u0lupwhw` chart tartalmazza mind a 8 erőforrást, a fontos beállítások a `helm/u0lupwhw/values.yaml`-ban vannak (részletesebben a `helm/u0lupwhw/README.md`-ben). A namespace nincs benne a sablonokban, a `--create-namespace` hozza létre.

Használt parancsok:

```bash
helm lint ./helm/u0lupwhw
helm template webapp ./helm/u0lupwhw --namespace u0lupw
./deploy.sh

helm list -n u0lupw
helm status webapp -n u0lupw
helm get values webapp -n u0lupw

helm uninstall webapp -n u0lupw
```

### Mi történik eltávolításkor? (9.5 F)

A `helm uninstall webapp -n u0lupw` törli mind a 8 Helm által telepített erőforrást (a 3 Deploymentet a hozzájuk tartozó ReplicaSetekkel és podokkal, a 2 Service-t, a 2 ConfigMapot és a HPA-t). Maga a `u0lupw` namespace viszont **megmarad** (`Active`, csak a gyári `kube-root-ca.crt` ConfigMap marad benne), mert a Helm a `--create-namespace`-szel létrehozott namespace-t alapból nem törli le. A `./deploy.sh` újbóli futtatásával rögtön vissza is települt minden.

## 10. Teszteredmények

### Összefoglaló (16/16)

| # | Teszt | Eredmény |
|---:|---|---|
| 1 | Frontend elérése (`/`) | OK - visszajött a HTML oldal (`HTTP 200`) |
| 2 | `/api/message` | OK - JSON válasz (`Hello from Python!`) |
| 3 | `/api/info` többször | OK - 4 különböző hostname jelent meg |
| 4 | `/api/compute?seconds=3` | OK - 3.04s futás (`result: 54251`) |
| 5 | Backend replikák | OK - 2-ről indul, 5-ig skáláz |
| 6 | Erőforrás-metrikák | OK - `kubectl top nodes` és `pods` működik |
| 7 | Terhelés növelése | OK - CPU `1m-41m`-ről `438m-459m`-re nőtt |
| 8 | HPA felskálázás | OK - 2 -> 4 -> 5, 5-nél megállt (`TooManyReplicas`) |
| 9 | Terhelés csökkentése | OK - 5 -> 2 visszaskálázás |
| 10 | Python Pod törlése | OK - újraindult, HPA 5 maradt, API válaszolt |
| 11 | Nginx Pod törlése | OK - 2s alatt újraindult, `HTTP 200` |
| 12 | ConfigMap módosítás | OK - Nginx HTML és load generator is frissült |
| 13 | Python image `1.0` -> `2.0` | OK - rolling update leállás nélkül (`v2.0`) |
| 14 | Helm telepítés | OK - `./deploy.sh` (`REVISION: 1`) |
| 15 | Helm frissítés | OK - `values.yaml` után `REVISION: 2` |
| 16 | Helm eltávolítás | OK - erőforrások törölve, namespace megmaradt, újratelepítve |

### Képernyőképek

| `/api/message` | `/api/info` |
|---|---|
| ![Get Message](screenshots/getMessage.png) | ![Get Backend Info](screenshots/getBackendInfo.png) |

| `/api/compute` | `/health` |
|---|---|
| ![Run Compute](screenshots/runCompute.png) | ![Health Check](screenshots/checkHealth.png) |

### Terminálkimenetek

#### Alap tesztek (1-4b)

```text
=== TEST 1: Frontend HTML ===
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Kubernetes Homework - Two-Tier Web App (u0lupw)</title>

=== TEST 2: /api/message ===
{"application":"Kubernetes homework","message":"Hello from Python!"}

=== TEST 3: /api/info (6 calls) ===
{"hostname":"python-backend-f8ff5c7c8-jgmfh","version":"1.0"}
{"hostname":"python-backend-f8ff5c7c8-5kbtp","version":"1.0"}
{"hostname":"python-backend-f8ff5c7c8-pxvfz","version":"1.0"}
{"hostname":"python-backend-f8ff5c7c8-5kbtp","version":"1.0"}
{"hostname":"python-backend-f8ff5c7c8-5kbtp","version":"1.0"}
{"hostname":"python-backend-f8ff5c7c8-ppqf4","version":"1.0"}

=== TEST 4: /api/compute?seconds=3 ===
{"calculation":"prime numbers","execution_time":3.04,"hostname":"python-backend-f8ff5c7c8-ppqf4","result":54251}

=== TEST 4b: /health ===
HTTP/1.1 200 OK
Content-Type: application/json

{"status":"healthy"}
```

#### Metrikák és terheléses tesztek (alacsony / közepes / nagy)

```text
=== LOW LOAD (REQUEST_INTERVAL=15, COMPUTE_DURATION=1, CONCURRENT_REQUESTS=1) ===
NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 15%/50%   2         5         2          10m

NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-6cc65bc784-j8zns          0m           12Mi
python-backend-9bb7f458c-jg96p           41m          57Mi
python-backend-9bb7f458c-lpjsq           1m           57Mi
python-load-generator-594dc4bdbc-7s9w6   1m           26Mi

=== MEDIUM LOAD (REQUEST_INTERVAL=6, COMPUTE_DURATION=2, CONCURRENT_REQUESTS=1) ===
NAME                                     CPU(cores)   MEMORY(bytes)
nginx-frontend-6cc65bc784-j8zns          0m           12Mi
python-backend-9bb7f458c-46d9g           1m           56Mi
python-backend-9bb7f458c-jg96p           77m          57Mi
python-backend-9bb7f458c-lpjsq           101m         57Mi
python-backend-9bb7f458c-ptf8b           1m           57Mi
python-load-generator-847c6d5fd7-v9hsx   1m           26Mi

NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 36%/50%   2         5         4          12m

=== HIGH LOAD (REQUEST_INTERVAL=1, COMPUTE_DURATION=10, CONCURRENT_REQUESTS=10) ===
NAME                      CPU(cores)   CPU(%)   MEMORY(bytes)   MEMORY(%)
u0lupw-hw-control-plane   2338m        14%      1296Mi          4%

NAME                                    CPU(cores)   MEMORY(bytes)
nginx-frontend-6cc65bc784-j8zns         0m           12Mi
python-backend-9bb7f458c-46d9g          438m         57Mi
python-backend-9bb7f458c-jg96p          445m         57Mi
python-backend-9bb7f458c-k74gp          452m         57Mi
python-backend-9bb7f458c-lpjsq          447m         57Mi
python-backend-9bb7f458c-ptf8b          459m         57Mi
python-load-generator-647564944-6rblr   3m           28Mi

NAME         REFERENCE                   TARGETS         MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 459%/50%   2         5         5          14m
```

#### HPA események (2 -> 4 -> 5 és vissza 2-re)

```text
Conditions:
  Type            Status  Reason            Message
  ----            ------  ------            -------
  AbleToScale     True    ReadyForNewScale  recommended size matches current size
  ScalingActive   True    ValidMetricFound  the HPA was able to successfully calculate a replica count from cpu resource utilization (percentage of request)
  ScalingLimited  True    TooManyReplicas   the desired replica count is more than the maximum replica count
Events:
  Type    Reason             Age                  From                       Message
  ----    ------             ----                 ----                       -------
  Normal  SuccessfulRescale  4m19s                horizontal-pod-autoscaler  New size: 2; reason: All metrics below target
  Normal  SuccessfulRescale  2m34s (x2 over 13m)  horizontal-pod-autoscaler  New size: 4; reason: cpu resource utilization (percentage of request) above target
  Normal  SuccessfulRescale  64s (x2 over 12m)    horizontal-pod-autoscaler  New size: 5; reason: cpu resource utilization (percentage of request) above target
```

#### Pod törlés és helyreállás (10-11)

```text
=== TEST 10: Delete one Python backend pod ===
Deleting pod: python-backend-f8ff5c7c8-5kbtp
pod "python-backend-f8ff5c7c8-5kbtp" deleted from u0lupw namespace

NAME                             READY   STATUS              RESTARTS   AGE
python-backend-f8ff5c7c8-jgmfh   1/1     Running             0          4m10s
python-backend-f8ff5c7c8-ndnn9   1/1     Running             0          3m10s
python-backend-f8ff5c7c8-ppqf4   1/1     Running             0          2m55s
python-backend-f8ff5c7c8-pxvfz   1/1     Running             0          3m10s
python-backend-f8ff5c7c8-tg2cw   0/1     ContainerCreating   0          2s

NAME         REFERENCE                   TARGETS        MINPODS   MAXPODS   REPLICAS   AGE
python-hpa   Deployment/python-backend   cpu: 31%/50%   2         5         5          4m11s

Calling /api/message during recovery:
{"application":"Kubernetes homework","message":"Hello from Python!"}

=== TEST 11: Delete Nginx frontend pod ===
Deleting pod: nginx-frontend-75cfbd6997-hd2bn
pod "nginx-frontend-75cfbd6997-hd2bn" deleted from u0lupw namespace
nginx-frontend-75cfbd6997-7wbtw   1/1     Running   0          2s
HTTP 200
```

#### ConfigMap frissítés és rolling update (12-13)

```text
=== TEST 12: Nginx ConfigMap update ===
configmap/nginx-config configured
deployment.apps/nginx-frontend restarted
deployment "nginx-frontend" successfully rolled out
<h1>Kubernetes Homework &mdash; Two-Tier Web Application (Updated ConfigMap)</h1>

=== TEST 13: Rolling update Python 1.0 -> 2.0 ===
deployment.apps/python-backend image updated
deployment "python-backend" successfully rolled out

NAME                       DESIRED   CURRENT   READY   AGE
python-backend-9bb7f458c   5         5         5       21s
python-backend-f8ff5c7c8   0         0         0       4m58s

{"application":"Kubernetes homework","message":"Hello from Python v2.0!"}
{"hostname":"python-backend-9bb7f458c-fb8lc","version":"2.0"}
```

#### Helm (14-16)

```text
=== helm lint ./helm/u0lupwhw ===
==> Linting ./helm/u0lupwhw
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed

=== helm template webapp ./helm/u0lupwhw --namespace u0lupw (kivonat) ===
kind: ConfigMap
  name: load-generator-config
  namespace: u0lupw
kind: ConfigMap
  name: nginx-config
  namespace: u0lupw
kind: Service
  name: nginx-frontend
  namespace: u0lupw
kind: Service
  name: python-backend
  namespace: u0lupw
kind: Deployment
  name: python-load-generator
  namespace: u0lupw
kind: Deployment
  name: nginx-frontend
  namespace: u0lupw
kind: Deployment
  name: python-backend
  namespace: u0lupw
kind: HorizontalPodAutoscaler
  name: python-hpa
  namespace: u0lupw

=== ./deploy.sh (Install) ===
Release "webapp" does not exist. Installing it now.
NAME: webapp
LAST DEPLOYED: Thu Dec 17 23:32:44 2026
NAMESPACE: u0lupw
STATUS: deployed
REVISION: 1

=== helm list / helm status / helm get values (9.5 D) ===
NAME  	NAMESPACE	REVISION	UPDATED                                	STATUS  	CHART         	APP VERSION
webapp	u0lupw   	1       	2026-12-17 23:32:44.361322628 +0100 CET	deployed	u0lupwhw-1.0.0	1.0

NAME: webapp
LAST DEPLOYED: Thu Dec 17 23:32:44 2026
NAMESPACE: u0lupw
STATUS: deployed
REVISION: 1
TEST SUITE: None

USER-SUPPLIED VALUES:
null

=== ./deploy.sh (Upgrade after requestInterval: 1 -> 4) ===
Release "webapp" has been upgraded. Happy Helming!
NAME: webapp
NAMESPACE: u0lupw
STATUS: deployed
REVISION: 2
{"BACKEND_URL":"http://python-backend:8085","COMPUTE_DURATION":"5","CONCURRENT_REQUESTS":"3","REQUEST_INTERVAL":"4"}

=== helm uninstall webapp -n u0lupw ===
release "webapp" uninstalled
NAME     STATUS   AGE
u0lupw   Active   31s
```

## 11. AI használati nyilatkozat

A dokumentáció szövegének megfogalmazásához, finomításához és strukturálásához a Gemini Neon modellt használtam segítségül az elkészült megoldás és a teszteredmények alapján.
