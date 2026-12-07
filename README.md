# TechStore: Django + MySQL e-commerce with a Docker / Jenkins / Kubernetes CI/CD pipeline

TechStore is an electronics shop (laptops, smartphones, headphones, smartwatches, accessories) with registration, login, search, cart and a simulated checkout. It is also a complete DevOps demonstration: a push to GitHub makes Jenkins build a Docker image, test it, publish it to Docker Hub and roll it out to Kubernetes (K3s) on an AWS EC2 server.

> **Status note.** The code was written and checked for syntax, YAML validity and cross-file consistency, but **I could not run Django, Docker, Jenkins or Kubernetes where it was written**. Nothing here has been run against a real MySQL, built as an image, or deployed. Follow the "Verify each stage" checklist below and treat any failure as normal first-run debugging (see Troubleshooting).

## Contents
1. [Objectives](#1-objectives) · 2. [Technology stack](#2-technology-stack) · 3. [Architecture](#3-architecture) · 4. [Database design](#4-database-design) · 5. [Folder structure](#5-folder-structure)
6. [Run it locally (fastest first)](#6-run-it-locally) · 7. [Docker commands](#7-docker-commands) · 8. [GitHub setup](#8-github-setup) · 9. [AWS EC2 setup](#9-aws-ec2-setup) · 10. [Jenkins setup](#10-jenkins-setup)
11. [Kubernetes deployment](#11-kubernetes-deployment-manual-check) · 12. [The CI/CD pipeline](#12-the-cicd-pipeline) · 13. [Demo: a live code change](#13-demo-a-live-code-change) · 14. [Testing](#14-testing) · 15. [Troubleshooting](#15-troubleshooting) · 16. [Screenshots](#16-screenshots)

---

## 1. Objectives
- Build a responsive, full-stack store (Django templates + CSS + JS, MySQL).
- Containerise it with Docker and publish versioned images (`techstore:v<BUILD_NUMBER>`) to Docker Hub.
- Automate build, test, push and deploy with a declarative Jenkinsfile.
- Run Django and MySQL on Kubernetes (K3s) with persistent storage, health checks, rolling updates and service discovery.
- Host everything on one economical AWS EC2 instance.

## 2. Technology stack
| Layer | Tools |
|---|---|
| Frontend | HTML5, CSS3, JavaScript (Django templates) |
| Backend | Python 3.11, Django 4.2 LTS, Gunicorn, WhiteNoise |
| Database | MySQL 8 |
| DevOps | GitHub, Docker, Docker Hub, Jenkins, Kubernetes (K3s), kubectl, AWS EC2 (Ubuntu) |

## 3. Architecture
```
Developer ─push─▶ GitHub ─poll/webhook─▶ Jenkins (on EC2)
                                           │ 1 checkout  2 docker build  3 tests
                                           │ 4 docker login  5 docker push
                                           ▼
                                      Docker Hub  ◀──── image pulled by K3s
                                           │
                       kubectl apply + set image + rollout status
                                           ▼
        ┌──────────────────── K3s on the same EC2 instance ────────────────────┐
        │  Service techstore-django (NodePort 30080)                            │
        │        └─▶ Pod: init container "migrate" → container "techstore"      │
        │                          │  DB_HOST=techstore-mysql                   │
        │  Service techstore-mysql (ClusterIP, internal only)                   │
        │        └─▶ Pod: mysql:8.0 ──▶ PersistentVolumeClaim (2Gi)             │
        └───────────────────────────────────────────────────────────────────────┘
                                           ▼
                        Browser: http://<EC2-public-IP>:30080
```
MySQL is never exposed outside the cluster.

## 4. Database design
```
Category 1───* Product 1───* CartItem *───1 Cart 1───1 User
                   │                                    │
                   └───* OrderItem *───1 Order *────────┘ (User 1───* Order)
```
| Model | Key fields |
|---|---|
| Category | name, slug, description |
| Product | category (FK), name, slug, description, price (> 0), stock, image_url (optional), featured, trending |
| Cart | user (one-to-one) |
| CartItem | cart (FK), product (FK), quantity (>= 1); unique per cart and product |
| Order | order_id (unique, e.g. `TS-3F9A1C07BD`), user (FK), status, total, delivery details |
| OrderItem | order (FK), product (FK), product_name and price (snapshot at purchase), quantity |

Users are Django's built-in `User` (passwords hashed with PBKDF2). Checkout runs in one database transaction that locks the product rows, re-checks stock, creates the order, reduces stock and empties the cart, so stock and orders can't drift apart.

## 5. Folder structure
```
TechStore/
├── app/                      Django project (build context for Docker)
│   ├── Dockerfile  .dockerignore  requirements.txt  manage.py
│   ├── config/               settings.py (all config from env vars), urls.py, wsgi.py
│   ├── store/                models, views, forms, services (checkout), admin, tests, migrations
│   │   └── management/commands/   wait_for_db, seed_products, ensure_superuser
│   ├── templates/            base.html and store/*.html
│   └── static/               css/, js/, images/ (generated SVG artwork)
├── database/init.sql         creates the database (docker-compose / manual MySQL)
├── k8s/                      mysql-pvc, mysql-deployment, django-deployment, services
│   └── templates/secrets.yaml.template   documentation only; NOT applied
├── scripts/                  create-secrets.sh, deploy-manual.sh
├── docker-compose.yml        run Django + MySQL locally with one command
├── Jenkinsfile  .env.example  .gitignore  README.md
```
Differences from the original brief: `k8s/secrets.yaml` is replaced by `scripts/create-secrets.sh` plus a template, because `kubectl apply -f k8s/` runs on every build and would otherwise overwrite the real secret with placeholders. I also added `docker-compose.yml`, `scripts/` and health endpoints (`/healthz/`, `/readyz/`).

## 6. Run it locally
Pick **one**.

### Option A: quickest look (Python only, SQLite, no MySQL, no Docker)
```bash
cd app
python3 -m venv venv
source venv/bin/activate            # Windows PowerShell: venv\Scripts\Activate.ps1
pip install Django==4.2.16 gunicorn==22.0.0 whitenoise==6.7.0     # skips mysqlclient, not needed for SQLite
export DB_ENGINE=sqlite DJANGO_DEBUG=True          # PowerShell: $env:DB_ENGINE="sqlite"; $env:DJANGO_DEBUG="True"
python manage.py migrate
python manage.py seed_products
python manage.py createsuperuser
python manage.py runserver
```
Open http://127.0.0.1:8000 and http://127.0.0.1:8000/admin/.

### Option B: full stack with MySQL (Docker Desktop or Docker Engine + Compose)
```bash
cp .env.example .env          # then edit .env and change every CHANGE-... value
docker compose up --build
```
Open http://localhost:8000 (admin login = the `DJANGO_SUPERUSER_*` values in `.env`). Stop with `Ctrl+C`; `docker compose down -v` also deletes the database volume.

### Option C: Django on your machine + MySQL installed on your machine
1. `sudo mysql < database/init.sql`, then create the user as shown in the comments of that file.
2. `pip install -r app/requirements.txt` (needs `sudo apt install -y python3-dev build-essential default-libmysqlclient-dev pkg-config` on Ubuntu).
3. Export `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST=127.0.0.1`, `DJANGO_DEBUG=True`, then run `migrate`, `seed_products`, `createsuperuser`, `runserver`.

## 7. Docker commands
```bash
docker build -t YOUR_DOCKERHUB_USERNAME/techstore:v1 ./app      # build the image
docker run --rm YOUR_DOCKERHUB_USERNAME/techstore:v1 python manage.py test   # run the tests in the image
docker login -u YOUR_DOCKERHUB_USERNAME                         # paste an access token as the password
docker push YOUR_DOCKERHUB_USERNAME/techstore:v1
```
Create a **public** repository named `techstore` on https://hub.docker.com first. (K3s pulls images anonymously; a private repo would need an `imagePullSecret`.)

## 8. GitHub setup
```bash
git init && git add . && git commit -m "TechStore initial commit"
git branch -M main
git remote add origin https://github.com/YOUR_GITHUB_USERNAME/techstore-devops.git
git push -u origin main
```
Create the empty `techstore-devops` repository on GitHub first. Check that `.env` did not get committed (`git ls-files | grep .env` should only show `.env.example`). A **public** repo is simplest for Jenkins; for a private one add a GitHub token as a Jenkins credential.

## 9. AWS EC2 setup
Use one Ubuntu 22.04 or 24.04 instance. **t3.medium (2 vCPU, 4 GB)** and a **20 GB** disk is a comfortable minimum for Jenkins + Docker builds + K3s + MySQL together. A t3.small can work if you add swap, but builds will be slow.

### 9.1 Launch
EC2 Console → Launch instance → Ubuntu Server, t3.medium, create a key pair (`.pem`), storage 20 GB gp3.

### 9.2 Security group (inbound rules)
| Port | Purpose | Source |
|---|---|---|
| 22 | SSH | **My IP only** |
| 8080 | Jenkins UI | **My IP only** (add GitHub's webhook IPs only if you use webhooks) |
| 30080 | TechStore website (NodePort) | 0.0.0.0/0 |
| 3306, 6443 | MySQL, Kubernetes API | **do not open** |

### 9.3 Connect
```bash
chmod 400 your-key.pem
ssh -i your-key.pem ubuntu@EC2_PUBLIC_IP
```

### 9.4 Install Java and Jenkins
```bash
sudo apt update
sudo apt install -y fontconfig openjdk-17-jre git curl
java -version
sudo wget -O /usr/share/keyrings/jenkins-keyring.asc https://pkg.jenkins.io/debian-stable/jenkins.io-2023.key
echo "deb [signed-by=/usr/share/keyrings/jenkins-keyring.asc] https://pkg.jenkins.io/debian-stable binary/" | sudo tee /etc/apt/sources.list.d/jenkins.list > /dev/null
sudo apt update && sudo apt install -y jenkins
sudo systemctl enable --now jenkins
```
If the key URL has changed, copy the current commands from https://www.jenkins.io/doc/book/installing/linux/.

### 9.5 Install Docker
```bash
sudo apt install -y docker.io
sudo usermod -aG docker ubuntu
sudo usermod -aG docker jenkins     # lets Jenkins run docker commands
sudo systemctl enable --now docker
```

### 9.6 Install K3s (lightweight Kubernetes) and kubectl
```bash
curl -sfL https://get.k3s.io | sh -
sudo k3s kubectl get nodes          # wait until the node shows Ready
```
The installer also provides the `kubectl` command.

### 9.7 Let `ubuntu` and Jenkins use kubectl
```bash
# for your own login
mkdir -p ~/.kube
sudo cp /etc/rancher/k3s/k3s.yaml ~/.kube/config
sudo chown ubuntu:ubuntu ~/.kube/config && chmod 600 ~/.kube/config
echo 'export KUBECONFIG=$HOME/.kube/config' >> ~/.bashrc && source ~/.bashrc

# for Jenkins (the Jenkinsfile expects /var/lib/jenkins/.kube/config)
sudo mkdir -p /var/lib/jenkins/.kube
sudo cp /etc/rancher/k3s/k3s.yaml /var/lib/jenkins/.kube/config
sudo chown -R jenkins:jenkins /var/lib/jenkins/.kube && sudo chmod 600 /var/lib/jenkins/.kube/config

sudo systemctl restart jenkins      # picks up the new docker group
sudo -u jenkins docker ps           # must work
sudo -u jenkins KUBECONFIG=/var/lib/jenkins/.kube/config kubectl get nodes    # must work
```

### 9.8 Why these permissions (and the risk)
- Membership of the `docker` group is effectively root on the server. That is acceptable for a one-instance demo; it is why SSH and port 8080 are limited to your IP.
- The copied kubeconfig gives Jenkins cluster-admin rights. A production setup would use a namespaced ServiceAccount with limited rights.
- Jenkins reaches Kubernetes simply because it runs on the same machine: the kubeconfig points at `https://127.0.0.1:6443`.

## 10. Jenkins setup
1. Open `http://EC2_PUBLIC_IP:8080`. Unlock with `sudo cat /var/lib/jenkins/secrets/initialAdminPassword`, install the suggested plugins, create an admin user.
2. **Credentials**: Manage Jenkins → Credentials → Global → Add → *Username with password*. Username = Docker Hub username, password = a Docker Hub **access token**, **ID = `docker`**.
3. **Pipeline**: New Item → name `techstore` → *Pipeline* → Pipeline definition *Pipeline script from SCM* → SCM *Git* → your repo URL → branch `*/main` → Script Path `Jenkinsfile`.
4. Build once with **Build Now** (after steps 11.1 and 11.2 are done).
5. *Optional webhook*: GitHub repo → Settings → Webhooks → `http://EC2_PUBLIC_IP:8080/github-webhook/` (needs the GitHub plugin and port 8080 open to GitHub). Without it, the Jenkinsfile polls GitHub every ~2 minutes.

## 11. Kubernetes deployment (manual check)
Do this once on the server **before** relying on Jenkins. It proves the cluster and manifests work.

**11.1 Create the secret (passwords never go to Git):**
```bash
./scripts/create-secrets.sh          # asks for a website admin password, generates DB passwords and Django key
```
**11.2 Push a first image** (from your computer or the server): `docker build`, `docker login`, `docker push` as in section 7 with tag `v1`.
**11.3 Deploy:**
```bash
./scripts/deploy-manual.sh YOUR_DOCKERHUB_USERNAME v1
kubectl get pods,svc,pvc
```
Open `http://EC2_PUBLIC_IP:30080`. Log into `/admin/` with the admin user you chose.

Useful checks: `kubectl logs deploy/techstore-django -c migrate` (migration output), `kubectl logs deploy/techstore-django`, `kubectl describe pod -l app=techstore-django`.

**Persistence check:** register a user, run `kubectl delete pod -l app=techstore-mysql`, wait for the new pod, log in again. The user is still there because the data lives on the PVC.

## 12. The CI/CD pipeline
| # | Stage | What it does |
|---|---|---|
| 1 | Checkout SCM | Gets the latest code from GitHub |
| 2 | Build Docker Image | `docker build -t <user>/techstore:v<BUILD_NUMBER> ./app` |
| 3 | Run Tests | Runs `manage.py test` inside the new image; a failure stops the pipeline before anything is published |
| 4 | Docker Login | Logs in with credential `docker` (secret passed through stdin, masked in logs) |
| 5 | Push to Docker Hub | Pushes the versioned image |
| 6 | Apply Kubernetes | Checks the secret exists, puts the image name into the workspace copy of the manifest, runs `kubectl apply -f k8s/` |
| 7 | Update Image | `kubectl set image` for container `techstore` and init container `migrate` → rolling update |
| 8 | Rollout Status | `kubectl rollout status --timeout=300s` fails the build if the new pod never becomes ready |

On a failure after deployment started, the pipeline prints diagnostics and runs `kubectl rollout undo`. A failure before that (build or tests) leaves the running site untouched.

Names that must stay identical in `Jenkinsfile` and `k8s/django-deployment.yaml`: deployment `techstore-django`, container `techstore`, init container `migrate`.

**How one deployment works:** the new pod first runs the `migrate` init container (waits for MySQL, applies migrations, seeds products only if missing, creates the admin if missing). Only then does the app container start. The readiness probe (`/readyz/`, checks MySQL) keeps traffic on the old pod until the new one is ready (`maxUnavailable: 0`).

**Pod replication:** `kubectl scale deployment techstore-django --replicas=2` (fine for a demo; with several replicas the init containers run in parallel, which is safe because migrations lock and the seed command only adds missing rows).

## 13. Demo: a live code change
1. Open `app/config/settings.py` and change `SITE_TAGLINE` (it appears in the page title and hero text), e.g. to `"Fresh tech, version two"`.
2. `git add . && git commit -m "Change tagline" && git push`
3. Within ~2 minutes Jenkins starts a new build (or click Build Now). Watch the stages and the Build History.
4. Docker Hub now has a new tag (`v2`, `v3`, ...). On the server: `kubectl get pods -w` shows the old pod replaced by a new one, and `kubectl rollout history deployment/techstore-django` lists revisions.
5. Reload `http://EC2_PUBLIC_IP:30080`: the new title and text are live. Capture screenshots of each step for your report.

## 14. Testing
```bash
cd app && python manage.py test -v 2          # uses SQLite automatically, no MySQL needed
docker run --rm YOUR_DOCKERHUB_USERNAME/techstore:v1 python manage.py test   # same, inside the image
```
Covered: catalogue, search, category filter, price sorting, empty results, registration validation and duplicates, login by username or email, logout, login-protected pages, cart quantity rules and stock limits, transactional checkout (stock reduced, cart emptied, rollback on failure), order privacy, health endpoints.

Manual smoke test: browse products → search "laptop" → register → log in → add to cart → change quantities → checkout → see confirmation and order in the dashboard → check stock fell in `/admin/`.

## 15. Troubleshooting
| Symptom | Likely cause and fix |
|---|---|
| `pip install mysqlclient` fails | Install `python3-dev build-essential default-libmysqlclient-dev pkg-config`. Or use Option A (SQLite) for local work. |
| `Access denied for user` | `.env` / Secret password differs from the one MySQL first started with. MySQL keeps the first password in its volume. Delete the volume (`docker compose down -v`, or delete the PVC) and start again. |
| Site shows no CSS | Run `python manage.py collectstatic` or set `DJANGO_DEBUG=True` locally. In Docker this runs at build time. |
| `DisallowedHost` | Add your host to `DJANGO_ALLOWED_HOSTS` (the Kubernetes manifest uses `*`). |
| Jenkins: `permission denied ... docker.sock` | `sudo usermod -aG docker jenkins` then `sudo systemctl restart jenkins`. |
| Jenkins: kubectl `connection refused` / `no configuration` | Check `/var/lib/jenkins/.kube/config` exists, owned by `jenkins`, and `KUBECONFIG` in the Jenkinsfile matches. |
| Pipeline fails at Apply: "Secret not found" | Run `./scripts/create-secrets.sh` on the server. |
| Pod `ImagePullBackOff` | Wrong Docker Hub username/tag, or the repo is private. Make it public. |
| Pod `Init:Error` / `CrashLoopBackOff` | `kubectl logs <pod> -c migrate` (migration or DB error). Wait for MySQL: `kubectl get pods`. |
| Rollout times out | `kubectl describe pod -l app=techstore-django`; usually a failing readiness probe (database unreachable) or memory pressure on a small instance. |
| Node `NotReady` / pods `Pending` | Out of memory or disk. Use a t3.medium and 20 GB. |
| Can't open the site | Security group must allow TCP 30080; use `http://` not `https://`. |

## 16. Screenshots
Add your own here for the report:
- [ ] Home page, products page with search, product detail
- [ ] Register, login, cart, checkout, order confirmation, dashboard, Django admin
- [ ] GitHub repository
- [ ] Docker Hub repository showing versioned tags
- [ ] Jenkins pipeline stage view and build history
- [ ] `kubectl get pods,svc,pvc` output
- [ ] Live site on `http://EC2_PUBLIC_IP:30080` before and after the demo change

## Security notes
No credentials are stored in the repo. Database and Django secrets live only in the Kubernetes Secret and in your local `.env` (git-ignored). Jenkins gets Docker Hub access through a credential. Checkout is simulated and takes no payments.
