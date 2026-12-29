# Microservices on Kubernetes (Python/FastAPI, Docker, kind, GitHub Actions)

[Português](#português) · [English](#english)

---

## Português

Projeto pequeno de portfólio (nível júnior): **2 microsserviços em Python (FastAPI)** que conversam por HTTP, empacotados com **Docker**, implantados com **manifestos Kubernetes** num cluster local **kind**, com **testes** e um pipeline **GitHub Actions** (testes → teste no Kubernetes → publicação das imagens).

```mermaid
flowchart LR
  U[cliente] -->|POST /orders| O[orders-service x2]
  O -->|GET /products/id| C[catalog-service x2]
  O --> P[(PostgreSQL StatefulSet + PVC)]
```

- **catalog-service**: lista de produtos (sem estado). `GET /products`, `GET /products/{id}`, `GET /health`.
- **orders-service**: cria pedidos consultando o catálogo (o preço vem **sempre do catálogo**, nunca do cliente) e grava no PostgreSQL. `POST /orders`, `GET /orders`, `GET /orders/{id}`, `GET /health` (liveness), `GET /ready` (readiness: banco ok).
- Se o catálogo cair, `orders` responde **503** e não salva nada.

### Stack real
Python 3.12, FastAPI, httpx, psycopg 3, PostgreSQL 16, pytest · Docker · Kubernetes (Deployments, StatefulSet com volume persistente, Services, Secret, probes, requests/limits, `runAsNonRoot`, kustomize) · kind v0.27 (Kubernetes 1.32) · GitHub Actions · GHCR.

### Como rodar
```bash
# sem Kubernetes
docker compose up --build            # catalog: :8001, orders: :8002 (executado: criar e listar pedido)

# testes unitários + repositório contra PostgreSQL real (só Docker)
bash scripts/test.sh

# deploy num cluster kind + testes de verdade no cluster (precisa de docker, kind e kubectl)
bash scripts/kind-test.sh            # KEEP=1 mantém o cluster; REUSE=1 reaproveita
```
Para só aplicar: `kind create cluster --config kind/kind-config.yaml`, `docker build` das duas imagens como `catalog:dev` e `orders:dev`, `kind load docker-image ...`, `kubectl apply -k k8s`.

### O que foi realmente executado (Windows 11 + Docker Desktop, kind v0.27, 2 nós)
- **19 testes pytest passando**: 5 do catálogo; 14 do orders (9 unitários com catálogo simulado e repositório em memória + 5 contra um **PostgreSQL real**, inclusive 8 réplicas criando a tabela ao mesmo tempo).
- **`scripts/kind-test.sh` passou do zero num cluster novo** (build das imagens, cluster de 2 nós, `kubectl apply -k k8s`) e verificou: criar pedido (201, total correto), produto inexistente (404), quantidade inválida (422), catálogo derrubado (`scale=0` → **503** e nada salvo; volta ao normal ao reescalar), pods do orders apagados (o Service continua), e **os dados continuam depois de apagar o pod do PostgreSQL** (volume persistente). Pods sem reinícios; containers rodam como uid 10001.
- **Testes de mutação manuais** (quebrei o código de propósito): remover o 404, engolir a falha do catálogo, total errado, aceitar erro 500 do catálogo, remover o lock da criação da tabela. Todos foram pegos pelos testes.
- Esses testes de cluster acharam **dois bugs reais** que corrigi: (1) o orders esperava o Postgres antes de abrir a porta e o Kubernetes o reiniciava; (2) duas réplicas criando a tabela ao mesmo tempo (agora com lock consultivo).

### Limites (o que NÃO foi feito ou testado)
- **O workflow `.github/workflows/ci.yml` nunca foi observado rodando no GitHub.** Ele chama os mesmos scripts que rodei localmente. A etapa de publicação (GHCR) nunca foi executada.
- **"CD" aqui = publicar as imagens no GHCR.** Não há deploy automático em nenhum cluster.
- **OpenShift: NÃO testado.** Os containers rodam como não-root, sem UID fixo no manifesto, mas não afirmo compatibilidade com OpenShift.
- Só testei em **kind** (Docker Desktop no Windows). Não usei minikube, nem cluster na nuvem; sem Ingress, HPA, NetworkPolicy, TLS ou monitoramento.
- A senha do banco em `k8s/postgres.yaml` e no compose é **placeholder de desenvolvimento**; num cluster real viria de um gerenciador de segredos.
- Uma conexão curta por requisição (sem pool); sem autenticação nos serviços; sem migrations (tabela criada no boot); o catálogo é uma lista fixa em código.

---

## English

A small junior-level portfolio project: **2 Python (FastAPI) microservices** that talk over HTTP, packaged with **Docker**, deployed with **Kubernetes manifests** to a local **kind** cluster, with **tests** and a **GitHub Actions** pipeline (tests → test on Kubernetes → image publishing).

- **catalog-service**: product list (stateless). `GET /products`, `GET /products/{id}`, `GET /health`.
- **orders-service**: creates orders by asking the catalog (the price **always comes from the catalog**, never from the client) and stores them in PostgreSQL. `POST /orders`, `GET /orders`, `GET /orders/{id}`, `GET /health` (liveness), `GET /ready` (readiness: database ok).
- If the catalog is down, `orders` answers **503** and saves nothing.

### Real stack
Python 3.12, FastAPI, httpx, psycopg 3, PostgreSQL 16, pytest · Docker · Kubernetes (Deployments, StatefulSet with a persistent volume, Services, Secret, probes, requests/limits, `runAsNonRoot`, kustomize) · kind v0.27 (Kubernetes 1.32) · GitHub Actions · GHCR.

### Run it
```bash
docker compose up --build            # no Kubernetes; catalog :8001, orders :8002
bash scripts/test.sh                 # unit tests + repository tests against a real PostgreSQL (Docker only)
bash scripts/kind-test.sh            # deploy to a kind cluster and test it for real (needs docker, kind, kubectl)
```

### What was actually run (Windows 11 + Docker Desktop, kind v0.27, 2 nodes)
- **19 pytest tests passing**: 5 for catalog; 14 for orders (9 unit tests with a fake catalog and in-memory repository + 5 against a **real PostgreSQL**, including 8 replicas creating the table at the same time).
- **`scripts/kind-test.sh` passed from scratch on a fresh cluster** (image build, 2-node cluster, `kubectl apply -k k8s`) and verified: create order (201, right total), unknown product (404), invalid quantity (422), catalog scaled to 0 (**503** and nothing saved; recovers when scaled back), orders pods deleted (the Service keeps working), and **data still there after deleting the PostgreSQL pod** (persistent volume). No pod restarts; containers run as uid 10001.
- **Manual mutation checks** (I broke the code on purpose): removed the 404, swallowed the catalog failure, wrong total, accepted a 500 from the catalog, removed the schema lock. All were caught by the tests.
- The cluster tests found **two real bugs** that I fixed: (1) orders waited for Postgres before opening its port and Kubernetes restarted it; (2) two replicas creating the table at the same time (now guarded with an advisory lock).

### Limits (what was NOT done or tested)
- **The GitHub Actions workflow was never observed running on GitHub.** It calls the same scripts I ran locally. The publish step (GHCR) was never executed.
- **"CD" here = publishing images to GHCR.** There is no automatic deploy to any cluster.
- **OpenShift: NOT tested.** Containers run as non-root with no fixed UID in the manifest, but I do not claim OpenShift compatibility.
- Only tested on **kind** (Docker Desktop on Windows). No minikube, no cloud cluster; no Ingress, HPA, NetworkPolicy, TLS or monitoring.
- The database password in `k8s/postgres.yaml` and in compose is a **development placeholder**; a real cluster would use a secret manager.
- One short connection per request (no pool); no authentication between services; no migrations (table created at boot); the catalog is a fixed list in code.
