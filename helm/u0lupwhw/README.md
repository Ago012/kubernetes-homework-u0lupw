# u0lupwhw Helm Chart

Helm chart for the two-tier cloud-native Kubernetes homework application (Neptun: `u0lupw`).

## Included Resources

- `python-backend` Deployment, ClusterIP Service, and `python-hpa` HorizontalPodAutoscaler (`autoscaling/v2`)
- `nginx-frontend` Deployment, NodePort Service, and `nginx-config` ConfigMap
- `python-load-generator` Deployment and `load-generator-config` ConfigMap

> Note: The namespace is not created as a template resource; use Helm's `--create-namespace` flag (as `deploy.sh` does).

## Key Parameters (`values.yaml`)

| Parameter | Default | Description |
|---|---|---|
| `python.image.repository` | `ago012/python-homework` | Python image repository (shared by backend and load generator) |
| `python.image.tag` | `"1.0"` | Python image tag |
| `python.replicas` | `2` | Initial Python backend replicas |
| `python.service.port` | `8085` | ClusterIP Service port (`RandomPort-1`) |
| `python.resources.*` | `100m/500m`, `128Mi/256Mi` | Backend CPU/memory requests & limits |
| `hpa.minReplicas` | `2` | HPA minimum replicas |
| `hpa.maxReplicas` | `5` | HPA maximum replicas |
| `hpa.targetCPUUtilizationPercentage` | `50` | HPA CPU target utilization (%) |
| `nginx.replicas` | `1` | Nginx frontend replicas |
| `nginx.service.nodePort` | `31742` | External NodePort (`RandomPort-2`) |
| `nginx.resources.*` | `50m/250m`, `64Mi/128Mi` | Frontend CPU/memory requests & limits |
| `loadGenerator.replicas` | `1` | Load-generator replicas |
| `loadGenerator.resources.*` | `50m/200m`, `64Mi/128Mi` | Load-generator CPU/memory requests & limits |
| `loadGenerator.config.backendUrl` | `http://python-backend:8085` | Backend Service URL |
| `loadGenerator.config.requestInterval` | `1` | Delay between request batches (seconds) |
| `loadGenerator.config.computeDuration` | `5` | Duration of each `/api/compute` request (seconds) |
| `loadGenerator.config.concurrentRequests` | `3` | Concurrent requests per batch |

## Usage

```bash
helm lint ./helm/u0lupwhw
helm template webapp ./helm/u0lupwhw --namespace u0lupw
helm upgrade --install webapp ./helm/u0lupwhw --namespace u0lupw --create-namespace
helm uninstall webapp -n u0lupw
```
