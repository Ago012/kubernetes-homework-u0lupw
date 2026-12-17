# Multi-Component Cloud Native Application (Kubernetes Homework — `u0lupw`)

A two-tier cloud-native web application built with **Nginx**, **Python (Flask + Gunicorn)**, a **ConfigMap-driven load generator**, **Kubernetes Horizontal Pod Autoscaling (HPA)**, and **Helm**.

- **Neptun code / Namespace:** `u0lupw`
- **Docker Hub image:** `ago012/python-homework` (tags `1.0` and `2.0`)
- **Backend Service port (`RandomPort-1`):** `8085` (`ClusterIP`)
- **Frontend NodePort (`RandomPort-2`):** `31742` (`NodePort`)
- **Helm chart name:** `u0lupwhw` (located at `helm/u0lupwhw/`)

---

## 1. Application Overview

The application consists of three Kubernetes Deployments running inside the `u0lupw` namespace:

1. **Nginx Frontend (`nginx-frontend`):** Uses the official `nginx:1.27-alpine` image. Both the static HTML page (`index.html`) and the reverse-proxy configuration (`nginx.conf`) are externalized in a `ConfigMap` (`nginx-config`). It serves the UI on `/` and forwards `/api/message`, `/api/info`, `/api/compute`, and `/health` to the Python backend using Kubernetes Service DNS (`http://python-backend:8085`).
2. **Python Backend (`python-backend`):** A Flask application served by Gunicorn (`--workers 2 --threads 4`) on port `5000`. It starts with 2 replicas and is automatically scaled between 2 and 5 replicas by `python-hpa` (`autoscaling/v2`). Endpoints:
   - `GET /api/message` — returns a JSON greeting message.
   - `GET /api/info` — returns the container's dynamic hostname and application version (demonstrates load balancing across replicas).
   - `GET /api/compute?seconds=N` — runs a CPU-intensive prime-counting loop for `N` seconds (clamped to `[0.1, 15.0]`) and returns the hostname, execution time, and count.
   - `GET /health` — returns HTTP `200 OK` for Kubernetes readiness and liveness probes.
3. **Python Load Generator (`python-load-generator`):** Reuses the **exact same Docker image** as the backend, switched to `APP_MODE=load-generator`. It reads `BACKEND_URL`, `REQUEST_INTERVAL`, `COMPUTE_DURATION`, and `CONCURRENT_REQUESTS` from `load-generator-config` via `envFrom`, sends concurrent requests to `/api/compute` using `requests` and `concurrent.futures.ThreadPoolExecutor`, and logs responses and connection errors.

### Execution Environment Decision (Shared Cluster vs. Local `kind` Cluster)

Initially, all manifests were synced to `/home/kube/u0lupw` on the provided university cluster (`130.127.132.222`) and applied there. However, all four worker nodes (`node-1` through `node-4`) were completely saturated at **99% CPU requests** (with 350–440% CPU limits), leaving all four Pods stuck in `Pending` (`Insufficient cpu`) for over 10 minutes with no capacity freeing up:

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

Rather than placing synthetic CPU load on the shared cluster's `master` (control-plane) node via a taint toleration, I chose the explicitly permitted alternative in **Section 10.3** of the assignment (*"Alternatively, you may use your own K8s cluster."*):

- Cleaned up the stuck `u0lupw` namespace on the shared cluster (while keeping the complete project directory synced to `/home/kube/u0lupw`).
- Installed **`kind` v0.25.0**, **`kubectl` v1.38.0**, and **`helm` v3.16.3** locally into `~/.local/bin`.
- Created a single-node local Kubernetes v1.31.2 cluster (`kind-u0lupw-hw`) exposing NodePort `31742` directly to `localhost:31742`, with the official `metrics-server` installed so `kubectl top` and HPA work identically to the university cluster.

---

## 2. Architecture

```mermaid
flowchart TB
    Client["Browser / HTTP Client<br/>http://localhost:31742"]

    subgraph NS["Kubernetes Namespace: u0lupw"]
        NginxSvc["Service: nginx-frontend<br/>NodePort 80:31742"]
        NginxCM["ConfigMap: nginx-config<br/>(nginx.conf, index.html)"]
        NginxPod["Deployment: nginx-frontend<br/>1 replica (nginx:1.27-alpine)"]

        PySvc["Service: python-backend<br/>ClusterIP 8085 → 5000"]
        PyDep["Deployment: python-backend<br/>2–5 replicas<br/>ago012/python-homework<br/>APP_MODE=server"]
        HPA["HPA: python-hpa<br/>autoscaling/v2<br/>CPU target: 50% (2–5)"]

        LoadCM["ConfigMap: load-generator-config<br/>(BACKEND_URL, INTERVAL,<br/>DURATION, CONCURRENCY)"]
        LoadDep["Deployment: python-load-generator<br/>1 replica<br/>ago012/python-homework<br/>APP_MODE=load-generator"]
    end

    Client -->|HTTP| NginxSvc
    NginxSvc --> NginxPod
    NginxCM -.->|mounted volumes| NginxPod
    NginxPod -->|DNS: python-backend:8085| PySvc
    LoadCM -.->|envFrom| LoadDep
    LoadDep -->|DNS: python-backend:8085/api/compute| PySvc
    PySvc --> PyDep
    HPA -.->|scales replicas| PyDep
```

### Repository Structure

```text
kubernetes-homework-u0lupw/
├── python-app/
│   ├── app.py
│   ├── Dockerfile
│   └── requirements.txt
├── nginx/
│   ├── index.html
│   └── nginx.conf
├── k8s/                                # Raw Kubernetes manifests (Section 3)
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
│   └── u0lupwhw/                       # Helm chart (YourNeptunCodeHW, lowercase RFC-1123)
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

> **Note on naming:** In `Chart.yaml`, Helm requires the chart name to match its directory name and follow lowercase RFC-1123 naming for `helm lint` to pass without errors. Therefore `YourNeptunCodeHW` is named `u0lupwhw` under `helm/u0lupwhw/`. Similarly, although a few tables in the assignment template still say `webapp` for the namespace, Section 10.3 #1 mandates deploying all resources into the student's Neptun code namespace (`u0lupw`).

---

## 3. Docker Image Creation

Both `python-backend` and `python-load-generator` use the same `python-app/Dockerfile` based on `python:3.11-slim`. The `CMD` checks `APP_MODE`:
- `server` (default): starts `gunicorn --workers 2 --threads 4 --bind 0.0.0.0:5000 --timeout 30 --access-logfile - app:app`. Using 2 worker processes ensures `/health` probes stay responsive while `/api/compute` performs CPU-bound work.
- `load-generator`: runs `python app.py` in the load-generator loop.

Build and push commands (version `1.0` and version `2.0` for the rolling update test):

```bash
# Version 1.0
docker build -t ago012/python-homework:1.0 ./python-app
docker push ago012/python-homework:1.0

# Version 2.0 (after changing /api/message to "Hello from Python v2.0!" and APP_VERSION=2.0)
docker build -t ago012/python-homework:2.0 ./python-app
docker push ago012/python-homework:2.0
```

Published digests:
- `ago012/python-homework:1.0` — `sha256:2dc981a7b584e515acbbe2aadd2449b5c6e62bd076c141d5b82d0f06cdbed9fd`
- `ago012/python-homework:2.0` — `sha256:aef42d10deee2048c967e64c1fe013e03716d794fb96cafc9b0b92613a935e02`

---

## 4. Kubernetes Deployment

### Local `kind` Cluster Setup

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

Commands used to create the cluster and enable `metrics-server`:

```bash
# Create cluster
kind create cluster --config /tmp/kind-config.yaml

# Install metrics-server and enable --kubelet-insecure-tls (required in kind)
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deployment metrics-server -n kube-system \
  --type='json' \
  -p='[{"op": "add", "path": "/spec/template/spec/containers/0/args/-", "value": "--kubelet-insecure-tls"}]'
```

### Deploying Raw Kubernetes Manifests

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/
kubectl get all,cm,hpa -n u0lupw
```

To remove the raw deployment before switching to Helm:

```bash
kubectl delete ns u0lupw
```

---

## 5. Load Generation

The load generator is configured through `load-generator-config` (`ConfigMap`) injected via `envFrom`:

| Parameter | Description | Initial Value |
|---|---|---|
| `BACKEND_URL` | Python backend ClusterIP Service URL | `http://python-backend:8085` |
| `REQUEST_INTERVAL` | Delay between request batches (seconds) | `1` |
| `COMPUTE_DURATION` | Duration passed to `/api/compute?seconds=` | `5` |
| `CONCURRENT_REQUESTS` | Simultaneous requests per batch | `3` |

Because environment variables injected from a `ConfigMap` are not automatically refreshed inside already-running containers, the Deployment must be restarted after modifying the ConfigMap:

```bash
kubectl rollout restart deployment/python-load-generator -n u0lupw
```

*(In the Helm chart, `checksum/config` annotations are included on the Pod templates for both `python-load-generator` and `nginx-frontend`, so `helm upgrade` automatically triggers a rolling restart whenever ConfigMap data changes.)*

### Load-Generator Experiments

| Experiment | `REQUEST_INTERVAL` | `COMPUTE_DURATION` | `CONCURRENT_REQUESTS` | Observed Result |
|---|---:|---:|---:|---|
| **Low load** | `15` | `1` | `1` | `1%–15%` CPU target; HPA scales down and stays at **2 replicas**. |
| **Medium load** | `6` | `2` | `1` | Active backend pods rise to `77m–101m` CPU (`36%/50%` at 4 replicas). |
| **Default (initial)** | `1` | `5` | `3` | `284%/50%` CPU; HPA scales **2 → 4 → 5 replicas**. |
| **High load** | `1` | `10` | `10` | All 5 backend pods hit `438m–459m` CPU (`459%/50%`); capped at **5 replicas**. |

---

## 6. Resource Management

All three Deployments define CPU and memory requests and limits:

| Component | CPU Request | CPU Limit | Memory Request | Memory Limit |
|---|---:|---:|---:|---:|
| `python-backend` | `100m` | `500m` | `128Mi` | `256Mi` |
| `nginx-frontend` | `50m` | `250m` | `64Mi` | `128Mi` |
| `python-load-generator` | `50m` | `200m` | `64Mi` | `128Mi` |

### Required Questions & Explanations

1. **What is the difference between CPU requests and CPU limits?**
   - A **CPU request** is the minimum amount of CPU guaranteed to a container and used by the `kube-scheduler` to decide which node can host the Pod (if no node has enough unallocated CPU request, the Pod stays `Pending`).
   - A **CPU limit** is the hard upper cap enforced by Linux cgroups CFS bandwidth control on how much CPU the container is allowed to consume, even when the node has spare capacity.
2. **What happens when a container tries to consume more CPU than its limit?**
   - CPU is a *compressible* resource. The kernel **throttles** the container (pauses its CPU scheduling quota until the next CFS period). The container is **not** killed, only slowed down (as seen in the high-load test where all 5 backend pods plateaued at `438m–459m`, just under `500m`).
3. **What happens when a container exceeds its memory limit?**
   - Memory is an *incompressible* resource. When a container tries to allocate beyond its memory limit, the Linux kernel OOM-killer terminates it, and Kubernetes reports status **`OOMKilled`** (exit code `137`) and restarts the container according to `restartPolicy`.
4. **Why are CPU requests important for HPA?**
   - HPA with `type: Utilization` computes CPU utilization as a **percentage of the container's CPU request** (`actual_usage / cpu_request * 100%`), not of the limit or node capacity. Without a CPU request defined on every container in the target Pod, HPA cannot compute utilization and fails with `missing request for cpu`.
5. **Which component should consume most of the CPU during the high-load experiment?**
   - The **`python-backend`** pods, because they execute the CPU-intensive prime-counting loop. In contrast, `python-load-generator` (`3m`) only waits on network I/O, and `nginx-frontend` (`0m`) is bypassed by the load generator (which talks directly to `python-backend`).

---

## 7. Horizontal Pod Autoscaling (HPA)

`python-hpa` uses `autoscaling/v2` targeting `Deployment/python-backend` with `minReplicas: 2`, `maxReplicas: 5`, and `averageUtilization: 50` (i.e., `50m` average CPU per Pod, since the request is `100m`).

### Relationship Between CPU Requests, CPU Utilization, and HPA Scaling

Kubernetes calculates the desired replica count with:

$$\text{desiredReplicas} = \left\lceil \text{currentReplicas} \times \frac{\text{currentMetricValue}}{\text{desiredMetricValue}} \right\rceil$$

With `request = 100m` and `target = 50%` (`50m`):
- At `2` replicas consuming `196m` average (`196%` of `100m`), desired replicas is $\lceil 2 \times 196 / 50 \rceil = 8$, which HPA ramps up (subject to default scale-up policy) and clamps to `maxReplicas = 5` (`ScalingLimited: TooManyReplicas`).
- When load drops below `50%` (`1%–15%`), HPA waits for the default **300-second scale-down stabilization window** (`ScaleDownStabilized`) before scaling down to avoid flapping, then scales back down to `minReplicas = 2`.

### HPA Experiments Summary

- **Experiment A (Minimum replica count):** On low load (`15/1/1`), `python-backend` runs with `2` replicas (`cpu: 15%/50%`).
- **Experiment B (Scale up):** Under load (`1/5/3` and `1/10/10`), HPA scaled `2 → 4 → 5` replicas and stayed capped at `5` even at `cpu: 459%/50%` (`ScalingLimited: True, TooManyReplicas`).
- **Experiment C (Scale down):** Switching back to low load (`15/1/1`) caused HPA to drop back to `2` replicas after the 5-minute stabilization window (`New size: 2; reason: All metrics below target`).

---

## 8. Fault Tolerance

Deleting a `python-backend` pod or the `nginx-frontend` pod triggers immediate automatic replacement by Kubernetes without manual intervention (full outputs in Section 10).

### Required Explanations (Section 7.3)

- **What is the role of a Deployment?** It manages the desired declarative state of stateless Pods (image, replicas, probes, config), owns `ReplicaSet`s, and orchestrates zero-downtime rolling updates and rollbacks.
- **What is the role of a ReplicaSet?** It continuously reconciles the actual number of running Pods matching its label selector against the desired replica count, creating replacement Pods when one fails or is deleted and terminating extras when scaling down.
- **What is the role of a Service?** It provides a stable virtual IP (`ClusterIP`) and DNS name (`python-backend`) that automatically load-balances traffic across healthy (ready) Pods matching its selector, shielding clients from ephemeral Pod IPs.
- **Why does deleting a Pod not permanently break the application?** Because the `ReplicaSet` immediately detects that the actual Pod count is below the desired count and schedules a replacement Pod, while the `Service` removes the terminating Pod from its endpoints and routes traffic to the remaining healthy Pods (and adds the new Pod back once its readiness probe passes).
- **What happens to the HPA replica count when a Python Pod is deleted?** The HPA's desired replica count **stays unchanged** (in our test it remained `5`). The `ReplicaSet`—not the HPA—is responsible for recreating the deleted Pod.

---

## 9. Helm

The Helm chart `u0lupwhw` packages all 8 application resources with all required parameters configurable in `helm/u0lupwhw/values.yaml` (see `helm/u0lupwhw/README.md` for the full parameter table). The namespace is **not** a chart template resource; it is created via `--create-namespace`.

### Commands

```bash
# Validate chart
helm lint ./helm/u0lupwhw

# Render manifests without installing
helm template webapp ./helm/u0lupwhw --namespace u0lupw

# Install or upgrade using the deployment script
./deploy.sh

# Inspect release
helm list -n u0lupw
helm status webapp -n u0lupw
helm get values webapp -n u0lupw

# Uninstall release
helm uninstall webapp -n u0lupw
```

### What Happens on Uninstall (Section 9.5 F)

Running `helm uninstall webapp -n u0lupw` removes **all 8 Helm-managed resources** (Deployments `python-backend`, `nginx-frontend`, `python-load-generator`, their owned ReplicaSets and Pods, Services `python-backend` and `nginx-frontend`, ConfigMaps `nginx-config` and `load-generator-config`, and HPA `python-hpa`). The **`u0lupw` namespace itself is NOT deleted** (it remains `Active` with only Kubernetes' default `kube-root-ca.crt` ConfigMap), because namespaces created via `--create-namespace` are intentionally preserved by Helm to avoid accidentally deleting unmanaged resources. Re-running `./deploy.sh` immediately reinstalls the application cleanly.

---

## 10. Test Results

### Summary Checklist (16/16 Passed)

| # | Test | Result |
|---:|---|---|
| 1 | Access frontend (`/`) | Passed — Nginx returns HTML page (`HTTP 200`) |
| 2 | Call `/api/message` | Passed — returns JSON (`Hello from Python!`) |
| 3 | Call `/api/info` repeatedly | Passed — returned 4 distinct backend hostnames |
| 4 | Call `/api/compute?seconds=3` | Passed — ran 3.04s prime calculation (`result: 54251`) |
| 5 | Inspect backend replicas | Passed — starts at 2, scales up to 5 |
| 6 | Inspect resource consumption | Passed — `kubectl top nodes` and `kubectl top pods` active |
| 7 | Increase load-generator workload | Passed — CPU rose from `1m–41m` to `438m–459m` per backend pod |
| 8 | Observe HPA scale up | Passed — scaled `2 → 4 → 5`, capped at `5` (`TooManyReplicas`) |
| 9 | Reduce generated load | Passed — scaled `5 → 2` after stabilization window |
| 10 | Delete a Python Pod | Passed — replaced within seconds, HPA stayed `5`, API returned `200` |
| 11 | Delete the Nginx Pod | Passed — replaced within 2s, frontend returned `HTTP 200` |
| 12 | Change a ConfigMap | Passed — Nginx HTML updated & load-generator parameters updated |
| 13 | Upgrade Python image (`1.0` → `2.0`) | Passed — rolling update completed with zero downtime (`v2.0`) |
| 14 | Deploy using Helm | Passed — `./deploy.sh` installed all 8 resources (`REVISION: 1`) |
| 15 | Upgrade using Helm | Passed — `values.yaml` change upgraded to `REVISION: 2` |
| 16 | Uninstall using Helm | Passed — resources removed, namespace kept, reinstalled cleanly |

### Frontend Screenshots

| `/api/message` | `/api/info` |
|---|---|
| ![Get Message](screenshots/getMessage.png) | ![Get Backend Info](screenshots/getBackendInfo.png) |

| `/api/compute` | `/health` |
|---|---|
| ![Run Compute](screenshots/runCompute.png) | ![Health Check](screenshots/checkHealth.png) |

### Terminal Outputs

#### Functional Tests (1–4b)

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

#### Resource Metrics & Load Experiments (Low / Medium / High)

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

#### HPA Scale Up (2 → 4 → 5) and Scale Down (5 → 2)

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

#### Fault Tolerance — Pod Deletion & Recovery (10–11)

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

#### ConfigMap Update & Python Rolling Update `1.0` → `2.0` (12–13)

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

#### Helm Validation, Install, Upgrade, and Uninstall (14–16)

```text
=== helm lint ./helm/u0lupwhw ===
==> Linting ./helm/u0lupwhw
[INFO] Chart.yaml: icon is recommended

1 chart(s) linted, 0 chart(s) failed

=== ./deploy.sh (Install) ===
Release "webapp" does not exist. Installing it now.
NAME: webapp
NAMESPACE: u0lupw
STATUS: deployed
REVISION: 1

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
