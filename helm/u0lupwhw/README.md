# `u0lupwhw` Helm Chart

Helm chart a kétrétegű cloud-native Kubernetes házi feladat alkalmazáshoz (Neptun kód: `u0lupw`).

## Tartalmazott erőforrások

- `python-backend` Deployment, ClusterIP Service és `python-hpa` HorizontalPodAutoscaler (`autoscaling/v2`)
- `nginx-frontend` Deployment, NodePort Service és `nginx-config` ConfigMap
- `python-load-generator` Deployment és `load-generator-config` ConfigMap

> Megjegyzés: A namespace nem sablonként jön létre; a Helm `--create-namespace` kapcsolójával kerül létrehozásra (ahogy a `deploy.sh` is teszi).

## Főbb paraméterek (`values.yaml`)

| Paraméter | Alapértelmezett | Leírás |
|---|---|---|
| `python.image.repository` | `ago012/python-homework` | Python image repository (a backend és a load generator közösen használja) |
| `python.image.tag` | `"1.0"` | Python image tag |
| `python.replicas` | `2` | Python backend kezdeti replikaszáma |
| `python.service.port` | `8085` | ClusterIP Service port (`RandomPort-1`) |
| `python.resources.*` | `100m/500m`, `128Mi/256Mi` | Backend CPU/memória requestek és limitek |
| `hpa.minReplicas` | `2` | HPA minimális replikaszám |
| `hpa.maxReplicas` | `5` | HPA maximális replikaszám |
| `hpa.targetCPUUtilizationPercentage` | `50` | HPA CPU cél kihasználtság (%) |
| `nginx.replicas` | `1` | Nginx frontend replikaszáma |
| `nginx.service.nodePort` | `31742` | Külső NodePort (`RandomPort-2`) |
| `nginx.resources.*` | `50m/250m`, `64Mi/128Mi` | Frontend CPU/memória requestek és limitek |
| `loadGenerator.replicas` | `1` | Terhelésgenerátor replikaszáma |
| `loadGenerator.resources.*` | `50m/200m`, `64Mi/128Mi` | Terhelésgenerátor CPU/memória requestek és limitek |
| `loadGenerator.config.backendUrl` | `http://python-backend:8085` | Backend Service URL |
| `loadGenerator.config.requestInterval` | `1` | Batch-ek közötti szünet (másodperc) |
| `loadGenerator.config.computeDuration` | `5` | Egy `/api/compute` kérés hossza (másodperc) |
| `loadGenerator.config.concurrentRequests` | `3` | Párhuzamos kérések száma batch-enként |

## Használat

```bash
helm lint ./helm/u0lupwhw
helm template webapp ./helm/u0lupwhw --namespace u0lupw
helm upgrade --install webapp ./helm/u0lupwhw --namespace u0lupw --create-namespace
helm uninstall webapp -n u0lupw
```
