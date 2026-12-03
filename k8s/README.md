# Bonus Kubernetes — déploiement du projet sur un cluster local

Même application que la version Docker Compose, déployée sur **Minikube** (ou Kind).

```
Navigateur -> Service NodePort (ai-jobs-app) -> Pod Streamlit
                                                   |  Service ClusterIP "mongo"
                                                   v
                                                 Pod MongoDB -> PVC (données persistantes)
Job "ai-jobs-importer" : charge le CSV dans MongoDB une seule fois.
```

## Fichiers
| Fichier | Rôle |
|---|---|
| `namespace.yaml` | Espace de noms `ai-jobs` qui isole le projet |
| `secret.yaml` | Identifiants MongoDB (valeurs pédagogiques) |
| `configmap.yaml` | Paramètres non sensibles (hôte Mongo, chemin CSV) |
| `db-pvc.yaml` | Volume persistant pour MongoDB |
| `db-init-configmap.yaml` | Script d'initialisation (collection + index) |
| `db-deployment.yaml` | Pod MongoDB |
| `db-service.yaml` | Service interne `mongo` (DNS du cluster) |
| `import-job.yaml` | Job d'import du CSV |
| `app-deployment.yaml` | Pod Streamlit |
| `app-service.yaml` | Service NodePort qui expose l'app |

## Prérequis
- Docker, `kubectl` et `minikube` installés.

## Déploiement
```bash
# 1) Démarrer le cluster
minikube start

# 2) Construire l'image de l'app DANS le Docker de minikube (sinon le cluster ne la trouve pas)
eval $(minikube docker-env)        # Windows PowerShell : & minikube -p minikube docker-env --shell powershell | Invoke-Expression
docker build -t ai-jobs-app:1.0 ./app

# 3) Base, config, secret, stockage
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/secret.yaml -f k8s/configmap.yaml -f k8s/db-init-configmap.yaml
kubectl apply -f k8s/db-pvc.yaml -f k8s/db-deployment.yaml -f k8s/db-service.yaml

# 4) Charger le CSV dans un ConfigMap, puis lancer l'import
kubectl create configmap ai-jobs-csv \
  --from-file=data/ai_jobs_market_2025_2026.csv -n ai-jobs
kubectl apply -f k8s/import-job.yaml

# 5) Application
kubectl apply -f k8s/app-deployment.yaml -f k8s/app-service.yaml

# 6) Ouvrir dans le navigateur
minikube service ai-jobs-app -n ai-jobs
```

## Vérifications
```bash
kubectl get pods -n ai-jobs            # mongo + app = Running, importer = Completed
kubectl get svc,pvc -n ai-jobs
kubectl logs job/ai-jobs-importer -n ai-jobs
```

## Tests demandés
- **Résilience** : `kubectl delete pod -l app=ai-jobs-app -n ai-jobs` → Kubernetes recrée le Pod automatiquement.
- **Persistance** : `kubectl delete pod -l app=mongo -n ai-jobs` → après recréation, les données sont toujours là (PVC).

## Nettoyage
```bash
kubectl delete namespace ai-jobs      # supprime tout
# le PVC est supprimé avec le namespace ; les données sont effacées
```

## Note sur le CSV
Le CSV n'est pas inclus dans l'image (contexte de build = `app/`). Il est injecté via un
ConfigMap créé à l'étape 4. Un ConfigMap est limité à ~1 Mio ; le dataset (~384 Kio) tient.
Pour un fichier plus gros, il faudrait un PVC + un Pod qui copie le fichier, ou un initContainer.
