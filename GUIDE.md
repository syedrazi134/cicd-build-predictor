# Lab Assignment 3: CI/CD Build Failure Prediction on AWS EC2 (Step-by-Step Guide)

CSC336 Parallel and Distributed Computing (DevOps)

Everything runs on **one AWS EC2 Ubuntu instance**: Docker, Docker Compose, Jenkins, model training and deployment. Your own computer is only used to open a browser (AWS Console, GitHub, Jenkins UI). No software has to be installed on it.

---

## 0. The big picture

```
                         GitHub repo (code + model.pkl + test data)
                          │                          │
          Jenkins on EC2 ─┘                          └─ GitHub Actions
          (part c)                                      (part d)
   1 Build image on EC2                          1 Build image on GitHub runner
   2 Push to Docker Hub  ──► Docker Hub ◄──       2 Push to Docker Hub
   3 docker compose up on EC2                     3 SSH into EC2 → docker compose up

  On EC2:  ./test/input  ──mount──►  /input/data           (container)
           ./test/output ◄──mount──  /output/predictions.csv
```

| Term | Meaning in this lab |
|---|---|
| EC2 instance | A virtual Linux server in AWS where Docker and Jenkins run |
| Security group | EC2's firewall; we open port 22 (SSH) and 8080 (Jenkins) |
| Key pair (.pem) | Private key used to SSH into EC2; also used by GitHub Actions to deploy |
| Random Forest | Many decision trees vote; majority wins |
| Features | `changed_files, build_duration, previous_test_failures, dependency_changes, previous_build_errors` |
| Target | `build_status` (1 = success, 0 = failure). **Excluded from inputs at inference.** `build_id` is only an ID. |
| Docker image / container | Packaged app / running instance of it |
| Volume mount | Links an EC2 folder to a container folder |
| Docker Hub | Online registry for the image |

---

## 1. Accounts you need

1. **AWS account** (AWS Academy / Learner Lab is fine).
2. **Docker Hub**: hub.docker.com. Then go to *Account Settings → Personal access tokens → Generate* (Read & Write) and copy the token.
3. **GitHub**: create a **public** repo named `cicd-build-predictor` (empty, no README).

---

## 2. Launch the EC2 instance

AWS Console → **EC2 → Launch instance**:

| Setting | Value |
|---|---|
| Name | `cicd-lab3` |
| AMI | **Ubuntu Server 24.04 LTS** (64-bit x86) |
| Instance type | **t3.medium** recommended (Jenkins + Docker builds need about 4 GB of RAM). On free tier use **t3.micro / t2.micro**: the setup script adds 2 GB swap, but builds will be slow. |
| Key pair | *Create new key pair* → `cicd-lab3-key`, RSA, **.pem** → download and keep it safe |
| Network settings → Edit | Allow **SSH (22)** from Anywhere 0.0.0.0/0 (GitHub Actions needs to reach it). Add rule: **Custom TCP 8080**, source 0.0.0.0/0 (Jenkins UI) |
| Storage | **20 GiB** gp3 (the 8 GB default fills up with Docker images) |

Click **Launch instance**, then copy its **Public IPv4 address**.

> The public IP changes every time you **stop/start** the instance. If that happens, update the `EC2_HOST` GitHub secret and use the new Jenkins URL. (Or attach an **Elastic IP** to keep it fixed.)

📸 *Screenshots: instance summary (running), security group inbound rules.*

### Connect to the instance
Easiest, browser only: select the instance → **Connect → EC2 Instance Connect → Connect**. A terminal opens in your browser.

(Alternative with SSH: `ssh -i cicd-lab3-key.pem ubuntu@<PUBLIC-IP>`)

All commands below run **in this EC2 terminal**.

---

## 3. Put the project on GitHub (from the browser)

1. Unzip `cicd-build-predictor.zip` on your computer.
2. Open your empty GitHub repo → **uploading an existing file** → drag **all files and folders inside** `cicd-build-predictor/` → **Commit changes**.
3. Check that the `.github/workflows/cicd.yml` file got uploaded. Hidden folders (starting with `.`) are sometimes skipped. If it's missing: **Add file → Create new file** → type the name `.github/workflows/cicd.yml` → paste the file contents → commit. Do the same for `.dockerignore` and `.gitignore` if missing.
4. Edit `Jenkinsfile` and `docker-compose.yml` on GitHub (pencil icon) and replace `yourdockerhubuser` with **your Docker Hub username**. Commit.

📸 *Screenshot: repo file list.*

---

## 4. Install Docker, Compose and Jenkins on EC2

In the EC2 terminal:
```bash
git clone https://github.com/<your-github-user>/cicd-build-predictor.git
cd cicd-build-predictor
bash ec2-setup.sh
```
`ec2-setup.sh` does the following:
1. Adds 2 GB **swap** so small instances don't run out of memory.
2. Installs `git`, `python3-venv`, **Java 21** (Jenkins needs it).
3. Installs **Docker Engine + Docker Compose plugin** from Docker's official repo.
4. Installs **Jenkins LTS** from the official Jenkins repo and starts it on port 8080.
5. Adds the `ubuntu` and `jenkins` users to the `docker` group, so they can run Docker without `sudo`. (Without this, Jenkins fails with `permission denied ... docker.sock`.)
6. Prints the **Jenkins initial admin password**. Copy it.

Then **exit and reconnect** (so the new docker group applies) and verify:
```bash
docker --version
docker compose version
docker run hello-world
sudo systemctl status jenkins --no-pager
```
📸 *Screenshot: versions + hello-world output.*

---

## 5. Train the model on EC2 (creates `model.pkl`)

A trained `model.pkl` is already in the repo. Retrain anyway so you understand the process and get screenshots:
```bash
cd ~/cicd-build-predictor
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python train_model.py
deactivate
```
What `train_model.py` does:
1. Loads 1,000 training rows (572 success / 428 failure).
2. `X` = 5 feature columns, `y` = `build_status`.
3. 80/20 train/validation split (`stratify=y`).
4. Trains `RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42)`.
5. Prints accuracy, confusion matrix, report, feature importance.
6. Retrains on all rows and saves `{"model", "features"}` to `model.pkl` with `joblib`.

Expected key lines:
```
Validation accuracy: 1.000
  build_duration           0.250
  changed_files            0.229
Saved trained model to model.pkl
```
> `requirements.txt` pins the **same library versions** for training and for the container. That's why the pickle loads correctly inside Docker (reproducibility).

If you retrained, push the new model to GitHub so the pipelines use it:
```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
git add model.pkl && git commit -m "Retrain model on EC2" && git push
```
(For the password, GitHub requires a **Personal Access Token**: GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic), scope `repo`.)

📸 *Screenshot: training output.*

---

## 6. How `inference.py` works

1. `joblib.load("/app/model.pkl")` loads the model and its feature list.
2. Reads `/input/data/cicd_build_test_data.csv` (or any CSV in that folder).
3. `X = df[features]` keeps only the 5 features, so **`build_status` is excluded**.
4. `predict` gives 0/1, and `predict_proba` gives the probability of success.
5. Saves `/output/predictions.csv`: `build_id, predicted_build_status, prediction_label, success_probability, actual_build_status`.
6. Prints test accuracy (the test file includes true labels): **0.670**.

> **Report discussion:** 100% validation accuracy versus 67% on the test file. The test data follows a different pattern from the training data (**dataset shift**). The model fits the training distribution perfectly but doesn't generalise fully.

---

## 7. Part (a): Dockerfile [1 mark]

```dockerfile
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY model.pkl .
COPY inference.py .
RUN mkdir -p /input/data /output
CMD ["python", "inference.py"]
```
- `FROM`: small official Python base image.
- `ENV`: no `.pyc` files; logs print immediately in Jenkins/GitHub.
- `WORKDIR /app`: working folder.
- `COPY requirements.txt` then **`RUN pip install`**: the dependency step the question asks for. It's placed before the code so Docker caches this layer.
- `COPY model.pkl / inference.py`: the model and script.
- `mkdir /input/data /output`: the mount points.
- `CMD`: runs inference on start.

`.dockerignore` keeps venv, data, CI files and the setup script out of the image.

Test on EC2:
```bash
cd ~/cicd-build-predictor
docker build -t cicd-build-predictor:latest .
docker images
```
📸 *Screenshot.*

---

## 8. Part (b): Docker Compose [1 mark]

```yaml
services:
  cicd-predictor:
    image: ${DOCKERHUB_USER:-yourdockerhubuser}/cicd-build-predictor:${IMAGE_TAG:-latest}
    build: .
    container_name: cicd-build-predictor
    volumes:
      - ./test/input:/input/data
      - ./test/output:/output
    restart: "no"
```
- `image:` is the Docker Hub name. `${VAR:-default}` lets Jenkins/GitHub pass the exact tag.
- `build: .` allows a local build with `--build`.
- **`volumes`** (the core of part b):
  - `./test/input → /input/data`: test samples go in.
  - `./test/output → /output`: `predictions.csv` comes out onto EC2.
- `restart: "no"`: a batch job that runs once and exits.

Test on EC2:
```bash
docker compose up --build
cat test/output/predictions.csv | head
docker compose down
```
📸 *Screenshot: compose logs + predictions file.*

---

## 9. Part (c): Jenkins pipeline on EC2 [4 marks]

### 9.1 First-time Jenkins setup
1. Browser: `http://<EC2-PUBLIC-IP>:8080`
2. Paste the initial admin password (`sudo cat /var/lib/jenkins/secrets/initialAdminPassword`).
3. **Install suggested plugins**, then create the admin user.
4. *Manage Jenkins → Plugins → Available*: install **Docker Pipeline** (Git and Pipeline come with the suggested plugins).

### 9.2 Docker Hub credentials in the Jenkins Credentials Manager
*Manage Jenkins → Credentials → System → Global credentials → Add Credentials*
- Kind: **Username with password**
- Username: Docker Hub username · Password: Docker Hub **access token**
- **ID: `dockerhub-creds`** (must match the Jenkinsfile)

📸 *Screenshot.*

### 9.3 Create the pipeline job
*New Item* → `cicd-build-predictor` → **Pipeline** → OK →
Pipeline section: **Pipeline script from SCM** → Git → `https://github.com/<you>/cicd-build-predictor.git` → Branch `*/main` → Script Path `Jenkinsfile` → Save → **Build Now**.

### 9.4 The stages
```groovy
environment {
    DOCKERHUB_USER = 'yourdockerhubuser'
    IMAGE_NAME     = "${DOCKERHUB_USER}/cicd-build-predictor"
    IMAGE_TAG      = "v${BUILD_NUMBER}"
}
```
| Stage | Command | Purpose |
|---|---|---|
| Checkout | `checkout scm` | Jenkins pulls the repo onto EC2 |
| **Build Docker Image** | `docker build -t $IMAGE_NAME:$IMAGE_TAG -t $IMAGE_NAME:latest .` | Uses the Dockerfile; tags `v<build#>` and `latest` |
| **Push Docker Image** | `withCredentials(usernamePassword('dockerhub-creds'))` → `docker login --password-stdin` → `docker push` | Credentials come from the Credentials Manager and are masked as `****` in logs |
| **Deploy Application** | `docker compose pull` → `docker compose up --abort-on-container-exit` | Runs the container **on the EC2 instance** with the volume mounts. Jenkins exports `DOCKERHUB_USER`/`IMAGE_TAG`, so compose runs exactly the tag just pushed |

`post`: archives `predictions.csv` on the build page and runs `docker logout`.

Results on EC2: `/var/lib/jenkins/workspace/cicd-build-predictor/test/output/predictions.csv`

📸 *Screenshots: Stage View (all green), console log of each stage, `v1` tag on Docker Hub, archived predictions.*

*(Optional auto-trigger: GitHub repo → Settings → Webhooks → `http://<EC2-IP>:8080/github-webhook/`, and tick "GitHub hook trigger for GITScm polling" in the job.)*

---

## 10. Part (d): GitHub Actions deploying to EC2 [4 marks]

The **build** and **push** jobs run on GitHub's own runners. The **deploy** job SSHes into your EC2 instance and runs Docker Compose there.

### 10.1 Add GitHub Secrets
Repo → *Settings → Secrets and variables → Actions → New repository secret*:

| Secret | Value |
|---|---|
| `DOCKERHUB_USERNAME` | Docker Hub username |
| `DOCKERHUB_TOKEN` | Docker Hub access token |
| `EC2_HOST` | EC2 public IPv4 address |
| `EC2_USER` | `ubuntu` |
| `EC2_SSH_KEY` | The **entire contents** of `cicd-lab3-key.pem`, including the `-----BEGIN ... KEY-----` and `-----END ... KEY-----` lines (open it in Notepad and copy everything) |

📸 *Screenshot of the secrets list.*

### 10.2 The workflow jobs
1. **`build` (Build Docker Image)**: checkout → `docker build` → `docker save` to `image.tar` → upload as an artifact. Each job gets a fresh VM, so the image has to be handed over this way.
2. **`push` (Push Docker Image)**, `needs: build`: download → `docker load` → `docker/login-action` with **GitHub Secrets** → `docker push` tags `v<run#>` and `latest`.
3. **`deploy` (Deploy Application)**, `needs: push`: `appleboy/ssh-action` logs into EC2 with `EC2_HOST`/`EC2_USER`/`EC2_SSH_KEY`. On EC2 it clones or pulls the repo into `~/gha-deploy`, exports the tag, runs `docker compose pull` and `docker compose up`, and prints the predictions.

**Sequential order:** `needs: build` → `needs: push` makes the chain **build → push → deploy**. If one fails, the rest are skipped.

### 10.3 Run it
Push any commit to `main`, or go to *Actions → CI/CD Build Failure Predictor → Run workflow*.

Verify on EC2:
```bash
cat ~/gha-deploy/test/output/predictions.csv | head
docker images
```
📸 *Screenshots: workflow graph with 3 connected jobs, each job's log, predictions on EC2, new tag on Docker Hub.*

---

## 11. Report structure

1. Title page.
2. Introduction: the problem and the selected application.
3. Dataset & model: features, target, Random Forest, results, the dataset-shift discussion.
4. **Infrastructure**: AWS EC2 (instance type, AMI, security group rules), Docker, Compose, Docker Hub, Jenkins, GitHub Actions.
5. Implementation steps with screenshots (sections 2–10).
6. Complete scripts: Dockerfile, docker-compose.yml, Jenkinsfile, cicd.yml (inference.py, train_model.py, requirements.txt, ec2-setup.sh in an appendix).
7. Results and conclusion.

**After you finish: stop the EC2 instance** so it doesn't use up your credits.

---

## 12. Troubleshooting (EC2)

| Problem | Fix |
|---|---|
| Can't open `:8080` | Security group needs an inbound rule for TCP 8080; use `http://`, not https |
| `permission denied ... docker.sock` (Jenkins) | `sudo usermod -aG docker jenkins && sudo systemctl restart jenkins` |
| `permission denied ... docker.sock` (terminal) | Log out of EC2 and reconnect after the setup script |
| Build freezes / instance hangs | Out of memory: use t3.medium or check swap with `free -h` |
| `no space left on device` | Increase the EBS volume to 20 GB+, or run `docker system prune -af` |
| GitHub deploy: `ssh: handshake failed` / `unable to authenticate` | `EC2_SSH_KEY` must be the full .pem including BEGIN/END lines; `EC2_USER` = `ubuntu` |
| GitHub deploy: `i/o timeout` | Port 22 must be open to 0.0.0.0/0; `EC2_HOST` must be the *current* public IP |
| `denied: requested access to the resource is denied` | Image name must start with your Docker Hub username; token needs Read & Write |
| Unpickling / version warning | Retrain inside the venv created from `requirements.txt` |
| Credentials ID not found | Jenkins credential ID must be exactly `dockerhub-creds` |
