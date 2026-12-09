# Pendências para v2 (antes de produção)

> Este diretório contém itens planejados para a **v2** e pré-requisitos de entrada em produção. Ele fica intencionalmente separado de `docs/design/` para **não ser lido pelos agentes durante o desenvolvimento da v1**.

---

## Segurança e proteção da API

### 1. Rate limiting na entrada da API
- Implementar rate limiting por cliente, sessão e/ou apartamento antes da ida para produção.
- Aplicar na camada de gateway/`Ingress` ou em middleware da API.
- Ao escalar para múltiplas réplicas, usar contador compartilhado (ex.: Redis).
- Objetivo: proteger a API contra rajadas/abuso e preservar a cota do provedor de LLM.

### 2. Pentest (teste de intrusão)
- Executar pentest completo antes do lançamento em produção, cobrindo:
  - Superfície HTTP e validação de entradas/schemas.
  - Isolamento entre apartamentos (G2) e tentativa de acesso cruzado.
  - Fluxo de confirmações (G1): replay, forjamento, reutilização de `id` entre sessões.
  - Condições de corrida sob alta concorrência (G5).
  - Testes adversariais de *prompt injection* e *red teaming* nos agentes.
  - Hardening de container, rede e cluster Kubernetes.

### 3. Autenticação, autorização e transporte
- Substituir o envio direto de `apartamento` em `POST /sessoes` por identidade validada via token no gateway.
- Restringir rotas de verificação/auditoria a perfil administrativo.
- Configurar CORS conforme os clientes oficiais e terminar TLS no `Ingress`.

---

## Escala, Kubernetes e operação em produção (referência futura)

- **Kubernetes (`deploy/k8s/`):** criar manifests de deploy (cluster-alvo, `Deployment`, `Service` `ClusterIP`, `Ingress` com TLS, `ConfigMap`, `Secret`, `PersistentVolumeClaim` e classe de armazenamento, probes em `/saude`, `terminationGracePeriodSeconds: 60`, `Job` para restauração).
- **Multi-réplica:** migrar SQLite para Postgres (condomínio e sessões) e substituir `asyncio.Lock` em memória por lock distribuído (advisory lock no Postgres ou Redis), habilitando `RollingUpdate` e HPA.
- **Histórico e payloads:** paginação em `GET /sessoes/{id}/eventos` e estratégia de compactação/janela de contexto para sessões longas.
- **Observabilidade:** exportar traces OpenTelemetry (spans do ADK + HTTP) e métricas para coletor centralizado.

---

## Busca semântica / vetorial no regulamento (Garantia 4)

- **Migração de BM25 para busca vetorial (ou híbrida BM25 + vetores) com PostgreSQL + `pgvector`:**
  - Implementar um novo adaptador de `RegulationRepository` (`domain/ports.py`) em `infrastructure/regulation/` usando embeddings armazenados em **PostgreSQL com a extensão `pgvector`** (alinhado à migração do banco principal para Postgres na v2), sem alterar `domain/`, `application/` nem `interfaces/`.
  - Indexar os artigos de `dados/regulamento.md` (com metadados de capítulo e número do artigo) em etapa de build/startup ou pipeline de ingestão.
  - Preservar os invariantes da **G4**: busca restrita a no máximo 1 capítulo e 2 artigos por resposta, limiar mínimo de similaridade para devolver "nada encontrado" em perguntas fora do escopo, e bateria de regressão cobrindo frases-isca entre capítulos.
