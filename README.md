# Többkomponensű cloud-native alkalmazás (Kubernetes házi feladat — `u0lupw`)

Kétrétegű cloud-native webalkalmazás **Nginx**, **Python (Flask + Gunicorn)**, **ConfigMap-alapú terhelésgenerátor**, **Kubernetes Horizontal Pod Autoscaling (HPA)** és **Helm** használatával.

- **Neptun kód / Namespace:** `u0lupw`
- **Docker Hub image:** `ago012/python-homework` (`1.0` és `2.0` tag)
- **Backend Service port (`RandomPort-1`):** `8085` (`ClusterIP`)
- **Frontend NodePort (`RandomPort-2`):** `31742` (`NodePort`)
- **Helm chart neve:** `u0lupwhw` (elérési út: `helm/u0lupwhw/`)

---

## 1. Az alkalmazás áttekintése

Az alkalmazás három Kubernetes Deploymentből áll, amelyek mind a `u0lupw` namespace-ben futnak:

1. **Nginx frontend (`nginx-frontend`):** A hivatalos `nginx:1.27-alpine` image-et használja. A statikus HTML oldal (`index.html`) és a reverse proxy konfiguráció (`nginx.conf`) egy `ConfigMap`-be (`nginx-config`) van kiszervezve. A `/` útvonalon kiszolgálja a webes felületet, az `/api/message`, `/api/info`, `/api/compute` és `/health` kéréseket pedig Kubernetes Service DNS-en keresztül (`python-backend.u0lupw.svc.cluster.local:8085`) továbbítja a Python backendnek. *(A konfiguráció `kube-dns` resolvert használ 5 másodperces TTL-lel, így Service-újralétrehozáskor nem ragad be régi ClusterIP-re.)*
2. **Python backend (`python-backend`):** Flask alkalmazás, amelyet Gunicorn (`--workers 2 --threads 4`) szolgál ki az `5000`-es porton. Kezdetben 2 replikával indul, és a `python-hpa` (`autoscaling/v2`) automatikusan skálázza 2 és 5 replika között. Végpontok:
   - `GET /api/message` — egyszerű JSON üdvözlő üzenetet ad vissza.
   - `GET /api/info` — visszaadja a futó konténer dinamikus hostname-jét és az alkalmazás verzióját (a terheléselosztás bemutatásához).
   - `GET /api/compute?seconds=N` — CPU-intenzív prímszám-számítást végez `N` másodpercig (a `[0.1, 15.0]` tartományra korlátozva), és visszaadja a hostname-et, a futási időt és az eredményt.
   - `GET /health` — HTTP `200 OK` választ ad a Kubernetes readiness és liveness probe-ok számára.
3. **Python terhelésgenerátor (`python-load-generator`):** Pontosan **ugyanazt a Docker image-et** használja, mint a backend, `APP_MODE=load-generator` környezeti változóval indítva. A `BACKEND_URL`, `REQUEST_INTERVAL`, `COMPUTE_DURATION` és `CONCURRENT_REQUESTS` paramétereket a `load-generator-config` ConfigMap-ből olvassa `envFrom` segítségével, párhuzamos kéréseket küld az `/api/compute` végpontra a `requests` és `concurrent.futures.ThreadPoolExecutor` használatával, és naplózza a válaszokat, valamint az esetleges kapcsolódási hibákat.

### Döntés a futtatási környezetről (egyetemi klaszter vs. saját helyi `kind` klaszter)

Első lépésként az összes projektfájlt feltöltöttem a megadott egyetemi klaszter `/home/kube/u0lupw` mappájába (`130.127.132.222`), és ott alkalmaztam a Kubernetes manifesteket. Azonban mind a négy worker node (`node-1`–`node-4`) **99%-ban telítve volt CPU requestekkel** (350–440%-os CPU limittel), ezért több mint 10 perc várakozás után is mind a négy pod `Pending` (`Insufficient cpu`) állapotban maradt, és egyetlen millicore sem szabadult fel:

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

Ahelyett, hogy taint toleration segítségével a közös klaszter `master` (control-plane) node-ját terheltem volna szintetikus CPU-munkával, a feladatkiírás **10.3-as pontja** által kifejezetten engedélyezett alternatívát választottam (*„Alternatively, you may use your own K8s cluster.”*):

- A beragadt `u0lupw` namespace-t töröltem a közös klaszterről, hogy ne maradjanak ott hibás podok (a teljes forráskód és dokumentáció viszont szinkronizálva maradt a `/home/kube/u0lupw` mappában).
- Telepítettem helyben a `~/.local/bin` mappába a **`kind` v0.25.0**, **`kubectl` v1.38.0** és **`helm` v3.16.3** eszközöket.
- Létrehoztam egy egy-node-os helyi Kubernetes v1.31.2 klasztert (`kind-u0lupw-hw`), amely a `31742`-es NodePortot közvetlenül a `localhost:31742` címre továbbítja, és telepítettem bele a hivatalos `metrics-server`-t, hogy a `kubectl top` és a HPA pontosan ugyanúgy működjön, mint az egyetemi klaszteren.

---

## 2. Architektúra

```mermaid
flowchart TB
    Client["Böngésző / HTTP kliens<br/>http://localhost:31742"]

    subgraph NS["Kubernetes Namespace: u0lupw"]
        NginxSvc["Service: nginx-frontend<br/>NodePort 80:31742"]
        NginxCM["ConfigMap: nginx-config<br/>(nginx.conf, index.html)"]
        NginxPod["Deployment: nginx-frontend<br/>1 replika (nginx:1.27-alpine)"]

        PySvc["Service: python-backend<br/>ClusterIP 8085 → 5000"]
        PyDep["Deployment: python-backend<br/>2–5 replika<br/>ago012/python-homework<br/>APP_MODE=server"]
        HPA["HPA: python-hpa<br/>autoscaling/v2<br/>CPU cél: 50% (2–5)"]

        LoadCM["ConfigMap: load-generator-config<br/>(BACKEND_URL, INTERVAL,<br/>DURATION, CONCURRENCY)"]
        LoadDep["Deployment: python-load-generator<br/>1 replika<br/>ago012/python-homework<br/>APP_MODE=load-generator"]
    end

    Client -->|HTTP| NginxSvc
    NginxSvc --> NginxPod
    NginxCM -.->|csatolt volume-ok| NginxPod
    NginxPod -->|DNS: python-backend:8085| PySvc
    LoadCM -.->|envFrom| LoadDep
    LoadDep -->|DNS: python-backend:8085/api/compute| PySvc
    PySvc --> PyDep
    HPA -.->|replikaszám skálázása| PyDep
```

### Repository felépítése

```text
kubernetes-homework-u0lupw/
├── python-app/
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── nginx/
│   ├── index.html
│   └── nginx.conf
├── k8s/                                # Nyers Kubernetes manifestek (3. fejezet)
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
│   └── u0lupwhw/                       # Helm chart (YourNeptunCodeHW, kisbetűs RFC-1123)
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

> **Megjegyzés az elnevezésekhez:** A `helm lint` hibamentes futásához a `Chart.yaml`-ban szereplő chart névnek meg kell egyeznie a mappa nevével és kisbetűs RFC-1123 formátumúnak kell lennie, ezért a kiírásban szereplő `YourNeptunCodeHW` neve `u0lupwhw` lett a `helm/u0lupwhw/` mappában. Hasonlóképpen, bár a feladatleírás néhány táblázatában sablonból megmaradt `webapp` szerepel namespace-ként, a **10.3 #1** pont egyértelműen előírja, hogy minden erőforrásnak a hallgató Neptun kódjáról elnevezett namespace-ben (`u0lupw`) kell futnia.

---

## 3. Docker image létrehozása

Mind a `python-backend`, mind a `python-load-generator` ugyanazt a `python-app/Dockerfile`-t használja (`python:3.11-slim` alapimage). A `CMD` az `APP_MODE` környezeti változót vizsgálja:
- `server` (alapértelmezett): elindítja a `gunicorn --workers 2 --threads 4 --bind 0.0.0.0:5000 --timeout 30 --access-logfile - app:app` szervert. A 2 worker folyamat biztosítja, hogy a `/health` probe akkor is azonnal válaszoljon, amikor az `/api/compute` CPU-intenzív számítást végez.
- `load-generator`: elindítja a `python app.py` folyamatot terhelésgenerátor módban.

Build és push parancsok (`1.0` és a rolling update teszthez használt `2.0` verzió):

```bash
# 1.0-s verzió
docker build -t ago012/python-homework:1.0 ./python-app
docker push ago012/python-homework:1.0

# 2.0-s verzió (miután az /api/message "Hello from Python v2.0!"-ra, az APP_VERSION pedig 2.0-ra változott)
docker build -t ago012/python-homework:2.0 ./python-app
docker push ago012/python-homework:2.0
```

Feltöltött image digestek:
- `ago012/python-homework:1.0` — `sha256:2dc981a7b584e515acbbe2aadd2449b5c6e62bd076c141d5b82d0f06cdbed9fd`
- `ago012/python-homework:2.0` — `sha256:aef42d10deee2048c967e64c1fe013e03716d794fb96cafc9b0b92613a935e02`

---

## 4. Kubernetes telepítés

### Helyi `kind` klaszter beállítása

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

A klaszter létrehozása és a `metrics-server` engedélyezése:

```bash
# Klaszter létrehozása
kind create cluster --config /tmp/kind-config.yaml

# metrics-server telepítése és --kubelet-insecure-tls bekapcsolása (kind-ban szükséges)
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deployment metrics-server -n kube-system \
  --type='json' \
  -p='[{"op": "add", "path": "/spec/template/spec/containers/0/args/-", "value": "--kubelet-insecure-tls"}]'
```

### Telepítés nyers Kubernetes manifestekkel

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/
kubectl get all,cm,hpa -n u0lupw
```

A nyers telepítés eltávolítása a Helmre való áttérés előtt:

```bash
kubectl delete ns u0lupw
```

---

## 5. Terhelésgenerálás

A terhelésgenerátor paramétereit a `load-generator-config` (`ConfigMap`) adja meg `envFrom` segítségével:

| Paraméter | Leírás | Kezdeti érték |
|---|---|---|
| `BACKEND_URL` | A Python backend ClusterIP Service URL-je | `http://python-backend:8085` |
| `REQUEST_INTERVAL` | Két kéréscsomag (batch) közötti várakozás (másodperc) | `1` |
| `COMPUTE_DURATION` | Az `/api/compute?seconds=` hívás futási ideje (másodperc) | `5` |
| `CONCURRENT_REQUESTS` | Egyidejű (párhuzamos) kérések száma batch-enként | `3` |

Mivel a `ConfigMap`-ből környezeti változóként betöltött értékek **nem frissülnek automatikusan** a már futó konténerekben, a ConfigMap módosítása után újra kell indítani a Deploymentet:

```bash
kubectl rollout restart deployment/python-load-generator -n u0lupw
```

*(A Helm chartban `checksum/config` annotáció került mind a `python-load-generator`, mind az `nginx-frontend` Pod-sablonjára, így `helm upgrade` során ConfigMap-változáskor automatikusan megtörténik az újraindítás.)*

### Terhelésgenerátor-kísérletek

| Kísérlet | `REQUEST_INTERVAL` | `COMPUTE_DURATION` | `CONCURRENT_REQUESTS` | Megfigyelt eredmény |
|---|---:|---:|---:|---|
| **Alacsony terhelés** | `15` | `1` | `1` | `1%–15%` CPU cél; a HPA visszaskáláz és **2 replikán** marad. |
| **Közepes terhelés** | `6` | `2` | `1` | Az aktív backend podok `77m–101m` CPU-ra ugranak (`36%/50%` 4 replikánál). |
| **Alapértelmezett** | `1` | `5` | `3` | `284%/50%` CPU; a HPA **2 → 4 → 5 replikára** skáláz. |
| **Nagy terhelés** | `1` | `10` | `10` | Mind az 5 backend pod `438m–459m` CPU-n fut (`459%/50%`); **5 replikánál** korlátozva. |

---

## 6. Erőforrás-kezelés és monitorozás

Mindhárom Deployment tartalmaz CPU- és memória requesteket, illetve limiteket:

| Komponens | CPU request | CPU limit | Memória request | Memória limit |
|---|---:|---:|---:|---:|
| `python-backend` | `100m` | `500m` | `128Mi` | `256Mi` |
| `nginx-frontend` | `50m` | `250m` | `64Mi` | `128Mi` |
| `python-load-generator` | `50m` | `200m` | `64Mi` | `128Mi` |

### Válaszok az 5. fejezet kérdéseire

1. **Mi a különbség a CPU request és a CPU limit között?**
   - A **CPU request** a konténer számára garantált minimális CPU-mennyiség; a `kube-scheduler` ez alapján dönti el, melyik node-ra ütemezhető a Pod (ha nincs elég szabad request, a Pod `Pending` állapotban marad).
   - A **CPU limit** a Linux cgroups (CFS) által kikényszerített felső korlát, amelynél több CPU-t a konténer akkor sem használhat, ha a node-on egyébként van szabad kapacitás.
2. **Mi történik, ha egy konténer több CPU-t próbál használni a limitjénél?**
   - A CPU *összenyomható (compressible)* erőforrás. A kernel **visszafojtja (throttle)** a konténert (szünetelteti a CPU-ütemezését a következő CFS-periódusig). A konténer **nem** áll le, csak lassul (ahogy a nagy terhelésű tesztben is látszott: mind az 5 backend pod `438m–459m` körül tetőzött, közvetlenül az `500m` limit alatt).
3. **Mi történik, ha egy konténer túllépi a memória limitjét?**
   - A memória *nem összenyomható (incompressible)* erőforrás. Ha a konténer a limitje fölött próbál memóriát foglalni, a Linux kernel OOM-killere leállítja a folyamatot, a Kubernetes **`OOMKilled`** státuszt (kilépési kód: `137`) jelez, és a `restartPolicy` alapján újraindítja a konténert.
4. **Miért fontosak a CPU requestek a HPA szempontjából?**
   - A `type: Utilization` típusú HPA a CPU-kihasználtságot a **CPU request százalékában** számolja (`tényleges_használat / cpu_request * 100%`), nem a limit vagy a node összkapacitása alapján. Ha a cél Pod bármelyik konténerén nincs CPU request megadva, a HPA nem tud százalékos értéket számolni (`missing request for cpu`).
5. **Melyik komponens fogyasztja a legtöbb CPU-t a nagy terhelésű kísérlet alatt?**
   - A **`python-backend`** podok, mivel ezek futtatják a CPU-igényes prímszám-keresést. Ezzel szemben a `python-load-generator` (`3m`) csak hálózati I/O-ra várakozik, az `nginx-frontend` (`0m`) pedig kimarad a terhelésből, mert a generátor közvetlenül a `python-backend` Service-t hívja.

---

## 7. Horizontal Pod Autoscaling (HPA)

A `python-hpa` az `autoscaling/v2` API-t használja, a `Deployment/python-backend`-et célozza `minReplicas: 2`, `maxReplicas: 5` és `averageUtilization: 50` (vagyis podonként átlagosan `50m` CPU, mivel a request `100m`) beállításokkal.

### A CPU request, a kihasználtság és a HPA skálázás kapcsolata

A Kubernetes a kívánt replikaszámot a következő képlettel számítja:

$$\text{desiredReplicas} = \left\lceil \text{currentReplicas} \times \frac{\text{currentMetricValue}}{\text{desiredMetricValue}} \right\rceil$$

`request = 100m` és `cél = 50%` (`50m`) esetén:
- Ha 2 replika átlagosan `196m`-et fogyaszt (`196%`), a számított replikaszám $\lceil 2 \times 196 / 50 \rceil = 8$, amit a HPA felfelé skáláz és `maxReplicas = 5`-nél levág (`ScalingLimited: TooManyReplicas`).
- Amikor a terhelés `50%` alá esik (`1%–15%`), a HPA az alapértelmezett **300 másodperces scale-down stabilizációs ablak** (`ScaleDownStabilized`) leteltét megvárja az ingadozás elkerülése érdekében, majd visszaskáláz `minReplicas = 2`-re.

### HPA kísérletek összefoglalása

- **A kísérlet (minimális replikaszám):** Alacsony terhelésen (`15/1/1`) a `python-backend` 2 replikával fut (`cpu: 15%/50%`).
- **B kísérlet (felskálázás):** Terhelés hatására (`1/5/3` és `1/10/10`) a HPA `2 → 4 → 5` replikára skálázott, és még `cpu: 459%/50%` mellett sem lépte túl az 5-öt (`ScalingLimited: True, TooManyReplicas`).
- **C kísérlet (visszaskálázás):** Alacsony terhelésre (`15/1/1`) visszaállva az 5 perces stabilizációs ablak után a HPA visszatért 2 replikára (`New size: 2; reason: All metrics below target`).

---

## 8. Hibatűrés és helyreállás

Akár egy `python-backend` pod, akár az `nginx-frontend` pod manuális törlése esetén a Kubernetes emberi beavatkozás nélkül, azonnal újrapéldányosítja azt (a pontos kimenetek a 10. fejezetben találhatók).

### Magyarázatok (7.3-as fejezet)

- **Mi a Deployment szerepe?** Az állapotmentes (stateless) Podok kívánt állapotát (image, replikaszám, probe-ok, konfiguráció) kezeli deklaratív módon, létrehozza és felügyeli a `ReplicaSet`-eket, valamint levezényli a leállásmentes rolling update-eket és visszagörgetéseket (rollback).
- **Mi a ReplicaSet szerepe?** Folyamatosan ellenőrzi, hogy a label-szelektorának megfelelő futó Podok tényleges száma megegyezik-e a kívánt értékkel: hiba vagy törlés esetén új Podot indít, visszaskálázáskor pedig leállítja a feleslegeseket.
- **Mi a Service szerepe?** Stabil virtuális IP-címet (`ClusterIP`) és DNS-nevet (`python-backend`) biztosít, és automatikusan elosztja a forgalmat a szelektorának megfelelő, egészséges (`Ready`) Podok között — így a kliensek függetlenek a Podok ideiglenes IP-címeitől.
- **Miért nem töri el véglegesen az alkalmazást egy Pod törlése?** Mert a `ReplicaSet` azonnal észleli, hogy a futó Podok száma a kívánt érték alá csökkent, és elindít egy pótló Podot, miközben a `Service` kiveszi a leálló Podot az endpointok közül, a forgalmat a többi egészséges Podra irányítja, és az új Podot csak akkor veszi fel, ha átment a readiness probe-on.
- **Mi történik a HPA replikaszámával egy Python Pod törlésekor?** A HPA kívánt replikaszáma **változatlan marad** (a tesztben végig `5` maradt). A törölt Pod pótlását nem a HPA, hanem a `ReplicaSet` végzi el.

---

## 9. Helm és automatizált telepítés

A `u0lupwhw` Helm chart mind a 8 alkalmazás-erőforrást becsomagolja, az összes kötelező paraméterrel a `helm/u0lupwhw/values.yaml` fájlban (részletes táblázat: `helm/u0lupwhw/README.md`). A namespace **nem** része a chart sablonjainak; a `--create-namespace` kapcsoló hozza létre.

### Használati parancsok

```bash
# Chart ellenőrzése
helm lint ./helm/u0lupwhw

# Manifestek renderelése telepítés nélkül
helm template webapp ./helm/u0lupwhw --namespace u0lupw

# Telepítés vagy frissítés a deploy szkripttel
./deploy.sh

# Release állapotának lekérdezése
helm list -n u0lupw
helm status webapp -n u0lupw
helm get values webapp -n u0lupw

# Release eltávolítása
helm uninstall webapp -n u0lupw
```

### Mi történik eltávolításkor? (9.5 F)

A `helm uninstall webapp -n u0lupw` parancs eltávolítja **mind a 8 Helm által kezelt erőforrást** (`python-backend`, `nginx-frontend`, `python-load-generator` Deploymentek és a hozzájuk tartozó ReplicaSetek/Podok, `python-backend` és `nginx-frontend` Service-ek, `nginx-config` és `load-generator-config` ConfigMapok, valamint a `python-hpa` HPA). Maga a **`u0lupw` namespace NEM törlődik** (`Active` marad, benne csak a Kubernetes alapértelmezett `kube-root-ca.crt` ConfigMapjával), mivel a Helm a `--create-namespace` kapcsolóval létrehozott namespace-eket szándékosan megőrzi, hogy ne töröljön véletlenül más, nem általa kezelt erőforrásokat. A `./deploy.sh` újbóli futtatásával az alkalmazás gond nélkül újratelepíthető.

---

## 10. Teszteredmények

### Összefoglaló ellenőrzőlista (16/16 sikeres)

| # | Teszt | Eredmény |
|---:|---|---|
| 1 | Frontend elérése (`/`) | Sikeres — az Nginx visszaadja a HTML oldalt (`HTTP 200`) |
| 2 | `/api/message` hívása | Sikeres — JSON válasz (`Hello from Python!`) |
| 3 | `/api/info` többszöri hívása | Sikeres — 4 különböző backend hostname jelent meg |
| 4 | `/api/compute?seconds=3` hívása | Sikeres — 3,04s prímszám-számítás (`result: 54251`) |
| 5 | Backend replikák ellenőrzése | Sikeres — 2-ről indul, 5-ig skáláz |
| 6 | Erőforrás-használat ellenőrzése | Sikeres — `kubectl top nodes` és `kubectl top pods` elérhető |
| 7 | Terhelés növelése | Sikeres — a CPU `1m–41m`-ről `438m–459m`-re nőtt podonként |
| 8 | HPA felskálázás figyelése | Sikeres — `2 → 4 → 5`, korlátozva 5-nél (`TooManyReplicas`) |
| 9 | Terhelés csökkentése | Sikeres — `5 → 2` visszaskálázás a stabilizációs ablak után |
| 10 | Python Pod törlése | Sikeres — másodpercek alatt pótolva, HPA `5` maradt, API `200` |
| 11 | Nginx Pod törlése | Sikeres — 2s alatt pótolva, frontend `HTTP 200` |
| 12 | ConfigMap módosítása | Sikeres — Nginx HTML és load-generator paraméterek frissültek |
| 13 | Python image frissítése (`1.0` → `2.0`) | Sikeres — leállásmentes rolling update (`v2.0`) |
| 14 | Telepítés Helmmel | Sikeres — `./deploy.sh` telepítette mind a 8 erőforrást (`REVISION: 1`) |
| 15 | Frissítés Helmmel | Sikeres — `values.yaml` módosítás után `REVISION: 2` |
| 16 | Eltávolítás Helmmel | Sikeres — erőforrások törölve, namespace megmaradt, újratelepítve |

### Képernyőképek a webes felületről

| `/api/message` | `/api/info` |
|---|---|
| ![Get Message](screenshots/getMessage.png) | ![Get Backend Info](screenshots/getBackendInfo.png) |

| `/api/compute` | `/health` |
|---|---|
| ![Run Compute](screenshots/runCompute.png) | ![Health Check](screenshots/checkHealth.png) |

### Terminálkimenetek

#### Funkcionális tesztek (1–4b)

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

#### Erőforrás-metrikák és terheléses kísérletek (Alacsony / Közepes / Nagy)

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

#### HPA felskálázás (2 → 4 → 5) és visszaskálázás (5 → 2)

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

#### Hibatűrés — Pod törlés és helyreállás (10–11)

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

#### ConfigMap frissítés és Python rolling update `1.0` → `2.0` (12–13)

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

#### Helm validáció, telepítés, frissítés és eltávolítás (14–16)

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
